"""Shared engine for the tiling variants (variants/tiling_*.py): same models and weights as infer.Detector, with
options that change which windows run and how they are cut. Not a variant itself.

Everything left at its default reproduces infer.Detector exactly (512 px windows, overlap 128, batch 8, threshold
0.4, all-black windows skipped, a box cut by an inner window edge dropped, per-class NMS at IoU 0.5).

Options, per class (`per_class={"pool": {...}, "water_tank": {...}}`) or for both (top-level keywords):
- win: window side in pixels (512 is the training size). Other sizes run the model at that resolution
  (predict(shape=(win, win)); RF-DETR Small needs a multiple of 32) so objects keep their 0.28 m/px scale.
- overlap: window overlap in pixels (the edge-drop rule needs overlap >= the largest object).
- circle_margin_m: skip windows whose square lies farther than radius + margin from the scan centre. A box whose
  centre is within the radius lies wholly inside every window that sees it whole, and each of those windows
  touches the circle, so margin 0 already keeps every in-radius box; a margin of about half the largest box also
  keeps the NMS neighbours that could suppress one.
- uniform_std: skip windows whose grey standard deviation (over non-black pixels) is below this.
- shift: start the window grid `shift` px in (plus a window at 0): the same tiling moved, used only to measure
  how much the baseline's hits depend on where the windows fall (the noise floor for grid changes).
- hsv: dict(h=(lo, hi), s=min, v=min, px=count): run this class only on windows with at least `px` pixels inside
  the HSV box (OpenCV H 0-180). Meant for the pool model (water-blue pixels).
"""
import os

import cv2
import numpy as np

import common


def starts(n, tile, step, shift=0):
    if n <= tile:
        return [0]
    s = list(range(shift, n - tile + 1, step))
    if shift:  # a shifted grid still covers the first pixels
        s = [0] + s
    if s[-1] != n - tile:
        s.append(n - tile)
    return s


def grid(H, W, win, overlap, shift=0):
    ov = min(overlap, win // 2)
    return [(x0, y0) for y0 in starts(H, win, win - ov, shift) for x0 in starts(W, win, win - ov, shift)]


def rect_dist(x0, y0, win, cx, cy):
    dx = max(x0 - cx, 0.0, cx - (x0 + win))
    dy = max(y0 - cy, 0.0, cy - (y0 + win))
    return (dx * dx + dy * dy) ** 0.5


def hsv_count(crop_rgb, h, s, v):
    hsv = cv2.cvtColor(crop_rgb, cv2.COLOR_RGB2HSV)
    m = cv2.inRange(hsv, (int(h[0]), int(s), int(v)), (int(h[1]), 255, 255))
    return int(cv2.countNonZero(m))


def plan_windows(rgb, win=512, overlap=128, circle=None, circle_margin_px=None, uniform_std=None, hsv=None, shift=0):
    """Windows to run on rgb (already at the model's m/px). circle = (cx, cy, r_px) in rgb pixels.
    Returns (coords_to_run, stats)."""
    H, W = rgb.shape[:2]
    coords = grid(H, W, win, overlap, shift)
    st = dict(windows=len(coords), black=0, outside=0, uniform=0, no_hsv=0)
    run = []
    for x0, y0 in coords:
        if circle is not None and circle_margin_px is not None:
            cx, cy, r = circle
            if rect_dist(x0, y0, win, cx, cy) > r + circle_margin_px:
                st["outside"] += 1
                continue
        c = rgb[y0:y0 + win, x0:x0 + win]
        if c.max() == 0:
            st["black"] += 1
            continue
        if uniform_std is not None:
            g = cv2.cvtColor(c, cv2.COLOR_RGB2GRAY)
            nz = g[c.max(2) > 0]
            if nz.size and float(nz.std()) < uniform_std:
                st["uniform"] += 1
                continue
        if hsv is not None and hsv_count(c, hsv["h"], hsv["s"], hsv["v"]) < hsv["px"]:
            st["no_hsv"] += 1
            continue
        run.append((x0, y0))
    st["run"] = len(run)
    return run, st


class Tiled:
    def __init__(self, threshold=0.4, iou=0.5, batch=8, win=512, overlap=128, circle_margin_m=None,
                 uniform_std=None, hsv=None, per_class=None, runs=None, shift=0):
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        from variants.baseline import infer_module
        import rfdetr
        inf = infer_module()
        self.threshold, self.iou, self.batch = threshold, iou, batch
        self.circle_margin_m = circle_margin_m
        default = dict(win=win, overlap=overlap, uniform_std=uniform_std, hsv=None, shift=shift)
        self.runs = []
        for r in runs or common.DETECTOR_RUNS:
            ck, meta = inf.load_run(str(r))
            cls = meta["classes"][0]
            opt = dict(default)
            if cls == "pool" and hsv is not None:
                opt["hsv"] = hsv
            opt.update((per_class or {}).get(cls, {}))
            self.runs.append((rfdetr.from_checkpoint(str(ck)), meta, ck.parent.name, opt))
        self.last_stats = {}

    def _run_one(self, model, meta, rgb, opt, circle):
        T = opt["win"]
        H, W = rgb.shape[:2]
        margin = None
        if circle is not None and self.circle_margin_m is not None:
            margin = self.circle_margin_m / circle[3]  # circle[3] = m per rgb pixel
        coords, st = plan_windows(rgb, T, opt["overlap"], circle[:3] if circle else None, margin,
                                  opt.get("uniform_std"), opt.get("hsv"), opt.get("shift", 0))
        kw = {} if T == meta["tile"] else dict(shape=(T, T))
        boxes, scores, names = [], [], []
        for i in range(0, len(coords), self.batch):
            chunk = coords[i:i + self.batch]
            crops = []
            for x0, y0 in chunk:
                c = rgb[y0:y0 + T, x0:x0 + T]
                if c.shape[:2] != (T, T):
                    c = cv2.copyMakeBorder(c, 0, T - c.shape[0], 0, T - c.shape[1], cv2.BORDER_CONSTANT, value=0)
                crops.append(np.ascontiguousarray(c))
            dets = model.predict(crops, threshold=self.threshold, **kw)
            dets = dets if isinstance(dets, list) else [dets]
            for (x0, y0), d in zip(chunk, dets):
                cn = d.data.get("class_name") if getattr(d, "data", None) else None
                for j in range(len(d)):
                    bx0, by0, bx1, by1 = (float(v) for v in d.xyxy[j])
                    edge = 1.5
                    if ((bx0 < edge and x0 > 0) or (by0 < edge and y0 > 0) or
                            (bx1 > T - edge and x0 + T < W) or (by1 > T - edge and y0 + T < H)):
                        continue
                    if cn is not None:
                        name = str(cn[j])
                    else:
                        k = int(d.class_id[j])
                        name = meta["classes"][min(max(k - 1, 0), len(meta["classes"]) - 1)]
                    boxes.append([bx0 + x0, by0 + y0, bx1 + x0, by1 + y0])
                    scores.append(float(d.confidence[j]))
                    names.append(name)
        keep = []
        for c in set(names):
            idx = [i for i, n in enumerate(names) if n == c]
            xywh = [[boxes[i][0], boxes[i][1], boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]] for i in idx]
            k = cv2.dnn.NMSBoxes(xywh, [scores[i] for i in idx], self.threshold, self.iou)
            keep += [idx[int(i)] for i in np.array(k).reshape(-1)]
        return [boxes[i] for i in keep], [scores[i] for i in keep], [names[i] for i in keep], st

    def detect(self, im, ox, oy, z, mpp, center=None, radius=None):
        import scan
        out = []
        self.last_stats = {}
        for model, meta, run, opt in self.runs:
            s = mpp / meta["target_mpp"]
            if abs(s - 1) <= 0.02:
                s, img = 1.0, im
            else:
                img = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            m_tile = mpp / s
            circle = None
            if center is not None and radius is not None:
                gx, gy = scan.global_px(center[0], center[1], z)
                circle = ((gx - ox) * s, (gy - oy) * s, radius / m_tile, m_tile)
            boxes, scores, names, st = self._run_one(model, meta, rgb, opt, circle)
            self.last_stats[run] = st
            for (x0, y0, x1, y1), sc, name in zip(boxes, scores, names):
                cx, cy = (x0 + x1) / 2 / s, (y0 + y1) / 2 / s
                lat, lon = scan.global_ll(ox + cx, oy + cy, z)
                w_m, h_m = (x1 - x0) * m_tile, (y1 - y0) * m_tile
                out.append(dict(kind=name, lat=round(lat, 6), lon=round(lon, 6), area_m2=round(w_m * h_m, 1),
                                w_m=round(w_m, 1), h_m=round(h_m, 1), px=int(cx), py=int(cy),
                                score=round(sc, 3), src=f"rfdetr:{run}"))
        return out

    def close(self):
        self.runs = []


def make(**kw):
    return Tiled(**kw)

"""Run trained RF-DETR detectors on the scanner's imagery mosaic; return hits with lat/lon like scan.detect().

Untested on real weights: written before any model was trained. Read README.md first.

Python (from scanner/):
    import scan
    from detector.infer import Detector
    im, ox, oy, _ = scan.mosaic(lat, lon, radius, z)          # what scan.scan() builds
    mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** z
    hits = Detector(["detector/runs/tanks028"]).detect(im, ox, oy, z, mpp)

CLI (from the repo root; fetches the Esri tiles that scan.py would fetch, cached in scanner/cache/):
    .venv/bin/python -I scanner/detector/infer.py LAT LON --radius 250 \
        --weights scanner/detector/runs/tanks028 [--weights scanner/detector/runs/pools028]
    Writes scanner/detector/out/<lat>_<lon>_<r>m/{detections.json, detections.jpg} (gitignored).

Each --weights is a run folder from train.py fit (checkpoint_best_total.pth + detector_meta.json) or a .pth
with detector_meta.json beside it. Several runs (e.g. one per class, as the UFMG data forces) are merged.

Each hit: kind ("pool" | "water_tank"), lat, lon, area_m2 (bounding-box area), w_m, h_m, px, py (mosaic
pixels, like scan.detect), score, src. A hit is a place to check, not a confirmed breeding site.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import scan  # noqa: E402  (global_ll, mosaic, esri_metadata, dist_m)


def starts(n, tile, step):
    if n <= tile:
        return [0]
    s = list(range(0, n - tile + 1, step))
    if s[-1] != n - tile:
        s.append(n - tile)
    return s


def load_run(path):
    p = Path(path)
    ck = p / "checkpoint_best_total.pth" if p.is_dir() else p
    meta_p = ck.parent / "detector_meta.json"
    if not ck.exists() or not meta_p.exists():
        sys.exit(f"{path}: need checkpoint_best_total.pth and detector_meta.json")
    return ck, json.loads(meta_p.read_text())


def rect_dist(x0, y0, side, cx, cy):
    """Distance from (cx, cy) to the square [x0, x0 + side] x [y0, y0 + side] (0 inside)."""
    dx = max(x0 - cx, 0.0, cx - (x0 + side))
    dy = max(y0 - cy, 0.0, cy - (y0 + side))
    return math.hypot(dx, dy)


class Detector:
    """fp16 on Apple's GPU (MPS): rfdetr's inference snapshot, `inference(compile=False, dtype=float16)`, about 3x
    faster than the fp32 source model with the same pools and 2 more water tanks of 87 just over the threshold
    (speed bench, 26 Nov 2026; git history, ab09525). fp32 elsewhere (bf16 loses tanks; fp16 on the CPU is
    slow). fp16=False keeps the fp32 source model everywhere. Keep batch 8: 16 and 32 move a pool and a tank in fp16."""

    def __init__(self, runs, threshold=0.4, overlap=128, iou=0.5, batch=8, fp16="auto"):
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        import rfdetr
        import torch

        if fp16 == "auto":
            fp16 = torch.backends.mps.is_available()
        self.dtype = "float16" if fp16 else "float32"
        self.runs = []
        for r in runs:
            ck, meta = load_run(r)
            model = rfdetr.from_checkpoint(str(ck))
            if fp16:
                model = model.inference(compile=False, dtype=torch.float16)  # owns its weight copy
            self.runs.append((model, meta, ck.parent.name))
        self.threshold, self.overlap, self.iou, self.batch = threshold, overlap, iou, batch
        self.windows = {}  # last detect(): windows in the grid, skipped outside the circle, run (per run)

    def _run_one(self, model, meta, rgb, circle=None):
        """Boxes (x0, y0, x1, y1) in rgb's pixels, scores, class names, after cross-tile NMS per class.
        circle (cx, cy, r) in rgb's pixels: windows that lie wholly farther than r from (cx, cy) are not run."""
        T = meta["tile"]
        ov = min(self.overlap, T // 2)
        H, W = rgb.shape[:2]
        coords, crops = [], []
        n = outside = 0
        for y0 in starts(H, T, T - ov):
            for x0 in starts(W, T, T - ov):
                n += 1
                if circle is not None and rect_dist(x0, y0, T, circle[0], circle[1]) > circle[2]:
                    outside += 1
                    continue
                c = rgb[y0:y0 + T, x0:x0 + T]
                if c.max() == 0:  # missing tiles in the mosaic are black
                    continue
                if c.shape[:2] != (T, T):
                    c = cv2.copyMakeBorder(c, 0, T - c.shape[0], 0, T - c.shape[1], cv2.BORDER_CONSTANT, value=0)
                coords.append((x0, y0))
                crops.append(np.ascontiguousarray(c))
        self._last_windows = dict(grid=n, outside_circle=outside, run=len(coords))
        boxes, scores, names = [], [], []
        for i in range(0, len(coords), self.batch):
            chunk, batch = coords[i:i + self.batch], crops[i:i + self.batch]
            dets = model.predict(batch, threshold=self.threshold)
            dets = dets if isinstance(dets, list) else [dets]
            for (x0, y0), d in zip(chunk, dets):
                cn = d.data.get("class_name") if getattr(d, "data", None) else None
                for j in range(len(d)):
                    bx0, by0, bx1, by1 = (float(v) for v in d.xyxy[j])
                    # A box cut by an inner tile edge is partial; the overlapping tile sees it whole.
                    edge = 1.5
                    if ((bx0 < edge and x0 > 0) or (by0 < edge and y0 > 0) or
                            (bx1 > T - edge and x0 + T < W) or (by1 > T - edge and y0 + T < H)):
                        continue
                    if cn is not None:
                        name = str(cn[j])
                    else:  # fallback; check the id convention on the first real run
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
        return [boxes[i] for i in keep], [scores[i] for i in keep], [names[i] for i in keep]

    def detect(self, im, ox, oy, z, mpp, center=None, radius=None, margin_m=5, on_run=None):
        """im: BGR mosaic from scan.mosaic(); (ox, oy): its global pixel origin at zoom z; mpp: its m/px.
        center (lat, lon) and radius (m), when given: skip the windows that lie wholly outside the scan circle
        plus margin_m. Hits inside the radius are the same as without it (the scan keeps only those); the
        mosaic's corners, outside the circle, are about 13% of the windows. on_run(run, hits): called after each
        run (the runs go one after the other), with that run's hits, for live progress."""
        out = []
        self.windows = {}
        for model, meta, run in self.runs:
            s = mpp / meta["target_mpp"]  # >1 when the model was trained on finer pixels than the mosaic
            if abs(s - 1) <= 0.02:
                s, img = 1.0, im
            else:
                img = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)  # RF-DETR expects RGB arrays
            m_tile = mpp / s  # metres per pixel of img
            circle = None
            if center is not None and radius is not None:
                gx, gy = scan.global_px(center[0], center[1], z)
                circle = ((gx - ox) * s, (gy - oy) * s, (radius + margin_m) / m_tile)
            boxes, scores, names = self._run_one(model, meta, rgb, circle)
            self.windows[run] = self._last_windows
            n0 = len(out)
            for (x0, y0, x1, y1), sc, name in zip(boxes, scores, names):
                cx, cy = (x0 + x1) / 2 / s, (y0 + y1) / 2 / s  # back to mosaic pixels
                lat, lon = scan.global_ll(ox + cx, oy + cy, z)
                w_m, h_m = (x1 - x0) * m_tile, (y1 - y0) * m_tile
                out.append(dict(kind=name, lat=round(lat, 6), lon=round(lon, 6), area_m2=round(w_m * h_m, 1),
                                w_m=round(w_m, 1), h_m=round(h_m, 1), px=int(cx), py=int(cy),
                                score=round(sc, 3), src=f"rfdetr:{run}"))
            if on_run is not None:
                on_run(run, out[n0:])
        return out


def draw(im, hits, path, mpp):
    col = {"pool": (255, 200, 0), "water_tank": (0, 140, 255)}
    v = im.copy()
    for h in hits:
        r = max(6, int(max(h["w_m"], h["h_m"]) / mpp / 2) + 4)
        cv2.circle(v, (h["px"], h["py"]), r, col.get(h["kind"], (255, 255, 255)), 2)
    cv2.imwrite(str(path), v, [cv2.IMWRITE_JPEG_QUALITY, 85])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lat", type=float)
    ap.add_argument("lon", type=float)
    ap.add_argument("--radius", type=float, default=250)
    ap.add_argument("--zoom", type=int, choices=[18, 19], default=19)
    ap.add_argument("--weights", action="append", required=True)
    ap.add_argument("--threshold", type=float, default=0.4)
    ap.add_argument("--out")
    a = ap.parse_args()
    z = a.zoom
    mpp = 156543.03392 * math.cos(math.radians(a.lat)) / 2 ** z
    esri = scan.esri_metadata(a.lat, a.lon)
    im, ox, oy, nt = scan.mosaic(a.lat, a.lon, a.radius, z)
    print(f"mosaic {im.shape[1]}x{im.shape[0]} from {nt} tiles, zoom {z} ({mpp:.3f} m/px), "
          f"captured {esri.get('date')}")
    hits = Detector(a.weights, threshold=a.threshold).detect(im, ox, oy, z, mpp, center=(a.lat, a.lon), radius=a.radius)
    hits = [h for h in hits if scan.dist_m(a.lat, a.lon, h["lat"], h["lon"]) <= a.radius]
    out = Path(a.out) if a.out else HERE / "out" / f"{a.lat:.5f}_{a.lon:.5f}_{int(a.radius)}m"
    out.mkdir(parents=True, exist_ok=True)
    (out / "detections.json").write_text(json.dumps(dict(
        imagery=dict(esri, zoom=z, m_per_px=round(mpp, 3)), weights=[Path(w).name for w in a.weights],
        threshold=a.threshold, hits=hits), indent=1))
    draw(im, hits, out / "detections.jpg", mpp)
    kinds = {}
    for h in hits:
        kinds[h["kind"]] = kinds.get(h["kind"], 0) + 1
    print(f"{len(hits)} places to check within {a.radius:.0f} m: {kinds}; written to {out}")


if __name__ == "__main__":
    main()

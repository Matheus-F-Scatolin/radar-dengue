"""PyTorch-level speedups of the product RF-DETR Small detectors, same weights, no retraining (notes/torch.md).

Not a variant on its own name in the study (use the thin torch_<name>.py modules), but make(**kw) works too.

The detection logic is infer.Detector's, step for step: resize the mosaic to the model's m/px, BGR to RGB, 512 px
windows with overlap 128, skip all-black windows, pad partial windows, threshold, drop boxes cut by an inner window
edge, per-class cv2 NMS at IoU 0.5, hits in the same shape. What changes is how the forward pass runs:

    mode      "source"       the source model's eager forward (what predict() runs today)
              "snapshot"     rfdetr's RFDETR.inference(compile=False): an owned copy in export mode, with the MPS
                             rewrites (fused F.grid_sample in deformable attention, LayerScale folded into Linear)
              "torchscript"  RFDETR.inference(compile=True, compile_backend="torchscript"), fixed batch size
              "inductor"     RFDETR.inference(compile=True, compile_backend="inductor") (torch.compile), fixed batch
    dtype     "float32" | "float16" | "bfloat16": the snapshot's weights and input dtype (snapshot/compiled modes)
    autocast  None | "float16" | "bfloat16": run the forward under torch.autocast (source or snapshot fp32)
    direct    True: build one normalised batch tensor here and call the network, then rfdetr's own postprocess
              (PostProcess.forward) and threshold; False: predictor.predict(list of uint8 crops), rfdetr's pipeline
    shared    True: both models see the same windows, so each batch is cut, uploaded and normalised once and both
              networks run on it before either result is read back (requires direct=True)
    batch     windows per forward pass (product 8); compiled modes pad the last batch with zeros
    device    "mps" | "cpu"; threads sets torch.set_num_threads when > 0
    channels_last  input tensor in channels_last layout (only the patch-embedding conv sees it)
"""
import importlib.util
import logging
import os

import cv2
import numpy as np

import common

_INFER = None


def infer_module():
    global _INFER
    if _INFER is None:
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        spec = importlib.util.spec_from_file_location("radar_detector_infer_t", common.SCANNER / "detector" / "infer.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _INFER = mod
    return _INFER


class TorchFast:
    def __init__(self, mode="snapshot", dtype="float32", autocast=None, direct=True, shared=True, batch=8,
                 device="mps", threads=0, channels_last=False, threshold=0.4, overlap=128, iou=0.5, runs=None):
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        import torch
        import rfdetr
        logging.getLogger("rf-detr").setLevel(logging.ERROR)
        if threads:
            torch.set_num_threads(int(threads))
        self.torch = torch
        self.mode, self.direct, self.shared, self.batch = mode, bool(direct), bool(shared) and bool(direct), int(batch)
        self.dtype = getattr(torch, dtype)
        self.autocast = getattr(torch, autocast) if autocast else None
        self.device = torch.device(device)
        self.channels_last = bool(channels_last)
        self.threshold, self.overlap, self.iou = threshold, overlap, iou
        self.fixed_batch = mode in ("torchscript", "inductor")
        inf = infer_module()
        self.runs = []
        for r in (runs or common.DETECTOR_RUNS):
            ck, meta = inf.load_run(str(r))
            src = rfdetr.from_checkpoint(str(ck), device=device)
            if mode == "source":
                pred, net = src, None
                # rfdetr moves the weights to the device lazily, on the first predict()
                src.predict([np.zeros((meta["tile"], meta["tile"], 3), np.uint8)], threshold=threshold)
                net = src.model.model
                net.eval()
                ctx = src._prediction_context()
            else:
                kw = dict(dtype=self.dtype)
                if mode == "snapshot":
                    kw["compile"] = False
                else:
                    kw.update(compile=True, batch_size=self.batch, compile_backend=mode)
                pred = src.inference(**kw)
                native = pred._native_model
                net = native.model.inference_model
                ctx = native._prediction_context()
                del src  # the snapshot owns its own weight copy
            self.runs.append(dict(pred=pred, net=net, ctx=ctx, meta=meta, name=ck.parent.name,
                                  mean=torch.tensor(ctx.means, device=self.device).view(1, 3, 1, 1),
                                  std=torch.tensor(ctx.stds, device=self.device).view(1, 3, 1, 1)))
        self.in_dtype = torch.float32 if mode == "source" else self.dtype
        self._scale = torch.tensor(255.0, device=self.device)

    # ---- forward ---------------------------------------------------------------------------------------------
    def _tensor(self, crops, run):
        torch = self.torch
        x = torch.from_numpy(np.stack(crops)).to(self.device).permute(0, 3, 1, 2).float().div_(self._scale)
        x = x.sub_(run["mean"]).div_(run["std"])
        if self.fixed_batch and x.shape[0] < self.batch:
            x = torch.cat([x, x.new_zeros((self.batch - x.shape[0],) + tuple(x.shape[1:]))])
        x = x.to(self.in_dtype)
        if self.channels_last:
            x = x.contiguous(memory_format=torch.channels_last)
        return x

    def _forward(self, run, x):
        torch = self.torch
        with torch.inference_mode():
            if self.autocast is not None:
                with torch.autocast(self.device.type, dtype=self.autocast):
                    p = run["net"](x)
            else:
                p = run["net"](x)
        if isinstance(p, (tuple, list)):
            p = {"pred_boxes": p[0], "pred_logits": p[1]}
        return p

    def _decode(self, run, p, n, T):
        """rfdetr's PostProcess on the raw outputs, threshold like _decode_batch (score > threshold). Returns a
        list of (xyxy array, scores array, names list) for the first n images."""
        torch = self.torch
        ctx = run["ctx"]
        with torch.inference_mode():
            p = {k: v[:n] for k, v in p.items() if k in ("pred_logits", "pred_boxes")}
            ts = torch.tensor([(T, T)] * n, device=p["pred_logits"].device)
            res = ctx.postprocess(p, target_sizes=ts, score_threshold=self.threshold)
            if len({int(r["scores"].shape[0]) for r in res}) == 1:  # MPS keeps every selected row: one copy
                sc = torch.stack([r["scores"] for r in res]).float().cpu().numpy()
                lb = torch.stack([r["labels"] for r in res]).cpu().numpy()
                bx = torch.stack([r["boxes"] for r in res]).float().cpu().numpy()
            else:  # the CPU postprocess already dropped rows at or below the threshold
                sc = [r["scores"].float().numpy() for r in res]
                lb = [r["labels"].numpy() for r in res]
                bx = [r["boxes"].float().numpy() for r in res]
        out = []
        names = ctx.class_id_to_name or {}
        for i in range(n):
            k = sc[i] > self.threshold
            out.append((bx[i][k], sc[i][k], [names.get(int(c), ctx.class_names[int(c)] if int(c) < len(ctx.class_names)
                                                            else "") for c in lb[i][k]]))
        return out

    def _predict_rfdetr(self, run, crops):
        """predictor.predict(list of uint8 crops): rfdetr's own pre- and post-processing."""
        dets = run["pred"].predict(crops, threshold=self.threshold)
        dets = dets if isinstance(dets, list) else [dets]
        out = []
        for d in dets:
            cn = d.data.get("class_name") if getattr(d, "data", None) else None
            out.append((np.asarray(d.xyxy), np.asarray(d.confidence),
                        [str(c) for c in cn] if cn is not None else [run["meta"]["classes"][0]] * len(d)))
        return out

    # ---- infer.Detector logic --------------------------------------------------------------------------------
    def _windows(self, rgb, T):
        inf = infer_module()
        ov = min(self.overlap, T // 2)
        H, W = rgb.shape[:2]
        coords, crops = [], []
        for y0 in inf.starts(H, T, T - ov):
            for x0 in inf.starts(W, T, T - ov):
                c = rgb[y0:y0 + T, x0:x0 + T]
                if c.max() == 0:
                    continue
                if c.shape[:2] != (T, T):
                    c = cv2.copyMakeBorder(c, 0, T - c.shape[0], 0, T - c.shape[1], cv2.BORDER_CONSTANT, value=0)
                coords.append((x0, y0))
                crops.append(np.ascontiguousarray(c))
        return coords, crops

    def _collect(self, per_window, coords, T, W, H, acc):
        boxes, scores, names = acc
        edge = 1.5
        for (x0, y0), (xyxy, sc, nm) in zip(coords, per_window):
            for j in range(len(sc)):
                bx0, by0, bx1, by1 = (float(v) for v in xyxy[j])
                if ((bx0 < edge and x0 > 0) or (by0 < edge and y0 > 0) or
                        (bx1 > T - edge and x0 + T < W) or (by1 > T - edge and y0 + T < H)):
                    continue
                boxes.append([bx0 + x0, by0 + y0, bx1 + x0, by1 + y0])
                scores.append(float(sc[j]))
                names.append(nm[j])

    def _nms(self, boxes, scores, names):
        keep = []
        for c in set(names):
            idx = [i for i, n in enumerate(names) if n == c]
            xywh = [[boxes[i][0], boxes[i][1], boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]] for i in idx]
            k = cv2.dnn.NMSBoxes(xywh, [scores[i] for i in idx], self.threshold, self.iou)
            keep += [idx[int(i)] for i in np.array(k).reshape(-1)]
        return [boxes[i] for i in keep], [scores[i] for i in keep], [names[i] for i in keep]

    def _run_group(self, runs, rgb):
        """Runs that share tile size and m/px: one window cut, one upload per batch when shared."""
        T = runs[0]["meta"]["tile"]
        H, W = rgb.shape[:2]
        coords, crops = self._windows(rgb, T)
        acc = {id(r): ([], [], []) for r in runs}
        for i in range(0, len(coords), self.batch):
            cc, cr = coords[i:i + self.batch], crops[i:i + self.batch]
            if not cr:
                continue
            if not self.direct:
                for r in runs:
                    self._collect(self._predict_rfdetr(r, cr), cc, T, W, H, acc[id(r)])
                continue
            if self.shared:
                x = self._tensor(cr, runs[0])  # all runs here share means/stds (checked in detect)
                outs = [self._forward(r, x) for r in runs]  # queue every forward before any readback
                for r, p in zip(runs, outs):
                    self._collect(self._decode(r, p, len(cr), T), cc, T, W, H, acc[id(r)])
            else:
                for r in runs:
                    p = self._forward(r, self._tensor(cr, r))
                    self._collect(self._decode(r, p, len(cr), T), cc, T, W, H, acc[id(r)])
        return {id(r): self._nms(*acc[id(r)]) for r in runs}

    def detect(self, im, ox, oy, z, mpp, center=None, radius=None):
        inf = infer_module()
        groups = {}
        for r in self.runs:
            m = r["meta"]
            same_norm = (tuple(r["ctx"].means), tuple(r["ctx"].stds))
            key = (m["target_mpp"], m["tile"], same_norm) if self.shared else id(r)
            groups.setdefault(key, []).append(r)
        results = {}
        for key, runs in groups.items():
            meta = runs[0]["meta"]
            s = mpp / meta["target_mpp"]
            if abs(s - 1) <= 0.02:
                s, img = 1.0, im
            else:
                img = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
            rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            for rid, res in self._run_group(runs, rgb).items():
                results[rid] = (res, s)
        out = []
        for r in self.runs:  # same order as infer.Detector: run by run
            (boxes, scores, names), s = results[id(r)]
            m_tile = mpp / s
            for (x0, y0, x1, y1), sc, name in zip(boxes, scores, names):
                cx, cy = (x0 + x1) / 2 / s, (y0 + y1) / 2 / s
                lat, lon = inf.scan.global_ll(ox + cx, oy + cy, z)
                w_m, h_m = (x1 - x0) * m_tile, (y1 - y0) * m_tile
                out.append(dict(kind=name, lat=round(lat, 6), lon=round(lon, 6), area_m2=round(w_m * h_m, 1),
                                w_m=round(w_m, 1), h_m=round(h_m, 1), px=int(cx), py=int(cy),
                                score=round(sc, 3), src=f"rfdetr:{r['name']}"))
        return out

    def close(self):
        self.runs = []


def make(**kw):
    return TorchFast(**kw)

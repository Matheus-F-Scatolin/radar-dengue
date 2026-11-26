"""A two-class transformers detector (D-FINE, DEIMv2, RT-DETRv2, LW-DETR) trained by alt/train_hf.py, run the way
infer.Detector runs RF-DETR: resize to 0.28 m/px, 512 px windows, overlap 128, black windows skipped, boxes cut by
inner window edges dropped, per-class NMS at IoU 0.5, score threshold 0.4. One forward pass gives both classes.

    --variant hf2cls:run="scanner/speed/out/alt/runs/dfine_n/best",threshold=0.4,batch=8
"""
import sys
from pathlib import Path

import cv2
import numpy as np

import common

sys.path.insert(0, str(common.SCANNER))
TARGET_MPP, TILE = 0.28, 512
CLASSES = ["pool", "water_tank"]


def starts(n, tile, step):
    if n <= tile:
        return [0]
    s = list(range(0, n - tile + 1, step))
    if s[-1] != n - tile:
        s.append(n - tile)
    return s


class Windowed:
    """infer.Detector's window logic for a model whose _predict(crops) gives, per crop, (xyxy, scores, class idx)."""
    threshold, overlap, iou, batch, name = 0.4, 128, 0.5, 8, "model"

    def _predict(self, crops):
        raise NotImplementedError

    def detect(self, im, ox, oy, z, mpp, center=None, radius=None):
        import scan
        s = mpp / TARGET_MPP
        img = im if abs(s - 1) <= 0.02 else cv2.resize(
            im, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
        s = 1.0 if abs(s - 1) <= 0.02 else s
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        H, W = rgb.shape[:2]
        ov = min(self.overlap, TILE // 2)
        coords = [(x0, y0) for y0 in starts(H, TILE, TILE - ov) for x0 in starts(W, TILE, TILE - ov)]
        boxes, scores, names = [], [], []
        for i in range(0, len(coords), self.batch):
            chunk, crops = [], []
            for x0, y0 in coords[i:i + self.batch]:
                c = rgb[y0:y0 + TILE, x0:x0 + TILE]
                if c.max() == 0:
                    continue
                if c.shape[:2] != (TILE, TILE):
                    c = cv2.copyMakeBorder(c, 0, TILE - c.shape[0], 0, TILE - c.shape[1], cv2.BORDER_CONSTANT, value=0)
                chunk.append((x0, y0))
                crops.append(np.ascontiguousarray(c))
            if not crops:
                continue
            for (x0, y0), (xyxy, sc, k) in zip(chunk, self._predict(crops)):
                for j in range(len(sc)):
                    bx0, by0, bx1, by1 = (float(v) for v in xyxy[j])
                    edge = 1.5
                    if ((bx0 < edge and x0 > 0) or (by0 < edge and y0 > 0) or
                            (bx1 > TILE - edge and x0 + TILE < W) or (by1 > TILE - edge and y0 + TILE < H)):
                        continue
                    boxes.append([bx0 + x0, by0 + y0, bx1 + x0, by1 + y0])
                    scores.append(float(sc[j]))
                    names.append(CLASSES[int(k[j])])
        keep = []
        for c in set(names):
            idx = [i for i, n in enumerate(names) if n == c]
            xywh = [[boxes[i][0], boxes[i][1], boxes[i][2] - boxes[i][0], boxes[i][3] - boxes[i][1]] for i in idx]
            kk = cv2.dnn.NMSBoxes(xywh, [scores[i] for i in idx], self.threshold, self.iou)
            keep += [idx[int(i)] for i in np.array(kk).reshape(-1)]
        out = []
        m_tile = mpp / s
        for i in keep:
            x0, y0, x1, y1 = boxes[i]
            cx, cy = (x0 + x1) / 2 / s, (y0 + y1) / 2 / s
            lat, lon = scan.global_ll(ox + cx, oy + cy, z)
            w_m, h_m = (x1 - x0) * m_tile, (y1 - y0) * m_tile
            out.append(dict(kind=names[i], lat=round(lat, 6), lon=round(lon, 6), area_m2=round(w_m * h_m, 1),
                            w_m=round(w_m, 1), h_m=round(h_m, 1), px=int(cx), py=int(cy), score=round(scores[i], 3),
                            src=f"{type(self).__name__}:{self.name}"))
        return out


class HF2Cls(Windowed):
    def __init__(self, run, threshold=0.4, overlap=128, iou=0.5, batch=8, device=None, half=False):
        import torch
        from transformers import AutoModelForObjectDetection
        self.device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
        self.model = AutoModelForObjectDetection.from_pretrained(str(run)).to(self.device).eval()
        self.dtype = torch.float16 if half else torch.float32
        if half:
            self.model = self.model.half()
        self.threshold, self.overlap, self.iou, self.batch = threshold, overlap, iou, batch
        self.name = Path(run).parent.name

    def _predict(self, crops):
        import torch
        x = torch.from_numpy(np.stack(crops)).permute(0, 3, 1, 2).to(self.device).to(self.dtype).div_(255)
        with torch.inference_mode():
            out = self.model(pixel_values=x)
        probs, pb = out.logits.sigmoid().float().cpu().numpy(), out.pred_boxes.float().cpu().numpy()
        res = []
        for pr, bx in zip(probs, pb):
            k = pr.argmax(1)
            sc = pr[np.arange(len(pr)), k]
            sel = sc >= self.threshold
            cx, cy, w, h = (bx[sel] * TILE).T
            res.append((np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], 1), sc[sel], k[sel]))
        return res

    def close(self):
        self.model = None


def make(**kw):
    return HF2Cls(**kw)

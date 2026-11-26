"""A two-class YOLOX trained by alt/train_yolox.py, run with infer.Detector's window logic (hf2cls.Windowed):
512 px windows at 0.28 m/px, overlap 128, black windows skipped, edge filter, per-class NMS 0.5, threshold 0.4.

    --variant yolox2cls:run="scanner/speed/out/alt/runs/yolox_tiny/best.pt"
"""
import sys
from pathlib import Path

import numpy as np

import common
from variants.hf2cls import Windowed

sys.path.insert(0, str(common.HERE / "alt"))


class YOLOX2Cls(Windowed):
    def __init__(self, run, threshold=0.4, overlap=128, iou=0.5, batch=8, device=None):
        import torch
        import yolox_mps
        self.yx = yolox_mps
        self.device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
        ck = torch.load(str(run), map_location="cpu", weights_only=True)
        self.model = yolox_mps.build(ck["size"], len(ck["classes"]))
        self.model.load_state_dict(ck["model"])
        self.model = self.model.to(self.device).eval()
        self.model.head.decode_in_inference = True
        self.threshold, self.overlap, self.iou, self.batch = threshold, overlap, iou, batch
        self.name = Path(run).parent.name

    def _predict(self, crops):
        import torch
        x = torch.from_numpy(np.stack(crops)).permute(0, 3, 1, 2).float().to(self.device)
        with torch.inference_mode():
            return self.yx.postprocess(self.model(x), self.threshold, self.iou)

    def close(self):
        self.model = None


def make(**kw):
    return YOLOX2Cls(**kw)

"""The product detector, unchanged: scanner/detector/infer.py Detector with both runs (pools028, tanks028),
threshold 0.4, 512 px windows, overlap 128, batch 8, loaded the way scan.detector_model() loads it."""
import importlib.util
import logging
import os

import common

_INFER = None


def infer_module():
    """scanner/detector/infer.py as a module (scan.py loads it the same way, by path)."""
    global _INFER
    if _INFER is None:
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        logging.getLogger("rf-detr").setLevel(logging.ERROR)
        spec = importlib.util.spec_from_file_location("radar_detector_infer", common.SCANNER / "detector" / "infer.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _INFER = mod
    return _INFER


class Baseline:
    def __init__(self, threshold=0.4, overlap=128, batch=8, runs=None):
        runs = runs or common.DETECTOR_RUNS
        self.det = infer_module().Detector([str(r) for r in runs], threshold=threshold, overlap=overlap, batch=batch)

    def detect(self, im, ox, oy, z, mpp, center=None, radius=None):
        return self.det.detect(im, ox, oy, z, mpp)

    def close(self):
        self.det = None


def make(**kw):
    return Baseline(**kw)

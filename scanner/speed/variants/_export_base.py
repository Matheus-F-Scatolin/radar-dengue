"""Shared body of the export_* variants: infer.Detector's tiling, black-window skip, inner-edge rule, per-class NMS
and hit conversion, unchanged (inherited), with each run's model replaced by an exported artifact (exportrt.py).

Detector._run_one sends predict() one chunk of up to `batch` windows; here batch is unbounded, so each run gets
all of a mosaic's non-black windows in one call and FixedBatchModel cuts them into the artifact's fixed batch
(padding only the last one), instead of padding every chunk that the black-window skip shortened.
"""
import time

import numpy as np

import common
import exportrt
from variants.baseline import infer_module

RUNS = ("pools028", "tanks028")


class ExportDetector(infer_module().Detector):
    def __init__(self, artifact, runtime, threshold=0.4, overlap=128, iou=0.5, warm=True, runs=RUNS, **rt):
        # No super().__init__(): it would load the torch checkpoints this variant replaces.
        self.threshold, self.overlap, self.iou, self.batch = threshold, overlap, iou, 10 ** 9
        self.runs, self.load_seconds, self.warm_seconds = [], 0.0, 0.0
        for run in runs:
            t0 = time.perf_counter()
            m = exportrt.FixedBatchModel(exportrt.artifact(run, artifact), runtime=runtime, **rt)
            self.load_seconds += time.perf_counter() - t0
            meta = exportrt.load_meta(run)
            if warm:  # Core ML / ORT build their GPU or ANE plan on the first call; do it at load, like warm_models()
                t0 = time.perf_counter()
                m.predict([np.full((meta["tile"], meta["tile"], 3), 128, np.uint8)], threshold=threshold)
                self.warm_seconds += time.perf_counter() - t0
            self.runs.append((m, meta, run))

    def detect(self, im, ox, oy, z, mpp, center=None, radius=None):
        return super().detect(im, ox, oy, z, mpp)

    def close(self):
        for m, _, _ in self.runs:
            m.close()
        self.runs = []

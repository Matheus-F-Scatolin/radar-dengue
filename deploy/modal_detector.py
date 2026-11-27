"""The two RF-DETR detectors on a Modal GPU, called by scanner/scan.py's run_detector when RADAR_MODAL_APP is set.

    modal deploy deploy/modal_detector.py           # MODAL_TOKEN_ID / MODAL_TOKEN_SECRET in the environment

Redeploy after changing scanner/detector/infer.py, scanner/scan.py's tile maths or the weights: the image carries
copies of them.

The scan sends the Esri tile JPEGs its mosaic was built from, not the mosaic: the tiles are what the mosaic is made
of (4.7 MB for 500 m against 8 MB as a q95 JPEG, which lost 6 of 106 hits), so the container rebuilds the same
pixels. opencv and numpy match the repo's requirements.txt so the JPEG decode is the same. The tiles are decoded in
memory and never written to disk or a Volume (Esri terms, AGENTS.md).

Timings (27 Nov 2026, Venda Nova mosaic, docs/decisions.md): a cold container is ready about 15 s after it is asked
for on an A10G; both detectors take 1.3 s there.
"""
import time

from pathlib import Path

import modal

HERE = Path(__file__).resolve().parent
SCANNER = HERE.parent / "scanner"
RUNS = ("pools028", "tanks028")
APP = "radar-detector"
GPU = ["A10G", "L4", "T4"]  # the first one free; A10G was the fastest to start and to run (bench, 27 Nov 2026)

image = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("libgl1", "libglib2.0-0", "libgomp1")
    .uv_pip_install("torch==2.15.0", "torchvision==0.29.2", "rfdetr==1.12.1",
                    "opencv-python-headless==5.0.0.93", "numpy==2.5.5")
)
for run in RUNS:
    for f in ("checkpoint_best_total.pth", "detector_meta.json"):
        image = image.add_local_file((SCANNER / "detector" / "runs" / run / f).resolve(),
                                     f"/root/scanner/detector/runs/{run}/{f}", copy=True)
image = (
    image.add_local_file(SCANNER / "scan.py", "/root/scanner/scan.py", copy=True)
    .add_local_file(SCANNER / "detector" / "infer.py", "/root/scanner/detector/infer.py", copy=True)
)

app = modal.App(APP, image=image)


# scaledown_window covers the gap between the warm-up (ping, sent when a scan starts) and the mosaic; a scan's
# detect() then asks the container to stop at once (stop_after), so it is not paid for idle afterwards. Two
# containers at most: the server runs one scan at a time, but with one, the next scan's warm-up waited up to about
# 15 s for the last scan's container to finish stopping.
@app.cls(gpu=GPU, cpu=2.0, memory=8192, scaledown_window=45, timeout=300, max_containers=2)
class Detector:
    @modal.enter()
    def load(self):
        import logging
        import sys

        self.t_enter = time.time()
        sys.path.insert(0, "/root/scanner/detector")
        logging.getLogger("rf-detr").setLevel(logging.ERROR)
        import numpy as np
        import torch
        from infer import Detector as D

        self.det = D([f"/root/scanner/detector/runs/{r}" for r in RUNS], threshold=0.4, fp16=False)
        blank = np.zeros((1024, 1024, 3), np.uint8)  # first CUDA call pays kernel set-up; do it here, not in a scan
        blank[400:600, 400:600] = 200
        self.det.detect(blank, 0, 0, 19, 0.28)
        torch.cuda.synchronize()
        self.t_ready = time.time()
        self.gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none"

    @modal.method()
    def ping(self):
        """Warm-up: returns once the models are loaded."""
        return dict(gpu=self.gpu, load_s=round(self.t_ready - self.t_enter, 1))

    @modal.method()
    def detect(self, tiles, shape, ox, oy, z, mpp, center=None, radius=None, stop_after=False):
        """tiles: [(col, row, jpeg bytes)] on the mosaic's 256 px grid; shape: the mosaic's (h, w, 3). The rest as in
        infer.Detector.detect. Returns the hits, the windows run, the GPU and the seconds spent."""
        import cv2
        import numpy as np
        import torch

        t0 = time.time()
        im = np.zeros(tuple(shape), np.uint8)
        for col, row, b in tiles:
            t = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)  # as cv2.imread in scan.mosaic
            if t is not None:
                im[row * 256:(row + 1) * 256, col * 256:(col + 1) * 256] = t
        t1 = time.time()
        hits = self.det.detect(im, ox, oy, z, mpp, center=center, radius=radius)
        torch.cuda.synchronize()
        t2 = time.time()
        if stop_after:
            modal.experimental.stop_fetching_inputs()  # the container exits after this input
        return dict(hits=hits, windows=self.det.windows, gpu=self.gpu, decode_s=round(t1 - t0, 2),
                    detect_s=round(t2 - t1, 2), load_s=round(self.t_ready - self.t_enter, 1))

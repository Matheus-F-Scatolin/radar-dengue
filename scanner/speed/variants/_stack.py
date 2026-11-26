"""Engine for the stacked variants (best_safe, best_exact, best_tradeoff): variants/torch_core.TorchFast (rfdetr
snapshot forward, own batch on the GPU, shared upload) plus two window options from the tiling track:

- circle_margin_m: skip windows whose square lies farther than radius + margin from the scan centre (needs
  detect(..., center=, radius=); without them nothing is skipped). Exact for every hit within the radius
  (notes/tiling.md): every window that sees an in-radius box whole touches the circle.
- per_class_overlap: {"water_tank": 64} gives that class its own window overlap. The runs then no longer share
  windows, so shared upload is switched off.

Everything else is infer.Detector's logic, as in TorchFast. Not a variant itself.
"""
import numpy as np
import cv2

from variants._tiling import rect_dist
from variants.torch_core import TorchFast, infer_module


class Stacked(TorchFast):
    def __init__(self, circle_margin_m=5, per_class_overlap=None, **kw):
        self.per_class_overlap = dict(per_class_overlap or {})
        if self.per_class_overlap:
            kw["shared"] = False
        super().__init__(**kw)
        self.circle_margin_m = circle_margin_m
        self.base_overlap = self.overlap
        self._scene = None
        self.last_windows = {}
        mpps = {r["meta"]["target_mpp"] for r in self.runs}
        assert len(mpps) == 1, "the circle skip assumes one target m/px for all runs"
        self.target_mpp = mpps.pop()

    def _circle(self, T):
        """(cx, cy, r_px, margin_px) in the resized rgb's pixels, or None."""
        if self._scene is None or self.circle_margin_m is None:
            return None
        center, radius, ox, oy, z, mpp = self._scene
        s = mpp / self.target_mpp
        if abs(s - 1) <= 0.02:
            s = 1.0
        m_px = mpp / s
        gx, gy = infer_module().scan.global_px(center[0], center[1], z)
        return (gx - ox) * s, (gy - oy) * s, radius / m_px, self.circle_margin_m / m_px

    def _windows(self, rgb, T):
        inf = infer_module()
        ov = min(self.overlap, T // 2)
        H, W = rgb.shape[:2]
        circ = self._circle(T)
        coords, crops = [], []
        n = outside = 0
        for y0 in inf.starts(H, T, T - ov):
            for x0 in inf.starts(W, T, T - ov):
                n += 1
                if circ is not None and rect_dist(x0, y0, T, circ[0], circ[1]) > circ[2] + circ[3]:
                    outside += 1
                    continue
                c = rgb[y0:y0 + T, x0:x0 + T]
                if c.max() == 0:
                    continue
                if c.shape[:2] != (T, T):
                    c = cv2.copyMakeBorder(c, 0, T - c.shape[0], 0, T - c.shape[1], cv2.BORDER_CONSTANT, value=0)
                coords.append((x0, y0))
                crops.append(np.ascontiguousarray(c))
        self.last_windows[ov] = dict(grid=n, outside=outside, run=len(coords))
        return coords, crops

    def _run_group(self, runs, rgb):
        if self.per_class_overlap and len(runs) == 1:
            self.overlap = self.per_class_overlap.get(runs[0]["meta"]["classes"][0], self.base_overlap)
        try:
            return super()._run_group(runs, rgb)
        finally:
            self.overlap = self.base_overlap

    def detect(self, im, ox, oy, z, mpp, center=None, radius=None):
        self._scene = (center, radius, ox, oy, z, mpp) if center is not None and radius is not None else None
        self.last_windows = {}
        try:
            return super().detect(im, ox, oy, z, mpp)
        finally:
            self._scene = None

"""The window skips that kept the baseline's hits (accuracy.py safe) together: windows outside the scan circle
(radius + margin_m), near-uniform windows (grey std < std, e.g. open water) and, for the pool model only,
windows without water-blue pixels (HSV h 80-120, S >= 50, V >= 60, at least 60 px). Same models, grid and batch."""
from variants._tiling import Tiled


def make(margin_m=5, std=6.0, h_lo=80, h_hi=120, s=50, v=60, px=60, **kw):
    return Tiled(circle_margin_m=margin_m, uniform_std=std, hsv=dict(h=(h_lo, h_hi), s=s, v=v, px=px), **kw)

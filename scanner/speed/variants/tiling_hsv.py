"""Run the pool model only on windows with at least `px` water-blue pixels (OpenCV HSV box h_lo..h_hi, S >= s,
V >= v); the tank model runs on every window. A cheap pre-filter; its recall loss is measured, not assumed."""
from variants._tiling import Tiled


def make(h_lo=80, h_hi=110, s=60, v=80, px=30, **kw):
    return Tiled(hsv=dict(h=(h_lo, h_hi), s=s, v=v, px=px), **kw)

"""Skip windows that do not reach the scan circle (radius + margin_m); everything else as the baseline.

The scan keeps only hits within the radius, and every window that sees an in-radius box whole touches the circle,
so margin_m=0 keeps every in-radius box. The only possible difference is then in the variant's favour: an
out-of-radius duplicate that outscored an in-radius box would have suppressed it in the baseline (and then been
dropped by the radius filter); here the in-radius box survives. The default 5 m covers the scan's rounding of
dist_m (a hit at radius + 0.5 m is kept) and the Mercator-versus-haversine difference. Margin about half the
largest box (pools reach 52 m) reproduces the baseline's NMS exactly. Without center/radius nothing is skipped.
"""
from variants._tiling import Tiled


def make(margin_m=5, **kw):
    return Tiled(circle_margin_m=margin_m, **kw)

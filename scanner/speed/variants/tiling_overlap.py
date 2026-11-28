"""Smaller window overlap, per class. The edge-drop rule needs overlap >= the largest object: UFMG water tanks are
at most 29 px (99.9th percentile 21 px), pools up to 188 px (99th percentile 80 to 95 px)."""
from variants._tiling import Tiled


def make(pool=128, tank=64, **kw):
    return Tiled(per_class={"pool": dict(overlap=pool), "water_tank": dict(overlap=tank)}, **kw)

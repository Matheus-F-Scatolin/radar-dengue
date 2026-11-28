"""best_safe plus water-tank windows at overlap 64 instead of 128 (tiling_overlap): fewer tank windows, but tank
hits move as under any grid change (notes/tiling.md), so it fails the strict agreement rule by construction and is
judged on the whole-image UFMG ground truth (ufmg_full.py) instead. Pools keep overlap 128."""
from variants._stack import Stacked

DEFAULTS = dict(mode="snapshot", dtype="float16", direct=True, batch=8, circle_margin_m=5,
                per_class_overlap={"water_tank": 64})


def make(**kw):
    return Stacked(**{**DEFAULTS, **kw})

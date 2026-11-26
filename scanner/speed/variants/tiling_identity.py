"""Tiling engine with every option at its default: must reproduce the baseline exactly (a check of _tiling.py)."""
from variants._tiling import Tiled


def make(**kw):
    return Tiled(**kw)

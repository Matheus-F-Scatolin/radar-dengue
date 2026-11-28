"""Bigger windows run at their own resolution (RF-DETR interpolates its positional encoding; side a multiple of
32), so fewer windows cover the mosaic and objects keep 0.28 m/px. pool_win/tank_win in px."""
from variants._tiling import Tiled


def make(pool_win=1024, tank_win=1024, pool_overlap=128, tank_overlap=64, **kw):
    return Tiled(per_class={"pool": dict(win=pool_win, overlap=pool_overlap),
                            "water_tank": dict(win=tank_win, overlap=tank_overlap)}, **kw)

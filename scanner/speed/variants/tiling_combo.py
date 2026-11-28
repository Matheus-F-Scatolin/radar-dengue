"""Circle skip plus per-class overlap (the safe pieces together); batch is a keyword like every engine option."""
from variants._tiling import Tiled


def make(margin_m=5, pool=128, tank=64, **kw):
    return Tiled(circle_margin_m=margin_m, per_class={"pool": dict(overlap=pool), "water_tank": dict(overlap=tank)},
                 **kw)

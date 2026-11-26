"""Also skip near-uniform windows (grey standard deviation over non-black pixels below `std`)."""
from variants._tiling import Tiled


def make(std=6.0, **kw):
    return Tiled(uniform_std=std, **kw)

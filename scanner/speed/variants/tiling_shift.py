"""The baseline tiling (512 px, overlap 128) with the grid moved `px` pixels (one extra row and column of windows at
0). Not a speed-up: it measures how much the hits change when the windows fall elsewhere, the noise floor against
which overlap and window-size changes should be judged."""
from variants._tiling import Tiled


def make(px=192, **kw):
    return Tiled(shift=px, **kw)

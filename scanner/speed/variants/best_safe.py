"""The safe wins stacked: circle skip (5 m margin, exact in radius) + rfdetr fp16 snapshot on MPS
(RFDETR.inference(compile=False, dtype=float16)) + own normalised batch on the GPU with one upload for both models
+ batch 8 (batch 16 or 32 is only about 3% faster on a quiet M5 and moves one pool and one tank). Each piece passed the safe rule on its own (notes/torch.md, notes/tiling.md); the stack is checked
again with accuracy.py (RESULTS.md). Keyword arguments override, e.g. best_safe:batch=8."""
from variants._stack import Stacked

DEFAULTS = dict(mode="snapshot", dtype="float16", direct=True, shared=True, batch=8, circle_margin_m=5)


def make(**kw):
    return Stacked(**{**DEFAULTS, **kw})

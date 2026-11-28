"""The exact stack: circle skip (5 m margin) + rfdetr fp32 snapshot (RFDETR.inference(compile=False)) + own batch
on the GPU, shared upload, batch 8. Hits within the radius are meant to equal the product's bit for bit."""
from variants._stack import Stacked

DEFAULTS = dict(mode="snapshot", dtype="float32", direct=True, shared=True, batch=8, circle_margin_m=5)


def make(**kw):
    return Stacked(**{**DEFAULTS, **kw})

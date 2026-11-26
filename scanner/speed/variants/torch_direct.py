"""Source eager model, but the batch tensor is built here and rfdetr's PostProcess is called directly (bypasses predict()'s per-image preprocessing and supervision Detections).

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_direct:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="source", direct=True, shared=False)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

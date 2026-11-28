"""torch_direct plus one upload per batch shared by both models, both forwards queued before any readback.

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_shared:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="source", direct=True, shared=True)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

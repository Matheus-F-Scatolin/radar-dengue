"""Source fp32 weights under torch.autocast('mps', float16), direct, shared.

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_autocast:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="source", autocast="float16", direct=True, shared=True)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

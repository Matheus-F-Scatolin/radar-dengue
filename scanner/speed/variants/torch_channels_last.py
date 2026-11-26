"""torch_fp16 with a channels_last input tensor.

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_channels_last:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="snapshot", dtype="float16", direct=True, shared=True, channels_last=True)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

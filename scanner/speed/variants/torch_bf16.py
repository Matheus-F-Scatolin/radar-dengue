"""bfloat16 snapshot, direct, shared.

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_bf16:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="snapshot", dtype="bfloat16", direct=True, shared=True)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

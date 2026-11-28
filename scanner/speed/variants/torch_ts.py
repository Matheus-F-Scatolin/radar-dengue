"""TorchScript-traced snapshot (RFDETR.inference(compile=True, compile_backend='torchscript')), fixed batch, float16 by default.

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_ts:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="torchscript", dtype="float16", direct=True, shared=True)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

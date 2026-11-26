"""float16 snapshot used through predictor.predict(): the smallest change to infer.py (two lines).

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_fp16_predict:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="snapshot", dtype="float16", direct=False)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

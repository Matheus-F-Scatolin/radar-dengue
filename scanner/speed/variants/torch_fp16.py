"""float16 snapshot (RFDETR.inference(compile=False, dtype=float16)), direct batch tensor, shared upload.

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_fp16:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="snapshot", dtype="float16", direct=True, shared=True)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

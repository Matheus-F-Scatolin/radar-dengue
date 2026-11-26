"""fp32 snapshot, direct batch tensor, shared upload.

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_snapshot_direct:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="snapshot", dtype="float32", direct=True, shared=True)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

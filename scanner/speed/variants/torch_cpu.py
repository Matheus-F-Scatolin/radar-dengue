"""fp32 snapshot on the CPU (threads=N sets torch.set_num_threads).

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_cpu:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="snapshot", dtype="float32", direct=True, shared=True, device="cpu")


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

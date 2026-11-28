"""rfdetr's own optimisation: RFDETR.inference(compile=False) fp32 snapshot (export-mode forward, fused grid_sample, LayerScale folded), used through predictor.predict() like the product.

Same detection logic as infer.Detector (variants/torch_core.py). Keyword arguments override the defaults, e.g.
--variant torch_snapshot:batch=4."""
from variants.torch_core import TorchFast

DEFAULTS = dict(mode="snapshot", dtype="float32", direct=False)


def make(**kw):
    return TorchFast(**{**DEFAULTS, **kw})

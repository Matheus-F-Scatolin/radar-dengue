"""The product detectors exported to Core ML (.mlpackage, rfdetr's exporter) and run through coremltools.

make(artifact="coreml_float16_b8", units="cpu_and_gpu"): artifact is out/export/<run>/<artifact>.mlpackage for both
runs (export_models.py); units auto | cpu | cpu_and_gpu | cpu_and_ne (Core ML preferences, it may still use the CPU).
compiled=True loads <artifact>.mlmodelc (made once next to the package), so the ANE compile is paid once per machine.
Safe configs (notes/export.md): coreml_float32_b8 + cpu_and_gpu; coreml_float16_b1 + cpu_and_gpu;
coreml_float16_ane_b1 + cpu_and_ne with threshold=0.39.
"""
from variants._export_base import ExportDetector


def make(artifact="coreml_float16_b8", units="cpu_and_gpu", compiled=True, **kw):
    return ExportDetector(artifact, "coreml", units=units, compiled=compiled, **kw)

"""The product detectors exported to ONNX (rfdetr's exporter) and run through onnxruntime.

make(artifact="onnx_b8", ep="coreml", units="cpu_and_gpu", threads=0): ep cpu (CPUExecutionProvider) or coreml
(CoreMLExecutionProvider, MLProgram, units auto | cpu | cpu_and_gpu | cpu_and_ne; unsupported ops fall back to CPU).
"""
from variants._export_base import ExportDetector


def make(artifact="onnx_b8", ep="coreml", units="cpu_and_gpu", threads=0, **kw):
    return ExportDetector(artifact, "onnx", ep=ep, units=units, threads=threads, **kw)

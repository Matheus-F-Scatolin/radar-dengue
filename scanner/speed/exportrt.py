"""Run the product detectors' exported artifacts (out/export/, made by export_models.py) through rfdetr's own
prediction pipeline, so preprocessing, the top-k decode and the threshold are rfdetr's, as in the baseline.

A loaded artifact is wrapped in FixedBatchModel, whose predict(crops, threshold) has the same contract as
rfdetr's RFDETR.predict(list_of_arrays, threshold=...) that infer.Detector calls, for any number of crops: it cuts
them into the artifact's fixed batch and pads the last batch with black crops whose results are dropped.

Runtimes:
  coreml  .mlpackage through coremltools (rfdetr's loader), units auto | cpu | cpu_and_gpu | cpu_and_ne
  onnx    .onnx through onnxruntime: ep=cpu (rfdetr's loader) or ep=coreml (CoreMLExecutionProvider, own session)
"""
import dataclasses
import json
import logging
import os
import time
from pathlib import Path

import numpy as np

import common

EXPORT = common.OUT / "export"
ORT_UNITS = {"auto": "ALL", "cpu": "CPUOnly", "cpu_and_gpu": "CPUAndGPU", "cpu_and_ne": "CPUAndNeuralEngine"}


def artifact(run, name):
    """out/export/<run>/<name>.{mlpackage,onnx}"""
    d = EXPORT / run
    for suf in (".mlpackage", ".onnx"):
        p = d / f"{name}{suf}"
        if p.exists():
            return p
    raise FileNotFoundError(f"{d}/{name}.* (run export_models.py first)")


def _quiet():
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    logging.getLogger("rf-detr").setLevel(logging.ERROR)
    import warnings
    warnings.filterwarnings("ignore")


def _ort_coreml_session(path, units="auto", fmt="MLProgram", cache=True, threads=0):
    import onnxruntime as ort
    opts = {"ModelFormat": fmt, "MLComputeUnits": ORT_UNITS[units], "RequireStaticInputShapes": "0",
            "EnableOnSubgraphs": "0"}
    if cache:
        cdir = EXPORT / "ort_coreml_cache"
        cdir.mkdir(parents=True, exist_ok=True)
        opts["ModelCacheDirectory"] = str(cdir)
    so = ort.SessionOptions()
    if threads:
        so.intra_op_num_threads = threads
    so.log_severity_level = 3
    return ort.InferenceSession(str(path), sess_options=so, providers=[("CoreMLExecutionProvider", opts),
                                                                        "CPUExecutionProvider"])


def _ort_cpu_session(path, threads=0):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    if threads:
        so.intra_op_num_threads = threads
    so.log_severity_level = 3
    return ort.InferenceSession(str(path), sess_options=so, providers=["CPUExecutionProvider"])


CT_UNITS = {"auto": "ALL", "cpu": "CPU_ONLY", "cpu_and_gpu": "CPU_AND_GPU", "cpu_and_ne": "CPU_AND_NE"}


def compiled_path(path):
    """<artifact>.mlmodelc next to the .mlpackage, compiled once (coremltools.utils.compile_model)."""
    import shutil
    import coremltools as ct
    c = Path(path).with_suffix(".mlmodelc")
    if not c.exists():
        tmp = ct.utils.compile_model(str(path))
        shutil.move(tmp, c)
    return c


def _compiled_coreml_context(path, units):
    """rfdetr's PredictionContext for a Core ML artifact, built as load_exported_context and the Core ML loader
    (rfdetr/export/_coreml/inference.py) build it, but executed by a CompiledMLModel on the cached .mlmodelc."""
    import coremltools as ct
    from rfdetr._prediction.core import PredictionContext
    from rfdetr.export._runtime.adapters import ExportRuntime, _input_array
    from rfdetr.export._runtime.metadata import read_metadata
    from rfdetr.models.postprocess import PostProcess

    contract = read_metadata(Path(path), None)
    spec = ct.models.MLModel(str(path), skip_model_load=True).get_spec()
    in_name = spec.description.input[0].name
    names = [o.name for o in spec.description.output]
    session = ct.models.CompiledMLModel(str(compiled_path(path)),
                                        compute_units=getattr(ct.ComputeUnit, CT_UNITS[units]))

    def execute(batch):
        p = session.predict({in_name: _input_array(batch, contract)})
        return {n: p[n] for n in names}

    rt = ExportRuntime("coreml-compiled", contract, session=session, device_policy=units, execute=execute,
                       borrowed_outputs=False)
    return PredictionContext(
        config=contract, device=rt.device, default_shape=contract.shape, means=list(contract.means),
        stds=list(contract.stds), class_names=list(contract.class_names),
        class_id_to_name=dict(contract.class_id_to_name), num_classes=contract.num_classes,
        num_keypoints_per_class=list(contract.num_keypoints_per_class),
        postprocess=PostProcess(num_select=contract.num_select, num_keypoints_per_class=contract.num_keypoints_per_class,
                                trace_alpha=contract.trace_alpha,
                                upsample_masks_to_image_size=contract.upsample_masks_to_image_size),
        run=rt.run, runtime_info={**rt.info, "task": contract.task},
        fixed_shape=True, batch_size=None if contract.input_shape[0] == -1 else contract.input_shape[0],
        max_batch_size=contract.max_batch_size, antialias=contract.resize_antialias)


class FixedBatchModel:
    """predict(crops, threshold) over an exported artifact, any number of crops."""

    def __init__(self, path, runtime="coreml", units="auto", ep="cpu", threads=0, ort_format="MLProgram",
                 compiled=False):
        _quiet()
        import torch
        from rfdetr.inference import RFDETRInference
        self.path = Path(path)
        t0 = time.perf_counter()
        if runtime == "coreml" and compiled:
            # Load a precompiled .mlmodelc kept next to the package. Core ML caches the Neural Engine / GPU plan of
            # a compiled model by its path, so only the first load on a machine pays the ANE compile (about 17 s);
            # MLModel(.mlpackage) compiles to a fresh temporary .mlmodelc and pays it on every load.
            self.pred = RFDETRInference.__new__(RFDETRInference)
            self.pred._native_model, self.pred._owns_source = None, True
            self.pred._export_context = _compiled_coreml_context(self.path, units)
        elif runtime == "coreml":
            self.pred = RFDETRInference(self.path, device=units)
        elif runtime == "onnx":
            # rfdetr's ONNX loader picks CPU or CUDA only; build our own session for the CoreML EP or thread counts,
            # and swap it into the context rfdetr built (same metadata, same pre/post-processing).
            self.pred = RFDETRInference(self.path, device="cpu")
            if ep == "coreml" or threads:
                sess = (_ort_coreml_session(self.path, units, ort_format, threads=threads) if ep == "coreml"
                        else _ort_cpu_session(self.path, threads))
                self.providers = sess.get_providers()
                in_name = sess.get_inputs()[0].name
                out_names = [o.name for o in sess.get_outputs()]
                ctx = self.pred._export_context

                def run(batch, _s=sess, _i=in_name, _o=out_names):
                    raw = _s.run(None, {_i: np.ascontiguousarray(batch.detach().float().cpu().numpy())})
                    out = dict(zip(_o, raw))
                    return {"pred_boxes": torch.from_numpy(np.asarray(out["dets"], np.float32)),
                            "pred_logits": torch.from_numpy(np.asarray(out["labels"], np.float32))}

                self.pred._export_context = dataclasses.replace(ctx, run=run, runtime_info=dict(
                    ctx.runtime_info, backend="onnx", device=",".join(self.providers)))
                self.session = sess
        else:
            raise ValueError(runtime)
        self.load_seconds = time.perf_counter() - t0
        info = self.pred.runtime_info
        self.batch = info.get("batch_size")  # None for a dynamic-batch ONNX
        self.T = info["default_shape"][0]
        self.info = {k: v for k, v in info.items() if isinstance(v, (str, int, float, bool, type(None), tuple, list))}

    def predict(self, crops, threshold=0.4):
        crops = list(crops)
        if not crops:
            return []
        B = self.batch or len(crops)
        out = []
        for i in range(0, len(crops), B):
            chunk = crops[i:i + B]
            n = len(chunk)
            if n < B:
                pad = np.zeros_like(chunk[0])
                chunk = chunk + [pad] * (B - n)
            dets = self.pred.predict(chunk, threshold=threshold, include_source_image=False)
            dets = dets if isinstance(dets, list) else [dets]
            out += dets[:n]
        return out

    def close(self):
        self.pred = None
        self.session = None


def load_meta(run):
    """detector_meta.json of a product run (tile, target_mpp, classes)."""
    for r in common.DETECTOR_RUNS:
        if r.name == run:
            return json.loads((r / "detector_meta.json").read_text())
    raise KeyError(run)

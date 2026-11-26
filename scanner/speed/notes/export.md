# Export track: the same weights on faster Apple runtimes

Question: can the two product detectors run faster on this Mac through rfdetr 1.12.1's own exporters (Core ML,
ONNX) instead of PyTorch on MPS, with the same answers? Weights are unchanged (pools028, tanks028, RF-DETR Small,
one class each). Each variant keeps infer.Detector's tiling (512 px windows, overlap 128), black-window skip, 1.5 px
inner-edge rule, per-class NMS and hit conversion: `variants/_export_base.py` subclasses Detector and only swaps
the model object behind `predict()`.

Answer: yes. Three Core ML variants pass the safe rule. The fastest is the fp16 Neural Engine graph at batch 1,
which also leaves the GPU free. On the shared, busy machine it took 0.155 of the baseline's time, a 6.5x speedup.
It needs the score threshold at 0.39 instead of 0.4 to stay safe. Measured times for that variant (3.9 to 4.4 s
per location) against the baseline on a quiet machine (7.0 to 7.8 s, `out/accuracy/baseline.json`) suggest about
1.8x when nothing else uses the GPU. That figure is an estimate, not an interleaved measurement.

## Files

| File | What |
|---|---|
| `export_models.py` | exports one artifact per process with `model.export(...)`; writes `out/export/<run>/` and `out/export/exports.jsonl` |
| `exportrt.py` | `FixedBatchModel`: loads an artifact through rfdetr's `RFDETRInference` (same preprocessing, top-k decode, threshold), cuts any number of crops into the artifact's fixed batch, pads the last one with black crops; ONNX + CoreML EP and precompiled `.mlmodelc` loading |
| `runtime_bench.py` | forward-pass micro-bench of one artifact against torch MPS on 64 windows of vendanova_bh, alternated, with detection-level agreement; `out/export/runtime_bench.jsonl` |
| `variants/_export_base.py`, `variants/export_coreml.py`, `variants/export_onnx.py` | the detector variants |
| `export_report.py` | gathers everything into `out/export.json` |

## Exports (pools028; tanks028 matches within 0.1 MB)

| Artifact | Export s | Size MB | Notes |
|---|---|---|---|
| onnx_b1 / b4 / b8 | 2.7 / 4.1 / 2.3 | 109 | fixed batch |
| onnx_dyn | 7.3 | 109 | dynamic batch |
| coreml_float32_b8 | 7.7 | 113 | |
| coreml_float16_b1 / b4 / b8 | 14.0 / 21.7 / 12.7 | 55 to 57 | fp16 weights and compute |
| coreml_float16_ane_b1 / b2 / b4 / b8 | 37.5 / 30.2 / 29.0 / 25.9 | 58 to 60 | `coreml_neural_engine=True` (rfdetr's ANE graph rewrite) |

Core ML has no dynamic batch in rfdetr's exporter, so every Core ML artifact has a fixed batch.

## Forward pass alone (runtime_bench.py, pools028, 64 windows, threshold 0.4)

Torch ms/window is the same-process MPS reference, alternated with the artifact. The GPU was shared with other
agents' benches, so torch took 56 to 166 ms/window here (31 to 34 on the quiet machine). Agreement is against
torch's 55 detections (IoU >= 0.5, same class).

| Config | Load s | ms/window | torch / artifact | Recall, precision vs torch | Max score diff |
|---|---|---|---|---|---|
| Core ML fp32 b8, cpu_and_gpu | 0.6 | 52.6 | 1.52 | 1.0, 1.0 | 0.0 |
| Core ML fp32 b8, auto | 1.6 | 88.5 | 1.60 | 1.0, 1.0 | 0.0 |
| Core ML fp16 b8, cpu_and_gpu | 0.6 | 19.3 | 3.17 | 0.927, 1.0 | 0.43 |
| Core ML fp16 b4, cpu_and_gpu | 1.5 | 54.3 | 3.07 | 0.945, 1.0 | 0.36 |
| Core ML fp16 b1, cpu_and_gpu | 1.1 | 46.2 | 2.48 | 1.0, 1.0 | 0.006 |
| Core ML fp16 b8, auto | 18.0 | 40.7 | 1.68 | 0.909, 1.0 | 0.41 |
| Core ML fp16 b8, cpu_and_ne | 24.0 | 52.6 | 1.46 | 0.909, 1.0 | 0.09 |
| Core ML fp16 ANE b1, cpu_and_ne | 19.7 | 17.8 | 7.04 | 1.0, 1.0 | 0.032 |
| Core ML fp16 ANE b1, auto | 16.3 | 22.4 | 4.28 | 1.0, 1.0 | 0.033 |
| Core ML fp16 ANE b4, cpu_and_ne | 12.9 | 655 | 0.22 | 0.98, 1.0 | 0.05 |
| Core ML fp16 ANE b8, cpu_and_ne | 21.6 | 805 | 0.07 | 0.98, 1.0 | 0.05 |
| Core ML fp16 ANE b8, auto | 14.8 | failed | | | |
| ONNX + CoreML EP b8, cpu_and_gpu | 61.5 | 107 | 1.16 | 1.0, 1.0 | 0.0004 |
| ONNX + CoreML EP b8, auto | 66.1 | 102 | 1.10 | 1.0, 1.0 | 0.0004 |
| ONNX + CoreML EP b1, auto | 74.1 | 95 | 0.94 | 1.0, 1.0 | 0.0004 |
| ONNX CPU b8 | 0.5 | 327 | 0.35 | 1.0, 1.0 | 0.0001 |
| ONNX CPU dynamic | 0.7 | 1279 | 0.12 | 1.0, 1.0 | 0.0 |

The torch / artifact ratios here are inflated for GPU-free runtimes (ANE, CPU), because torch shared the GPU with
other jobs and they did not.

## End to end (accuracy.py and bench_detector.py)

Agreement: hits within the scan radius on the six saved mosaics, pooled per class, against the baseline's 185
pools and 87 water tanks. UFMG: deltas of test precision and recall against the baseline. Time: one
bench_detector.py run, interleaved round-robin, 3 repeats x 6 locations, with the GPU busy with other agents'
jobs. Ratio is the variant's total median time over the baseline's.

| Variant | Pool R / P | Tank R / P | UFMG pool dP / dR | UFMG tank dP / dR | Time ratio | Safe |
|---|---|---|---|---|---|---|
| fp32 b8, cpu_and_gpu | 1.0 / 1.0 | 1.0 / 1.0 | 0 / 0 | 0 / 0 | 0.628 (1.59x) | yes |
| fp16 b1, cpu_and_gpu | 1.0 / 1.0 | 0.989 / 0.989 | 0 / 0 | -0.002 / -0.001 | 0.482 (2.07x) | yes |
| fp16 ANE b1, cpu_and_ne, threshold 0.39 | 1.0 / 0.995 | 0.989 / 0.977 | -0.001 / +0.001 | -0.002 / +0.003 | 0.155 (6.45x) | yes |
| fp16 ANE b1, cpu_and_ne, threshold 0.4 | 1.0 / 1.0 | 0.954 / 1.0 | +0.003 / 0 | +0.005 / -0.001 | not timed | no (tank recall) |
| fp16 ANE b1, cpu_and_ne, threshold 0.38 | 1.0 / 0.989 | 1.0 / 0.956 | -0.005 / +0.001 | -0.008 / +0.007 | not timed | no (tank precision) |
| fp16 b8, cpu_and_gpu | 0.984 / 1.0 | 0.874 / 0.987 | 0 / 0 | -0.001 / 0 | not timed | no (tank recall) |

Per-location median seconds in that run: baseline 24.7 to 31.5, fp32 15.1 to 19.9, fp16 b1 11.7 to 16.7,
ANE 3.9 to 4.4. The baseline normally takes 7.0 to 7.8 s per location on a quiet machine, so the GPU variants'
ratios carry contention. The ANE's own time hardly moves with GPU load: 3.9 to 4.4 s here, and 4.0 to 4.3 s in its
accuracy run.

Load and first-call cost per variant (both runs): fp32 b8 2.7 s load plus 18 s warm-up on the first mosaic, mostly
the Core ML GPU plan; fp16 b1 0.7 s load plus 13 s; ANE 0.4 s load with a warm compiled-model cache plus 4.5 s.

## What did not work, and why

- **ANE graph at batch > 1.** rfdetr's ANE rewrite exports at batch 2, 4 and 8, but ANECCompile rejects the
  graph for any batch above 1. Core ML then falls back to the CPU for the whole model, at 650 to 800 ms per window.
  With `units=auto`, the first call at batch 8 failed outright ("Failed to build the model execution plan").
- **fp16 on the GPU at batch 4 and 8.** Scores drift up to 0.4 against fp32, and some detections drop. At batch 8
  this cost 13% of the water tanks, end to end. The diagnosis script (fp16diag.py, in the scratchpad) found
  fp16 top-20 scores within 0.005 to 0.05 of fp32 on both CPU and GPU. It also found query-order swaps in the
  two-stage top-k, which change which queries reach the decoder. So the drift is precision plus rank swaps, not
  a padding or batching bug. fp32 on the GPU matches to about 1e-5. At batch 1 the same fp16 graph lands within
  0.006.
- **ANE fp16 at the stock threshold.** It misses 4 of the 87 baseline water tanks, which scored just over 0.4 in
  fp32. At 0.39 the safe rule holds; at 0.38 too many extra tanks appear. The threshold was picked on the same six
  mosaics it is judged on, from two tries (0.39 and 0.38). Check it on new mosaics before shipping.
- **ONNX Runtime.** On the CPU EP it runs 3 to 10 times slower than torch MPS. With the CoreML EP it is about
  1.1x faster but takes 60 to 75 s to load, because ORT partitions and compiles the graph on every session. Its
  cache directory did not remove that cost. The answers are exact (max score diff 0.0004). `variants/export_onnx.py`
  exists but was not run end to end: it cannot beat the native Core ML variants.
- **Loading from the .mlpackage.** `MLModel(.mlpackage)` compiles into a new temporary .mlmodelc on every load.
  For the ANE graph that costs 16 to 18 s per process. `exportrt.compiled_path` compiles the package once into
  `<artifact>.mlmodelc` next to it, and `ct.models.CompiledMLModel` loads that copy. Core ML keys its ANE cache
  by that path, so the first load on a machine still takes about 17 s per model, and later loads take 0.1 to
  0.4 s. `export_coreml` uses the compiled path by default (`compiled=True`).

## Reading the results

- fp32 Core ML on the GPU is a drop-in: identical hits, about 1.5x faster in the forward pass.
- fp16 at batch 1 on the GPU passes with no threshold change, at about 2x under contention.
- The ANE variant is the fastest. It is also the only one that leaves the GPU free for something else, such as
  a second scan or the context rasters. It needs the threshold at 0.39, a one-time 17 s compile per model per
  machine, and the `.mlmodelc` files on disk. None of this applies off macOS: a deploy on Linux would need
  another path (ONNX on CUDA, or TensorRT).
- Untested ideas: a mixed-precision export (`coreml_precision=FP16ComputePrecision(op_selector)`, keeping the
  top-k and score heads in fp32), which might fix the fp16 drift without moving the threshold; running pools on the
  ANE and tanks on the GPU at the same time; and the 580 m mosaics.

## Reproduce

```bash
.venv/bin/python -I scanner/speed/export_models.py --format coreml --batch 1 --precision float16 --ane
.venv/bin/python -I scanner/speed/export_models.py --format coreml --batch 1 --precision float16
.venv/bin/python -I scanner/speed/export_models.py --format coreml --batch 8 --precision float32
.venv/bin/python -I scanner/speed/runtime_bench.py --run pools028 --artifact coreml_float16_ane_b1 --units cpu_and_ne
.venv/bin/python -I scanner/speed/accuracy.py --variant export_coreml:artifact=coreml_float16_ane_b1,units=cpu_and_ne,threshold=0.39
.venv/bin/python -I scanner/speed/bench_detector.py --variant baseline \
    --variant export_coreml:artifact=coreml_float32_b8,units=cpu_and_gpu \
    --variant export_coreml:artifact=coreml_float16_b1,units=cpu_and_gpu \
    --variant export_coreml:artifact=coreml_float16_ane_b1,units=cpu_and_ne,threshold=0.39 --repeats 3 --tag export
.venv/bin/python -I scanner/speed/export_report.py
```

Raw records: `out/export/exports.jsonl`, `out/export/runtime_bench.jsonl`, `out/accuracy/export_coreml__*.json`,
`out/bench/20261126-133854_baseline_export_coreml_export_coreml_export_coreml_export.json`; all gathered in
`out/export.json`.

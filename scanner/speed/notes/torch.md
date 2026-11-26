# PyTorch-level speedups of the RF-DETR Small detectors (no retraining)

Track: make the two existing detectors (pools028, tanks028; RF-DETR Small, DINOv2 windowed ViT-S, 512 px, 300
queries, 31.8 M parameters each) faster on the M5's MPS backend, keeping their weights. Raw numbers:
`scanner/speed/out/torch.json` (rebuilt by `torch_summary.py`), per-run files in `out/bench/*_torch_*.json`,
`out/accuracy/torch_*.json`, `out/torch_explore/`, `out/torch_profile.json`, logs in `out/torch_logs/`.

## Bottom line

- **fp16 is the whole win.** rfdetr 1.12's own `RFDETR.inference(compile=False, dtype=torch.float16)` snapshot
  runs the detector stage in about 0.35x the baseline time (about 2.9x faster), and passes the safe rule: pools
  identical on the saved mosaics, water tanks recall 1.0 and precision 0.9775 against the baseline hits (two extra
  hits near the 0.4 threshold out of 87), UFMG test unchanged for pools and within 0.003 for tanks.
- It is a two-line change in `scanner/detector/infer.py` and keeps `predict()` (variant `torch_fp16_predict`):

  ```python
  pred = rfdetr.from_checkpoint(ck)            # as today
  if device == "mps":                          # fp16 is very slow on the CPU; keep fp32 there
      pred = pred.inference(compile=False, dtype=torch.float16)
  dets = pred.predict(crops, threshold=thr)    # same call, same Detections
  ```

  Building the input batch on the GPU and post-processing in place of `predict()` (`torch_fp16`) adds only a few
  percent (0.349 vs 0.367 paired ratio, within noise).
- If identical output matters more than speed, the fp32 snapshot (`inference(compile=False)` with no dtype) is
  exact (same hits, same UFMG numbers) and 1.25x faster (paired ratio 0.798; 0.775 with the own-batch path).
- Everything else is small or negative: TorchScript about 5 % on top of fp16 at a 3.5 GB MPS memory spike;
  torch.compile (inductor) slower than eager fp16 with a 20 s warm-up; channels_last no gain; bf16 as fast as fp16
  but **not safe** (tanks lose 4.7 points of UFMG precision); autocast only 1.6x; CPU 2.5x slower in fp32 and
  about 50x slower in bf16.
- Bigger batches help a little more (batch 16: 0.32, batch 32: 0.31 paired ratio vs 0.35 at batch 8) and batch 16
  is still safe, but it changes fp16 numerics (one pool and one tank swap on the mosaics). Batch 8 is the
  conservative choice; batch 16 is a safe extra 8 to 10 %.
- Expected effect on a scan: the detector stage was 7.4 s at 500 m on a quiet machine; at 0.35x it becomes about
  2.6 s, saving about 5 s of a scan of roughly 100 s. The detector is not where most of a scan's time goes; tile
  fetch and context rasters are (see the other notes in this folder).

## Method

- Variants are modules in `scanner/speed/variants/torch_*.py`, all thin wrappers around
  `variants/torch_core.py:TorchFast`, which reproduces `infer.Detector` exactly (resize to the target metres per
  pixel, BGR to RGB, 512 px windows with 128 px overlap from `infer.starts`, black windows skipped, edge filter,
  per-class NMS at IoU 0.5, same hit dict) and swaps only the model call. In source mode, fp32, it gives hits
  identical to the reference (126 hits on vendanova, same lat, lon and score), so any difference comes from the
  numerics option, not the plumbing.
- Timing: `bench_detector.py`, the baseline in the same process and run, interleaved; 6 saved mosaics (iraja_rio,
  itaquera_sp, jdeuropa_sp, pampulha_bh, vendanova_bh, vilaolimpia_sp) x 3 repeats unless stated. Other agents
  shared the GPU the whole time: baseline medians per mosaic were 15 to 31 s, against about 7.4 s for the whole
  detector stage on a quiet machine. So the reported number is the **paired ratio**: each (repeat, mosaic) of a
  variant divided by the baseline's run of the same (repeat, mosaic), median and quartiles over the 18 pairs.
  Totals over medians are also given; they agree within a few points.
- Accuracy: `accuracy.py` against saved baseline hits on the same mosaics (per class recall and precision, matched
  at IoU 0.5 inside the 500 m radius and on the whole mosaic) and UFMG test precision, recall and AP50 for each
  class. Safe = both ratios >= 0.97 per class and UFMG P and R within 0.01 of the baseline.
- Forward micro-bench: `torch_explore.py`, one model (pools), 64 windows of vendanova, configs timed round-robin,
  plus the raw output difference to the source model on the first batch (max sigmoid score difference, and how
  many of the 300 x B query scores cross 0.4 differently).

## Forward micro-bench (pools model, 64 windows, ms per window)

Ratios are paired per round against `source_predict` (today's `model.predict`). Batch 8 unless stated.

| Config | ms/window | Ratio | Max score diff | Flips at 0.4 |
|---|---|---|---|---|
| source_predict (today) | 29.5 | 1.000 | - | - |
| source_direct (own batch tensor, eager source) | 29.1 | 0.987 | 0 | 0 |
| snap_fp32 (`inference(compile=False)`) | 24.3 | 0.835 | 3e-6 | 0 |
| snap_fp16 | 9.3 | 0.319 | 0.021 | 0 |
| snap_bf16 | 9.3 | 0.325 | 0.033 | 0 |
| autocast_fp16 (source under `torch.autocast`) | 16.4 | 0.565 | 0.018 | 0 |
| ts_fp32 (TorchScript) | 27.4 | 0.823 | 3e-6 | 0 |
| ts_fp16 (TorchScript), setup 1.0 s | 9.9 | 0.304 | 0.021 | 0 |
| ind_fp16 (torch.compile inductor), setup 8.3 s | 10.6 | 0.340 | 0.020 | 0 |
| cl_snap_fp16 (channels_last input) | 10.5 | 0.335 | 0.021 | 0 |
| cpu_snap_fp32 (16 windows, default threads) | 230 | 2.53 | 0.006 | 0 |
| cpu_snap_bf16 (16 windows) | 4737 | 50.2 | 0.040 | 0 |

Batch sweep (separate runs, so compare the ratio, not the ms):

| Batch | snap_fp32 ratio | snap_fp16 ratio |
|---|---|---|
| 1 | 0.693 | 0.440 |
| 4 | 0.905 | 0.334 |
| 8 | 0.835 | 0.319 |
| 16 | 0.672 | 0.342 |
| 32 | 0.867 | 0.244 |

The fp32 snapshot's gain (MPS rewrites: fused `grid_sample` in the deformable attention, LayerScale folded into
Linear) is real but small and noisy. Max box differences of about 1.0 for half precision are query reordering
(two near-equal queries swap rank), not moved boxes; the detection-level check below is what counts.

## Where the time goes (module profile)

`torch_profile.py`: pools model, 64 vendanova windows, batch 8, 3 rounds, MPS synchronised around each module
(the syncs add a little, so totals are above the micro-bench). ms per window; attention is SDPA in all three.

| Module | Source fp32 | Snapshot fp32 | Snapshot fp16 |
|---|---|---|---|
| Backbone encoder (DINOv2 windowed ViT-S) | 53.9 (75 %) | 45.2 (79 %) | 17.0 (63 %) |
| Backbone projector | 4.0 | 4.4 | 3.2 |
| Transformer (two-stage + 3 decoder layers) | 13.3 | 7.1 | 5.6 |
| Heads and glue | 0.8 | 0.8 | 1.1 |
| Total | 72.0 | 57.5 | 26.9 |

The ViT-S backbone is three quarters of the forward pass, and fp16 is what speeds it up (3.2x on the encoder). The
snapshot's MPS rewrites mostly help the transformer (fused `grid_sample` in the deformable attention: 13.3 to
7.1 ms). Pre- and post-processing are under 2 %, which is why bypassing `predict()` gains little.

## Detector stage, interleaved with the baseline

Paired ratio = variant time / baseline time on the same (repeat, mosaic); median [quartiles] over 18 pairs.
Speedup = 1 / median paired ratio.

**Half precision** (`20261126-130030_..._torch_half.json`; baseline total of medians 107 s for 6 mosaics):

| Variant | Paired ratio | Speedup | Total ratio | Load s | Notes |
|---|---|---|---|---|---|
| torch_fp16 | 0.349 [0.319-0.385] | 2.86 | 0.334 | 2.2 | snapshot fp16, own batch on MPS, both models per upload |
| torch_fp16_predict | 0.367 [0.322-0.422] | 2.72 | 0.361 | 1.8 | snapshot fp16, rfdetr `predict()` |
| torch_bf16 | 0.345 [0.300-0.454] | 2.90 | 0.360 | 3.0 | not safe |
| torch_autocast | 0.642 [0.540-0.694] | 1.56 | 0.617 | 3.6 | |

**Compiled** (`20261126-132028_..._torch_compile.json`; heavier contention, baseline total 143 s):

| Variant | Paired ratio | Speedup | Total ratio | Load s | Warm-up s | MPS driver after load |
|---|---|---|---|---|---|---|
| torch_fp16 | 0.402 [0.370-0.448] | 2.49 | 0.374 | 1.5 | 3.2 | 0.27 GB |
| torch_ts (TorchScript fp16, batch 8) | 0.379 [0.370-0.445] | 2.64 | 0.335 | 6.3 | 5.7 | 3.5 GB |
| torch_inductor (fp16, batch 8) | 0.486 [0.408-0.580] | 2.06 | 0.456 | 7.2 | 19.7 | 3.6 GB |
| torch_channels_last (fp16) | 0.394 [0.363-0.420] | 2.54 | 0.357 | 1.5 | 6.2 | |

**Batch size, fp16** (`20261126-134012_..._torch_batch.json`; baseline total 153 s):

| Batch | Paired ratio | Speedup | Total ratio |
|---|---|---|---|
| 4 | 0.409 [0.379-0.489] | 2.45 | 0.433 |
| 8 | 0.354 [0.282-0.378] | 2.82 | 0.349 |
| 16 | 0.321 [0.275-0.361] | 3.12 | 0.309 |
| 32 | 0.307 [0.250-0.330] | 3.25 | 0.295 |

Peak RSS stayed about 1.5 GB for every fp16 variant (baseline process 1.2 GB); MPS memory for the two fp16
snapshots is about 0.27 GB at batch 8 and grows about 0.13 GB per doubling of the batch.

**fp32 options** (`20261126-140352_..._torch_fp32.json`; 3 mosaics, vendanova_bh, iraja_rio, jdeuropa_sp, x 3
repeats = 9 pairs; baseline total of medians 51.8 s):

| Variant | Paired ratio | Speedup | Total ratio | What |
|---|---|---|---|---|
| torch_direct | 0.947 [0.937-0.992] | 1.06 | 0.930 | source fp32, own batch tensor on MPS, own post-processing |
| torch_shared | 0.971 [0.961-0.976] | 1.03 | 0.919 | as above, and one upload feeds both models |
| torch_snapshot | 0.798 [0.785-0.800] | 1.25 | 0.767 | `inference(compile=False)` fp32 snapshot, rfdetr `predict()` |
| torch_snapshot_direct | 0.775 [0.750-0.785] | 1.29 | 0.734 | fp32 snapshot, own batch, shared upload |

So without changing numerics the snapshot alone gives about 20 to 25 %, and it is exact (identical hits, below).
Sharing one upload between the two models gives nothing measurable over feeding each model separately.

## Accuracy against the baseline

Pooled over the 6 mosaics inside the 500 m radius (baseline: 185 pools, 87 water tanks). UFMG deltas vs the
baseline (pool P 0.8728, R 0.9052; water_tank P 0.7452, R 0.6519).

| Variant | Pool R / P (count delta) | Water tank R / P (count delta) | UFMG pool dP / dR | UFMG tank dP / dR / dAP50 | Safe |
|---|---|---|---|---|---|
| torch_fp16 (batch 8) | 1.0 / 1.0 (0) | 1.0 / 0.9775 (+2) | 0 / 0 | -0.0028 / -0.0023 / -0.0048 | yes |
| torch_fp16_predict | 1.0 / 1.0 (0) | 1.0 / 0.9775 (+2) | 0 / 0 | -0.0028 / -0.0023 / -0.0048 | yes |
| torch_ts | 1.0 / 1.0 (0) | 1.0 / 0.9775 (+2) | 0 / 0 | -0.0028 / -0.0023 / -0.0048 | yes |
| torch_fp16, batch 4 | 1.0 / 1.0 (0) | 1.0 / 0.9775 (+2) | 0 / 0 | -0.0028 / -0.0023 / -0.0048 | yes |
| torch_fp16, batch 16 | 0.9946 / 1.0 (-1) | 0.9885 / 0.9885 (0) | 0 / 0 | -0.0028 / -0.0023 / -0.0048 | yes |
| torch_autocast | 1.0 / 1.0 (0) | 0.9885 / 1.0 (-1) | +0.0008 / +0.0008 | +0.0009 / +0.0002 / +0.0003 | yes |
| torch_bf16 | 1.0 / 1.0 (0) | 0.9885 / 0.9247 (+6) | +0.0015 / +0.0008 | **-0.0465 / -0.0382 / -0.0602** | **no** |
| torch_channels_last | 1.0 / 1.0 (0) | 1.0 / 0.9775 (+2) | 0 / 0 | -0.0028 / -0.0023 / -0.0048 | yes |
| torch_inductor | 1.0 / 1.0 (0) | 1.0 / 0.9886 (+1) | 0 / 0 | -0.0026 / -0.0018 / -0.0048 | yes |
| torch_fp16, batch 32 | 0.9946 / 1.0 (-1) | 0.9885 / 0.9885 (0) | 0 / 0 | -0.0028 / -0.0023 / -0.0048 | yes |
| torch_snapshot (fp32) | 1.0 / 1.0 (0) | 1.0 / 1.0 (0) | 0 / 0 | 0 / 0 / 0 | yes, exact |
| torch_snapshot_direct (fp32) | 1.0 / 1.0 (0) | 1.0 / 1.0 (0) | 0 / 0 | 0 / 0 / 0 | yes, exact |

Not run through accuracy.py or bench_detector.py: torch_cpu (fp32 snapshot on the CPU; the micro-bench shows it
2.5x slower than MPS, with 0 flips at 0.4). torch_direct and torch_shared were checked earlier to give hits
identical to the reference on vendanova (fp32, same model call). The UFMG eval feeds one tile per call, so the
batch-size rows share their UFMG numbers; the batch effect shows only on the mosaics.

The fp16 water-tank differences are scores that sit right at the 0.4 threshold: two extra tank hits on the
mosaics, none lost. bf16 has 8 mantissa bits against fp16's 11; for the tanks model, whose scores cluster near the
threshold (UFMG tank precision is only 0.75), that is enough to move 4 to 5 % of the UFMG decisions.

## What did not work, and why

- **bf16**: same speed as fp16 on the M5 (0.345 vs 0.349) but fails the safe rule for water tanks (precision vs
  baseline hits 0.925; UFMG tank P -0.047, R -0.038). No reason to prefer it over fp16.
- **torch.autocast(fp16)** on the source model: safe but only 1.56x. Autocast keeps many ops (LayerNorm, softmax,
  the deformable attention's sampling) in fp32 and casts back and forth around each matmul; the snapshot runs the
  whole graph in fp16.
- **TorchScript** (`compile=True, compile_backend="torchscript"`): 0.379 vs 0.402 for eager fp16 in the same run
  (about 5 %), but it needs a fixed batch size (the last partial batch is padded), 6 s to load, and tracing pushes
  the MPS driver to about 3.5 GB. Not worth it for a server that should load fast and stay small.
- **torch.compile / inductor**: slower than eager fp16 (0.486 vs 0.402), 7 s to load plus a 20 s first call, and
  about 3.6 GB of MPS driver memory. Inductor on MPS generates Metal kernels for elementwise ops but the heavy
  matmuls and attention already run in MPS kernels, so there is likely little left to fuse; rfdetr also skips its
  LayerScale-into-Linear fold for this backend.
- **channels_last**: no gain (0.394 vs 0.402, inside the noise). The model is a ViT: one patch-embedding conv,
  then linear layers on tokens, so memory format barely matters.
- **Bypassing predict()** (own normalised batch on MPS, own post-processing, both models fed from one upload):
  about 5 % in fp32 (torch_direct 0.947; 0.775 vs 0.798 on the snapshot) and about 5 % in fp16 (0.349 vs 0.367
  paired, overlapping quartiles). Feeding both models from one upload (torch_shared 0.971) gave nothing over
  feeding them separately (torch_direct 0.947): the upload of a uint8 batch is tiny next to the forward.
  `predict()`'s per-image torchvision transforms are a small cost next to the forward.
- **CPU**: the fp32 snapshot is 2.5x slower than MPS fp32 (230 vs about 30 ms per window on 4 performance + 6
  efficiency cores) and bf16 on the CPU is 50x slower (most likely no fast bf16 CPU kernels for these ops).
  `torch.set_num_threads` only matters for this path, which is not a candidate. Keep fp32 for CPU fallbacks.
- **Bigger batches**: they help (batch 32 is 0.31) but cost MPS memory and change fp16 numerics with the batch
  composition (batch 16 swaps one pool and one tank on the mosaics; still safe). Batch 8 is today's default and
  keeps the fp16 hits identical to batch 4.

## Caveats

- Absolute seconds in this note are inflated by other agents' GPU load (the baseline ran at 2x to 4x its quiet
  time). Ratios are paired to cancel that, but a slow phase that starts or ends inside one pair still adds noise;
  the quartiles show it (for example bf16's 0.30 to 0.45).
- fp16's raw outputs depend slightly on batch composition (scores move by up to 0.02 to 0.04), so a detection at
  0.40 +- 0.02 may come and go between runs. The baseline itself is deterministic in fp32.
- All measured on one machine (Apple M5, macOS 26, torch and rfdetr versions unchanged).

# Scan speed: results

Measured 26 Nov 2026 on an Apple M5 with 16 GB (MPS; torch, rfdetr, numpy and opencv versions unchanged), on AC
power. Every number says how many runs it comes from. The working notes behind this page are in `notes/`
(`torch.md`, `tiling.md`, `export.md`, `pipeline.md`, `altmodels.md`); raw records are in `out/` (gitignored).

## The question

How long does a scan take today, and does it change much with the image? Then: which techniques make the detector
(or other models with the same job) faster, and what do they cost in accuracy?

## Short answer

- **A scan takes about 1.5 to 2.5 minutes, and the detector is a small part of it.** Through the API path, a 500 m
  scan took a median 105 s on a quiet machine (6 runs, one per location; 90 to 119 s) and 137 s with other jobs on
  the machine (12 runs; 96 to 362 s). Overpass (OSM) is about 40 s, the area context about 33 to 39 s (Landsat
  heat most of it), Sentinel-2 water about 18 s, the detector about 7.4 s at 500 m (9 to 10.5 s at the app's
  580 m). The stages run one after another.
- **The image barely matters.** Detector time follows the number of 512 px windows it runs, not what they show:
  211 hits (Pampulha) and 7 hits (Vila Olímpia) cost the same per window. Locations differ only through black
  (uncached) windows and, at 580 m, the mosaic size. What varies per place is the network: Sentinel-2 took 8 s
  where the first scene was clear and 26 s where it was not; Overpass is 31 to 57 s when it answers and 274 s
  when it fails. Slow detector runs seen in the API cache (23 to 55 s) match a machine-wide slow phase (other GPU
  load), not the image.
- **The detector can be about 4x faster with the same weights and nearly the same answers** (`variants/best_safe.py`:
  rfdetr's fp16 inference snapshot plus skipping windows outside the scan circle), and exactly identical at about
  1.4x (`best_exact`: the fp32 snapshot plus the circle skip). `best_safe` is 3.85x at 500 m (9.30 s to 2.39 s
  median) and 3.82x at the app's 580 m (11.56 s to 2.92 s), 30 paired runs each; pools identical, water tanks
  2 extra hits of 87 at the 0.4 threshold, UFMG within 0.005.
- **The whole scan gets about 3x faster from running its stages at the same time**, more than any model change.
  Measured end to end (12 paired scans, 6 locations x 2 rounds, 500 m): today's path took a median 125 s
  (109 to 406 s), the concurrent scan with `best_safe` 47 s (36 to 274 s); paired speedup 2.8x, or 2.7x (1.4 to
  4.0x) over the 7 pairs where Overpass answered both times. Every concurrent scan then waits only for Overpass;
  the rest is done in 17 s (12 to 22 s). Outputs matched except where Overpass timed out in one run of a pair.
- **A different architecture** (one two-class model, D-FINE-N, YOLOX) could make the detector a further 2x
  (two-class RF-DETR) to about 7x (YOLOX-tiny, fp16) faster than the fp16 product, but none is trained yet, so
  none has an accuracy number. With `best_safe` the detector is already 2.4 to 2.9 s, so that saves 1 to 2.5 s.

## How it was measured

- Six public points (none from `api/cache`), mosaics built from the main checkout's tile cache only:
  vendanova_bh, pampulha_bh, iraja_rio, itaquera_sp (complete) and jdeuropa_sp, vilaolimpia_sp (partly
  uncached, black holes). `out/mosaics580/` holds timing-only 580 m versions. Details in `README.md`.
- Detector timing: `bench_detector.py` loads the baseline (`infer.Detector`, unchanged) and the variants in one
  process, warms each once, then runs them round-robin on every mosaic with MPS synchronised. The final re-time
  ran on a quiet machine (no other agents' jobs; a Bluetooth daemon was at 100% of one core), serially, one
  process at a time, 5 repeats x 6 mosaics. The reported number is the **paired ratio**: each variant run divided
  by the baseline run of the same repeat and mosaic, median and quartiles over the **30 pairs**; speedup =
  1 / median ratio. The baseline's own median drifted between groups (8.35 to 9.30 s at 500 m), so seconds from different
  groups are not comparable, but ratios are.
- Accuracy: `accuracy.py`. Agreement with the baseline's hits on the six mosaics, inside the 500 m radius, pooled
  per class (185 pools, 87 water tanks), matched within 3 m; plus the UFMG test split (176 pool tiles, 170 tank
  tiles). `ufmg_full.py` adds the 65 whole UFMG test images (811 pools, 2911 tanks), where grid changes show.
- **Safe rule:** per class, recall and precision against the baseline's hits both >= 0.97, and UFMG test
  precision and recall within 0.01 of the baseline. A time without its agreement is not reported as a result.
- End to end: `e2e_final.py` (below).

## Baseline numbers

### The whole scan (API path, 500 m)

`bench_scan.py`, quiet-ish machine, one complete run per location (6 runs), seconds:

| Stage | Median | Range |
|---|---|---|
| Esri metadata + mosaic (from cache) | 0.5 | 0.4 to 0.7 |
| Colour pipeline | 0.2 | 0.1 to 0.3 |
| Detector (two RF-DETR Small models) | 7.3 | 6.7 to 7.8 |
| Sentinel-2 water | 18.2 | 10.6 to 27.7 |
| OSM points (Overpass) | 40.8 | 36.2 to 49.4 |
| Context: built mask, Landsat heat, DEM low ground | 32.9 | 22.8 to 47.3 |
| Place name + route | 2.0 | 1.5 to 3.8 |
| **API total** | **105.2** | **89.5 to 118.8** |

The pipeline bench (`notes/pipeline.md`; 12 sequential runs, 2 per location, machine shared with other jobs)
gave a median 136.8 s (96.3 to 361.6 s); the 361.6 s run is an Overpass failure, which costs 274 s because the
product retries a fallback instance that never answered.

### The detector, and whether the image matters

Quiet machine, baseline only (`out/bench/20261126-120634_baseline_micro2.json`, 5 repeats per location):

| Location | Windows run (2 models) | Hits (whole mosaic) | Median s | Min to max |
|---|---|---|---|---|
| vendanova_bh | 242 | 126 | 7.40 | 7.20 to 7.52 |
| pampulha_bh | 242 | 211 | 7.43 | 7.17 to 7.54 |
| iraja_rio | 242 | 71 | 7.39 | 6.93 to 7.49 |
| itaquera_sp | 242 | 56 | 7.46 | 7.11 to 7.59 |
| jdeuropa_sp | 200 | 20 | 6.79 | 6.54 to 7.07 |
| vilaolimpia_sp | 228 | 7 | 7.07 | 6.86 to 7.39 |

The same holds in the final quiet re-time: across its 8 bench groups (40 baseline runs per location, 500 m),
the per-location medians were 8.25 s (jdeuropa_sp, 200 windows) to 9.03 s (vendanova_bh), with pampulha_bh
(200 pool hits on the whole mosaic) at 8.93 s and vilaolimpia_sp (5 pool hits) at 8.56 s. The spread inside one
location (6.9 to 11.2 s) is larger than the spread between locations: it is the machine's state, not the image.

- About 30 ms per window per model. The two partial locations are faster only because black windows are skipped.
- 96% of `detect()` is the forward pass (`profile_detector.py`); pre- and post-processing are under 4%.
- At the app's 580 m radius (`demo/app.js` asks for 580), 144 to 169 windows per model: 9.0 to 10.4 s
  (synthetic 580 m mosaics, 3 repeats; jdeuropa 6.4 s because of its black windows).
- Model load 2.5 to 2.8 s for both checkpoints; the first call after load is 0.5 to 3 s slower (MPS warm-up).

## Every technique tried on the detector

Final quiet re-time, 30 pairs each (6 mosaics x 5 repeats, 500 m mosaics). Agreement is against the baseline's
hits in the 500 m radius (pooled, 185 pools and 87 tanks); UFMG deltas are on the test tiles.

Speedup = 1 / median paired ratio; [q1-q3] are the ratio's quartiles. "Group baseline" is the baseline's median
seconds in the same process, so a variant's seconds compare only with its own group. R / P = recall / precision
against the baseline's hits. UFMG = change of test precision / recall on the tiles (pool; tank).

| Technique | Speedup [ratio q1-q3] | Median s (group baseline) | Pool R / P | Tank R / P | UFMG dP/dR pool; tank | Safe |
|---|---|---|---|---|---|---|
| **Numerics and runtime (same windows)** | | | | | | |
| fp32 source, own batch on the GPU | 1.01x [0.984-0.994] | 8.30 (8.35) | identical | identical | identical | yes, exact |
| fp32 source, own batch, one upload for both models | 1.02x [0.974-0.984] | 8.21 (8.35) | identical | identical | identical | yes, exact |
| fp32 snapshot (`inference(compile=False)`), `predict()` | 1.16x [0.857-0.863] | 7.20 (8.35) | 1 / 1 | 1 / 1 | 0/0; 0/0 | yes, exact |
| fp32 snapshot, own batch, shared upload | 1.19x [0.835-0.848] | 7.04 (8.35) | 1 / 1 | 1 / 1 | 0/0; 0/0 | yes, exact |
| fp16 snapshot, `predict()` (two-line change) | 3.08x [0.324-0.329] | 2.72 (8.42) | 1 / 1 | 1 / 0.9775 (+2) | 0/0; -0.0028/-0.0023 | yes |
| fp16 snapshot, own batch, b8 | 3.26x [0.305-0.308] | 2.58 (8.42) | 1 / 1 | 1 / 0.9775 (+2) | 0/0; -0.0028/-0.0023 | yes |
| fp16 snapshot, b4 | 3.13x [0.318-0.320] | 2.68 (8.42) | 1 / 1 | 1 / 0.9775 | as b8 | yes |
| fp16 snapshot, b16 | 3.36x [0.296-0.299] | 2.50 (8.42) | 0.9946 / 1 | 0.9885 / 0.9885 | as b8 | yes |
| fp16 snapshot, b32 | 3.39x [0.294-0.297] | 2.48 (8.42) | 0.9946 / 1 | 0.9885 / 0.9885 | as b8 | yes |
| fp16 snapshot, channels_last input | 3.27x [0.302-0.307] | 2.57 (8.43) | 1 / 1 | 1 / 0.9775 | as b8 | yes (no gain over b8) |
| TorchScript fp16, b8 | 3.22x [0.305-0.316] | 2.83 (9.06) | 1 / 1 | 1 / 0.9775 | as b8 | yes (no gain; 3.8 s load, 4.3 GB MPS) |
| torch.compile (inductor) fp16, b8 | 3.03x [0.326-0.334] | 3.00 (9.05) | 1 / 1 | 1 / 0.9886 | -0.0026/-0.0018 tank | yes (slower than eager) |
| autocast fp16 on the source model | 1.94x [0.514-0.519] | 4.35 (8.43) | 1 / 1 | 0.9885 / 1 | +0.0008/+0.0008; +0.0009/+0.0002 | yes |
| bf16 snapshot | 3.25x [0.305-0.310] | 2.58 (8.43) | 1 / 1 | 0.9885 / **0.9247** | +0.0015/+0.0008; **-0.0465/-0.0382** | **no** |
| Core ML fp32 b8, GPU | 1.21x [0.809-0.874] | 7.32 (8.65) | 1 / 1 | 1 / 1 | 0/0; 0/0 | yes, exact |
| Core ML fp16 b1, GPU | 3.01x [0.322-0.341] | 2.84 (8.65) | 1 / 1 | 0.9885 / 0.9885 | 0/0; -0.0019/-0.0007 | yes |
| Core ML fp16 Neural Engine b1, threshold 0.39 | 2.48x [0.386-0.407] | 3.49 (8.65) | 1 / 0.9946 | 0.9885 / 0.9773 | -0.0006/+0.0008; -0.0016/+0.0025 | yes |
| **Fewer windows (same model, fp32)** | | | | | | |
| circle skip, 5 m margin | 1.16x [0.846-0.874] | 7.94 (9.26) | 1 / 1 | 1 / 1 | 0/0; 0/0 | yes, exact in radius |
| circle + uniform skip + HSV pool pre-filter (`tiling_safe`) | 1.15x [0.760-0.905] | 8.21 (9.26) | 0.9946 / 1 | 1 / 1 | 0/0; 0/0 | yes |
| tank overlap 64 (pools keep 128) | 1.17x [0.834-0.871] | 7.82 (9.26) | 1 / 1 | **0.632 / 0.625** | 0/0; 0/0 (whole images: tank +0.016/-0.013) | **no** |
| circle + tank overlap 64 (`tiling_combo`) | 1.37x [0.717-0.753] | 6.68 (9.26) | 1 / 1 | **0.632 / 0.625** | as above | **no** |
| **Stacks** | | | | | | |
| `best_exact`: fp32 snapshot + circle | 1.40x [0.706-0.734] | 6.62 (9.30) | 1 / 1 | 1 / 1 | 0/0; 0/0 | yes, exact |
| **`best_safe`: fp16 snapshot + circle** | **3.85x [0.253-0.267]** | **2.39 (9.30)** | 1 / 1 | 1 / 0.9775 (+2) | 0/0; -0.0028/-0.0023 | **yes** |
| `best_tradeoff`: `best_safe` + tank overlap 64 | 4.33x [0.226-0.238] | 2.12 (9.30) | 1 / 1 | **0.632 / 0.618** | 0/0; -0.0028/-0.0023 (whole images: tank -0.0189 R) | **no** |

Not re-timed quiet (contended numbers in the notes, rejected on accuracy or cost):

| Technique | Result | Why rejected |
|---|---|---|
| Windows of 640 / 768 / 1024 px | 18 to 25% less area at most, cost per area -5 to +18% | 768 and 1024 lose recall on whole UFMG images (tank R -0.053 and -0.284) |
| Pool overlap 96 or 64 | -8 to -15% windows | pool hits move (R 0.90 to 0.92 vs baseline) |
| Tight HSV pool filter (h 85-115, s/v >= 80, 30 px) | pool windows -38% | loses 6 of 185 pools (R 0.968) |
| Core ML Neural Engine at batch 2 to 8 | 650 to 800 ms per window | the ANE compiler rejects batch > 1; Core ML falls back to the CPU |
| Core ML fp16 on the GPU at batch 8 | fast | loses 13% of tanks (R 0.874): fp16 drift plus query rank swaps |
| ONNX Runtime + CoreML EP | about 1.1x | 60 to 75 s to load per session; CPU EP 3 to 10x slower |
| CPU (fp32 snapshot) | 2.5x slower than MPS fp32 | bf16 on the CPU 50x slower |

Notes on the table:

- `fp32 source, own batch` rows feed rfdetr's own module from a batch built on the GPU; same model call as the
  baseline, so their hits are identical (checked on vendanova, not run through `accuracy.py`).
- `circle + tank overlap 64`: accuracy is from the 30 m margin run (`tiling_combo__margin_m-30...`); the circle
  part is exact at any margin, so the 5 m version timed here differs only outside the radius.
- Core ML numbers need the exported `.mlpackage` / `.mlmodelc` files (`export_models.py`) and macOS. The ANE
  variant needs its threshold moved to 0.39 to pass the rule, and that threshold was picked on the same six mosaics.
- Load time and memory (from the same runs): the fp16 snapshot loads in 0.8 to 0.9 s on top of the checkpoint;
  TorchScript 3.8 s with a 4.3 GB MPS driver peak; inductor 3.1 s plus a 4.5 s first call; Core ML fp16 b1 4.6 s;
  Core ML ANE 0.25 s once compiled (the first compile on a machine is about 17 s per model).

### Older numbers that the quiet re-time corrected

The first rounds ran while other agents trained and benchmarked on the same GPU (baseline at 15 to 31 s instead of
7.4 s). The quiet re-time changed three conclusions:

- Core ML fp32 b8: 1.59x under contention, **1.21x** quiet. It ties the fp32 torch snapshot (1.19x).
- Core ML ANE b1: 6.45x under contention (the ANE does not share the GPU), **2.48x** quiet. Slower than torch fp16
  on an idle GPU; its value is that it leaves the GPU free.
- fp16 snapshot: 2.9x under contention, **3.1 to 3.4x** quiet. TorchScript and inductor do not beat eager fp16
  quiet either (3.22x and 3.03x vs 3.26x).

## Stacked variants

Built in `variants/_stack.py` (engine) with three presets:

| Variant | What | Batch |
|---|---|---|
| `best_exact` | fp32 snapshot, own batch, shared upload, circle skip (5 m) | 8 |
| `best_safe` | fp16 snapshot, own batch, shared upload, circle skip (5 m) | 8 |
| `best_tradeoff` | `best_safe` with water-tank overlap 64 (pools keep 128) | 8 |

Batch 16 or 32 is about 3% faster than 8 but moves one pool and one tank on the mosaics; batch 8 keeps fp16's
hits identical to batch 4, so the stacks use 8. The circle skip needs the scan's centre and radius, which
`scan.run_detector` does not pass today (see the recommendations).

Timing: one process with the baseline, `torch_fp16_predict` and the three stacks, round-robin, 5 repeats x 6
mosaics = 30 pairs each, at 500 m (`out/mosaics`) and on the synthetic 580 m mosaics (`out/mosaics580`, the
app's radius). Accuracy: `accuracy.py` (500 m, with UFMG), `accuracy580.py --skip-ufmg` (580 m, 266 pools and
161 tanks in radius), `ufmg_full.py` (65 whole UFMG test images).

| Variant | 500 m speedup [q1-q3] | 500 m median s | 580 m speedup [q1-q3] | 580 m median s | Agreement 500 m pool; tank | Agreement 580 m pool; tank | Whole-image UFMG tank dP / dR / dAP50 | Safe |
|---|---|---|---|---|---|---|---|---|
| baseline | 1 | 9.30 | 1 | 11.56 | | | | |
| fp16 snapshot alone (`torch_fp16_predict`) | 3.13x [0.317-0.324] | 2.96 | 3.07x [0.321-0.329] | 3.78 | 1/1; 1/0.9775 | not run | -0.0044 / -0.0038 / -0.0071 (as `torch_fp16`) | yes |
| `best_exact` | 1.40x [0.706-0.734] | 6.62 | 1.39x [0.692-0.734] | 8.02 | 1/1; 1/1 | 1/1; 1/1 | 0 (not run; fp32 is exact) | yes, exact |
| `best_safe` | **3.85x** [0.253-0.267] | **2.39** | **3.82x** [0.253-0.266] | **2.92** | 1/1; 1/0.9775 | 1/1; 0.9938/0.9877 | -0.0044 / -0.0038 / -0.0071 | **yes** |
| `best_tradeoff` | 4.33x [0.226-0.238] | 2.12 | 4.20x [0.226-0.247] | 2.67 | 1/1; 0.632/0.618 | 1/1; 0.665/0.743 | +0.0099 / **-0.0189** / -0.0241 | no |

- `best_safe` passes the safe rule. Pools are identical at both radii; tanks gain 2 hits at 500 m (both just over
  the 0.4 threshold) and at 580 m lose 1 and gain 2 of 161. UFMG test tiles: pools unchanged, tanks P -0.0028,
  R -0.0023. Whole UFMG images: pool P +0.0002, R +0.0013; tank P -0.0044, R -0.0038.
- `best_exact` gives the baseline's hits exactly at both radii and UFMG numbers exactly; it is the option if any
  change in output is unacceptable.
- **`best_tradeoff` does not stand out.** It is only 1.12x faster than `best_safe` (0.231 vs 0.260 at 500 m;
  0.238 vs 0.262 at 580 m), fails the agreement rule for tanks like every grid change does, and on the whole UFMG
  images its tank recall drops 0.0189 against the baseline: the fp16 drift (-0.0038) and the overlap change
  (-0.0127) add up, past both the 0.01 rule and the grid-shift noise floor (R +0.010). Not recommended.
- Every stack runs both models from one process and keeps the warm-up short: load 0.8 s, first call 2.2 s
  (`best_safe`) and 6.0 s (`best_exact`) on iraja_rio, against 9.0 s for the baseline. Peak RSS of the bench
  process with all five detectors loaded: 1.57 GB (500 m), 1.61 GB (580 m).

## End to end

`e2e_final.py`, 26 Nov 2026 16:35 to 17:29, nothing else running on the machine. Two modes, 500 m, every one of
the 6 locations, 2 rounds, the order of the two modes alternating per location and round: 24 scans, 12 pairs.
Both processes held both detectors loaded (load 2.1 s product, 1.0 s `best_safe`), pysheds warmed once
(0.13 s), the expiry-aware SAS token cache on, tiles from the main checkout's cache only. Summary by
`summarize_e2e.py` (`out/final/e2e_summary.json`).

- **seq**: what `api/server.build_scan` runs today: `scan.scan(use_context=False)`, then `context.context()`,
  product detector.
- **best**: `pipeline_concurrent.scan_concurrent` with `fast_s2`, `fast_context`, `gdal_env` (the source changes
  that kept outputs identical; not the Overpass retry policy) and the `best_safe` detector with the scan circle.

Totals, seconds:

| | seq (today) | best |
|---|---|---|
| All 12 runs: median (range) | **125.2** (108.8 to 406.4) | **46.7** (36.1 to 273.5) |
| Runs where Overpass answered | 120.5 (108.8 to 143.8), 9 runs | 46.3 (36.1 to 96.8), 10 runs |
| Pairs where Overpass answered in both (7 pairs) | 123.5 (108.8 to 143.8) | 46.7 (36.1 to 96.8) |
| Everything except Overpass | 73.2 (47.0 to 91.9): total minus the OSM call | 16.8 (12.2 to 22.4): when image, Sentinel-2 and context are all done |

Paired speedup (seq / best of the same location and round): median **2.82x** over all 12 pairs (0.41x to 8.81x);
**2.72x** (1.39x to 3.98x) over the 7 pairs where Overpass answered both times. The extremes are Overpass: it
timed out in 5 of the 24 scans (3 seq, 2 best), after 273 to 335 s, which gives the 7.6 to 8.8x pairs when it
failed in seq and the 0.41 to 0.44x pairs when it failed in best. Without Overpass the rest of the scan is 4.5x
faster (median of the 12 pairs, 3.6x to 5.6x).

Per stage, 12 runs per mode, median (range), seconds. In seq the stages add up to the total; in best they overlap,
and the total is the slowest branch.

| Stage | seq | best |
|---|---|---|
| Esri metadata + mosaic + colour detect + detector (image branch) | 7.8 (7.1 to 19.8) | 2.7 (2.4 to 2.9) |
| of which the detector (`run_detector`) | 7.12 (6.53 to 7.83) | **2.00** (1.84 to 2.22) |
| Sentinel-2 water | 18.8 (7.5 to 39.5) | 11.7 (8.2 to 22.4) (`sentinel_water_fast`) |
| OSM points (Overpass), when it answered | 51.1 (36.2 to 61.9), 9 runs | 46.2 (36.0 to 96.7), 10 runs |
| OSM points, when it timed out | 274.2 to 334.8, 3 runs | 273.3 and 273.4, 2 runs |
| Area context, whole | 42.9 (30.7 to 64.7) | 14.9 (12.2 to 18.8) (`context_concurrent`) |
| of which Landsat heat | 31.8 (21.8 to 49.0) | 11.6 (9.1 to 15.7) (`heat_parallel`) |
| of which DEM low ground | 7.5 (4.8 to 15.1) | 7.9 (5.7 to 18.4) |
| of which built mask | 4.0 (3.1 to 4.9) | 3.2 (2.9 to 4.3) |
| Places, map and gallery drawing | under 0.1 each | under 0.1 each |

In every best scan the total equals the Overpass call to within 0.1 s: Overpass is the whole critical path once the
stages overlap. The image branch, detector included, ends at 2.8 s, so in the concurrent scan the detector's 5 s
saving does not shorten the total today; it will once Overpass is cached or offline (recommendation 3), when the
scan's floor becomes the context and Sentinel-2 branches (15 to 22 s).

Outputs, checked per pair (12 pairs):

- Area context identical in 12 of 12.
- Detector sites: all 544 of seq's were matched by a best site of the same kind within 3 m; best had 4 more (548),
  2 per round, as the 500 m accuracy run predicts for fp16 (2 extra tanks of 87 just over the 0.4 threshold).
- Non-detector sites and strategic points identical in 10 of 12. The 2 differences are the two pairs where
  Overpass timed out in the best scan only (vilaolimpia_sp round 1: 1 OSM point missing; iraja_rio round 2:
  15 missing), so they come from the network, not from the code.
- Overpass returned 0 points at vendanova_bh, pampulha_bh and itaquera_sp in every scan where it answered, in both
  modes; 15 at iraja_rio, 7 at jdeuropa_sp, 2 at vilaolimpia_sp.

## Recommended changes (described only; these files were not edited)

In order of effect on a scan:

1. **api (`server.build_scan`): run the stages at the same time.** The image path (Esri metadata, mosaic, colour
   detect, detector), Sentinel-2, Overpass, places and the area context do not depend on each other.
   `pipeline_concurrent.scan_concurrent` does this with the product's own functions and joins results in the
   product's order, so `on_sites` batches and the log lines that drive the API's stage keys arrive in the same
   order. About 3x on the whole scan (see End to end).
2. **`context.py`: make the SAS token cache expiry-aware** (drop a token a few minutes before its `msft:expiry`,
   as `fast_sources.install_token_refresh` does). Today a long-running API process fails every context read with
   HTTP 403 about an hour after its first scan. A bug fix, not a speedup.
3. **`scan.py` (`get` / `osm_points`): stop paying 274 s for a failed Overpass lookup.** Drop the fallback
   `overpass.private.coffee` or give it a short timeout, and do not retry a 90 s timeout three times. Better,
   cache OSM answers per area for days, or ship the OSM categories in the same offline extracts as `places`:
   Overpass takes 31 to 57 s even when it answers and is the floor of every scan.
4. **`detector/infer.py`: load the fp16 snapshot on MPS.** After `rfdetr.from_checkpoint(...)`, on MPS only:
   `pred = pred.inference(compile=False, dtype=torch.float16)`; keep calling `pred.predict(...)` as today (variant
   `torch_fp16_predict`, 3.1x on the detector). Keep fp32 on the CPU (fp16 and bf16 are very slow there). If
   identical output matters more, use `inference(compile=False)` with no dtype instead (fp32, exact, 1.16x). Do
   not use bf16 (fails for tanks). Keep batch 8.
5. **`scan.run_detector` and `infer.Detector.detect`: pass the scan's centre and radius** and skip windows whose
   square lies farther than radius + 5 m from the centre (`variants/_stack.py`, `_windows`). Exact for every hit
   the scan keeps (it already drops hits outside the radius); 14 to 15% fewer windows. With item 4 and the own
   batch on the GPU this is `best_safe`: 3.85x at 500 m, 3.82x at 580 m.
6. **`scan.py` (`sentinel_water`): open the Sentinel-2 rasters inside a `rasterio.Env` with the GDAL options
   `context.py` already uses** (`GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR` and friends), not as process-wide
   environment. 12 opens went from 7.4 s to 5.9 s in one measured pair.
7. **`scan.py` / `context.py`: parallel reads inside Sentinel-2 and the heat stage** (`fast_sources.sentinel_water_fast`,
   `heat_parallel`, `context_concurrent`): area context 38 s to 13 s, Sentinel-2 about 1.4x, same outputs in
   every comparison. Worth it once Overpass is off the critical path (item 3).

Not recommended: TorchScript, torch.compile, channels_last, bf16, Core ML or ONNX exports for the product server
(no gain over eager fp16 on an idle GPU, or slower load, or more memory, or macOS-only files); the Core ML
Neural Engine variant only if the GPU must stay free for something else (2.48x, threshold moved to 0.39); tank
overlap 64 and bigger windows (move tank hits).

## Other architectures: what to train next

No other architecture is trained yet, so none has an accuracy number and none is recommended for the product
today. `notes/altmodels.md` timed 19 candidates with random weights (forward cost does not depend on the weights)
while the GPU was shared, against the product in fp32. Since fp16 makes the product 3.1 to 3.4x faster, the
three short-listed candidates were re-timed quiet against both (`alt/bench_quiet.py`, one process per candidate,
the same 8 real 512 px windows, batch 8, 12 rounds rotated, median per-round ratio; `out/alt/bench_quiet/`):

| Candidate (licence) | ms per window fp32 / fp16 | Per window vs product fp32 | Per window vs product fp16 | One two-class model vs today's two fp16 models |
|---|---|---|---|---|
| product RF-DETR Small (pools028) | 32.1 to 33.3 / 9.6 to 10.1 | 1 | 1 | 1 (two passes) |
| RF-DETR Small two-class (Apache-2.0) | same network | 1 | 1 | **2.0x** (one pass) |
| D-FINE-N (Apache-2.0) | 12.0 / 8.7 | 2.8x (fp32) | 0.87x fp32, **1.18x** fp16 | about 2.4x (fp16, accuracy in fp16 unknown) |
| YOLOX-tiny, raw head (Apache-2.0) | 5.0 / 2.5 | 6.4x (fp32) | 1.9x fp32, **3.8x** fp16 | about 7.7x before decode and NMS (they add 10 to 17%) |
| YOLOX-tiny with decode, top-300, CPU NMS | 5.5 / failed | 6.1x | 1.8x | about 3.6x in fp32 (torchvision's CPU NMS has no fp16 kernel; cast before NMS) |
| YOLOX-nano with decode, top-300, CPU NMS | 2.6 / failed | 10.7x | 3.4x | about 6.9x in fp32 |

What this means: against today's fp16 product, small DETRs gain little per window (D-FINE-N 1.18x), so most of
their gain is from merging two models into one; only the CNN (YOLOX) is still several times faster per window.
With `best_safe` the detector is about 2.4 s (500 m) to 2.9 s (580 m), so a two-class RF-DETR would save about
1.2 to 1.5 s per scan and YOLOX-tiny about 2 to 2.5 s, on a scan that stays above 30 s while Overpass is in it.

What to train, in order:

1. **RF-DETR Small, two classes, 512 px** (`alt/train_rfdetr.py --model small --epochs 30`). Exactly half the
   detector's forward work, the lowest accuracy risk (same backbone, resolution and code path; `infer.py` reads
   its output). About 7 min per epoch, **about 3.5 h** on a quiet M5 (the two product models took 2.55 h
   together). Score with `accuracy.py --variant baseline:runs=["<run dir>"]` and then with fp16.
2. **YOLOX-tiny, two classes** (`alt/train_yolox.py --size tiny`; MPS patches in `alt/yolox_mps.py`). The only
   candidate still several times faster than the fp16 product; stride-8 head suits 7.5 px tanks. **About 1.5 to
   2.8 h** quiet for 150 epochs from COCO weights (estimated from a contended smoke test divided by 3 to 6). The
   biggest unknown in accuracy. Score with `variants/yolox2cls.py`.
3. **D-FINE-N, two classes** (`alt/train_hf.py --model dfine_n --epochs 80`). **About 1.6 to 3.2 h** quiet
   (same estimate method). After fp16 it is only 1.18x per window over RF-DETR, and its HGNetv2-B0 backbone is
   much weaker, so it ranks below YOLOX now.

Before any of these: the two-class set (`out/alt/twoclass/`) is pseudo-labelled, and about a quarter of the
pseudo-tanks are wrong (the tank model's UFMG precision is 0.75). Loss masking (no classification loss for the
class a tile's humans did not label) is not implemented and is the better fix for tanks. Excluded: Ultralytics
models (AGPL-3.0; the repo goes public), 384 px inputs (tanks shrink to about 5.6 px, or the window count eats
the gain), LW-DETR-tiny (100 queries for up to 95 tanks per tile).

## Files

| File | What |
|---|---|
| `variants/_stack.py`, `variants/best_safe.py`, `best_exact.py`, `best_tradeoff.py` | the stacked variants |
| `final_queue1.sh`, `final_queue2.sh` | the quiet re-time and accuracy runs, one process at a time |
| `analyze_final.py` | paired ratios from the final benches -> `out/final/ratios.json` |
| `collect_results.py` | ratios joined with accuracy -> `out/final/summary.json` and the table above |
| `e2e_final.py` | the end-to-end A/B -> `out/final/e2e.json` |
| `summarize_e2e.py` | medians, ranges, pairs and output checks of the A/B -> `out/final/e2e_summary.json` |
| `alt/bench_quiet.py` | quiet re-time of the alternative architectures against fp32 and fp16 RF-DETR |

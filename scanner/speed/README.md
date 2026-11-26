# Scan speed harness

How long a scan takes, where the time goes, and a harness to try faster detector variants without losing
accuracy. Measured 26 Nov 2026 on an Apple M5 with 16 GB (MPS, torch 2.15, rfdetr 1.12.1), on AC power.

**Results and recommendations: [`RESULTS.md`](RESULTS.md).** This page is the harness and the baseline.

Everything runs from the repo root with the worktree's `.venv`; outputs go to `scanner/speed/out/` (gitignored).

```bash
.venv/bin/python -I scanner/speed/make_mosaics.py                 # out/mosaics/<loc>.npz + out/locations.json
.venv/bin/python -I scanner/speed/make_mosaics.py --synthetic580  # timing-only 580 m mosaics (see below)
.venv/bin/python -I scanner/speed/accuracy.py --variant baseline --make-ref   # reference hits + UFMG baseline
.venv/bin/python -I scanner/speed/bench_detector.py --variant baseline --variant NAME:k=v --repeats 5
.venv/bin/python -I scanner/speed/accuracy.py --variant NAME:k=v               # agreement + UFMG + verdict
.venv/bin/python -I scanner/speed/bench_scan.py --runs 2          # end-to-end API path, per stage
.venv/bin/python -I scanner/speed/profile_detector.py --loc vendanova_bh
```

Tiles are read only from the main checkout's cache (`scanner/cache/esri19`); nothing here fetches Esri tiles.
Run one heavy process at a time: each loads both detectors (about 1.3 to 1.5 GB RSS, 1.3 GB MPS driver memory).

## Files

| File | What it does |
|---|---|
| `common.py` | Paths, the six `LOCATIONS`, mosaic loading, variant loading (`load_variant`, `make_variant("name:k=v")`), memory and MPS helpers, `window_stats` |
| `make_mosaics.py` | Builds each location's 500 m mosaic from the tile cache only (missing tiles stay black) |
| `variants/` | One module per detector variant; `baseline.py` is the product detector unchanged |
| `bench_detector.py` | Detector micro-bench: loads all variants, one warm-up, then round-robin repeats with MPS sync |
| `accuracy.py` | Agreement with the baseline on the mosaics, UFMG test split, and the safe verdict |
| `bench_scan.py` | `api/server.build_scan()` with every stage wrapped in a timer |
| `profile_detector.py` | Phase timers inside `detect()`, cProfile, batch-size scaling, first calls after load |

## Variant interface

A variant is a module `variants/<name>.py` with `make(**kw)` returning an object with:

```python
detect(im, ox, oy, z, mpp, center=None, radius=None) -> list[hit]   # same hits as infer.Detector.detect
close()                                                             # free models (common.free_variant also gc's and empties MPS)
```

`im` is the BGR mosaic, `ox, oy` its global pixel origin at zoom `z`, `mpp` its metres per pixel. `center`
(lat, lon) and `radius` (m) are given so a variant may skip windows outside the scan circle; the baseline ignores
them. Keyword arguments come from the spec string: `--variant baseline:batch=4` calls `make(batch=4)` (values are
JSON). Hits keep infer.py's shape (`kind`, `lat`, `lon`, `score`, `px`, `py`, `w_m`, `h_m`, ...).

**Safe rule.** A variant is safe when, per class (pool, water_tank), its recall and precision against the
baseline's hits are both >= 0.97 on the saved mosaics (pooled over locations, hits within the radius, matched
within 3 m), and its UFMG test precision and recall are each within 0.01 of the baseline's. `accuracy.py` writes
this verdict (`safe`, `reasons`). A time without this agreement is not a result.

## Locations

Public points only (none from `api/cache`). Only four points are fully cached at radius 500; the two Vila
Olímpia/Jardim Europa points are partial, and their black holes exercise the black-window skip.

| Location | Source of the point | Imagery date | Tiles (missing) | Mosaic px | Windows per model (black) | Mean V |
|---|---|---|---|---|---|---|
| vendanova_bh | scanner/README, bundled example | 2025-12-25 | 256 (0) | 4096 | 121 (0) | 117 |
| pampulha_bh | scanner/README, BH eval window | 2025-12-25 | 256 (0) | 4096 | 121 (0) | 72 (dark) |
| iraja_rio | scanner/README, Rio eval | 2025-06-16 | 272 (0) | 4352 | 121 (0) | 107 |
| itaquera_sp | scanner/README | 2025-06-04 | 272 (0) | 4352 | 121 (0) | 108 |
| jdeuropa_sp | scanner/eval/sp | 2025-04-08 | 256 (74) | 4096 | 121 (21) | 85 |
| vilaolimpia_sp | research low-ground compare.py | 2025-04-08 | 272 (33) | 4352 | 121 (7) | 85 |

SP points are at about 0.274 m/px and are resized to 0.28 before detection; BH and Rio are not. Exact
coordinates and documentation are in `common.py`; imagery metadata in `out/locations.json`.

Baseline hits on the whole mosaic (pools/tanks): vendanova 52/74, pampulha 200/11, iraja 33/38, itaquera 26/30,
jdeuropa 16/4, vilaolimpia 5/2. Within 500 m: vendanova 26/39, iraja 16/23, itaquera 16/12 (the numbers in
`scanner/README.md`), pampulha 115/9, jdeuropa 11/4, vilaolimpia 1/0. The detector is deterministic: two runs
agree at 1.0.

## End to end: the API path at radius 500

`bench_scan.py`, models loaded once (like `warm_models()`), each location run once then again. Run 1 is the
complete path (`out/bench/scan_2026-11-26T113351.json`). Seconds:

| Stage | vendanova | pampulha | iraja | itaquera | jdeuropa | vilaolimpia | median |
|---|---|---|---|---|---|---|---|
| Esri metadata + mosaic (cache) | 0.7 | 0.5 | 0.6 | 0.5 | 0.5 | 0.4 | 0.5 |
| Colour pipeline | 0.1 | 0.2 | 0.2 | 0.2 | 0.3 | 0.2 | 0.2 |
| **Detector** | 7.8 | 7.3 | 7.3 | 7.3 | 6.7 | 6.9 | 7.3 |
| Sentinel-2 water (Planetary Computer) | 15.2 | 27.7 | 10.6 | 19.9 | 16.5 | 20.6 | 18.2 |
| OSM points (Overpass) | 36.2 | 39.9 | 40.3 | 49.4 | 41.2 | 47.9 | 40.8 |
| scan() total | 60.3 | 75.5 | 58.9 | 77.4 | 65.1 | 76.1 | 70.3 |
| Context: built mask (WorldCover) | 3.8 | 3.1 | 3.6 | 3.4 | 2.3 | 2.3 | 3.3 |
| Context: heat (10 Landsat scenes) | 34.9 | 27.0 | 20.0 | 28.4 | 13.7 | 14.3 | 23.5 |
| Context: low ground (DEM + pysheds) | 8.4 | 6.6 | 5.3 | 7.4 | 6.7 | 6.3 | 6.7 |
| context() total | 47.3 | 36.8 | 29.0 | 39.2 | 22.8 | 23.0 | 32.9 |
| Place name + route (Nominatim, OSRM) | 1.9 | 2.6 | 3.8 | 2.1 | 1.5 | 1.5 | 2.0 |
| **API total** | 109.7 | 115.0 | 91.8 | 118.8 | 89.5 | 100.7 | **105.2** |

- A scan takes about 90 to 120 s. The detector is about 7 s of it (7%). The rest is network: Overpass (about
  40 s), Landsat heat (about 25 s), Sentinel-2 water (about 18 s), DEM low ground (about 7 s).
- Run 2 (same process): detector 7.2 to 7.3 s, but three points ran at 14.6 to 15.9 s (the slow phase below).
  Overpass took 215 s once (vilaolimpia, 254 s total). Context failed in run 2 from pampulha on with a
  `RasterioIOError` reading Planetary Computer blobs, so run 2 totals (63 to 119 s) skip it; the API catches this
  and the scan still returns. Place name and route are cached in-process on run 2.
- Cold start (once per server): import torch 0.4 to 0.6 s, import rfdetr 1.4 to 1.6 s, both checkpoints 0.55 to
  0.64 s; about 0.9 GB RSS after load. The first detect after load is 0.5 to 3 s slower (MPS warm-up).
- Detector `detector_infer` is the inference only; the model is loaded at start-up, so `run_detector` adds nothing.

## Detector per location

`bench_detector.py --variant baseline --repeats 5` (`out/bench/20261126-120634_baseline_micro2.json`), seconds:

| Location | Windows run (2 models) | Hits | Median | Min | Max |
|---|---|---|---|---|---|
| vendanova_bh | 242 | 126 | 7.40 | 7.20 | 7.52 |
| pampulha_bh | 242 | 211 | 7.43 | 7.17 | 7.54 |
| iraja_rio | 242 | 71 | 7.39 | 6.93 | 7.49 |
| itaquera_sp | 242 | 56 | 7.46 | 7.11 | 7.59 |
| jdeuropa_sp | 200 | 20 | 6.79 | 6.54 | 7.07 |
| vilaolimpia_sp | 228 | 7 | 7.07 | 6.86 | 7.39 |

Load 2.8 s, warm-up 7.9 s, peak RSS 1.37 GB, MPS driver 1.29 GB.

**It does not depend on what the image shows.** Pampulha (211 hits, dark lagoon imagery) costs the same as
Irajá (71 hits) and Itaquera (56). Time follows the number of non-black windows only, at about 30 ms per window
per model: jdeuropa skips 42 black windows and is 0.6 s faster. Resizing the SP mosaics costs nothing visible.

**At the app's radius (580 m).** `demo/app.js` asks the API for 580 m (`SCAN_R`), so the mosaic covers about
620 m. Those tiles are not all cached (35 to 114 missing per point), so `--synthetic580` reflects the 500 m mosaic
out to the 580 m size, for timing only (`out/bench/20261126-121316_baseline_r580.json`, 3 repeats):

| Location | Windows per model (black) | Median s |
|---|---|---|
| vendanova_bh | 144 (0) | 9.27 |
| pampulha_bh | 144 (0) | 8.93 |
| iraja_rio | 169 (0) | 10.44 |
| itaquera_sp | 156 (0) | 9.97 |
| jdeuropa_sp | 144 (44) | 6.36 |
| vilaolimpia_sp | 169 (16) | 10.19 |

So the real app pays about 9 to 10.5 s per scan for the detector, 62 ms per window for both models.

**Where the 8 to 51 s in past API runs came from.** The cached API scans (only their seconds and timestamps were
read) show 8.0 s at radius 500 and, at 580, mostly 9.8 to 13.2 s with spikes of 23 to 54.6 s. The model load was 0
in all of them and the time did not follow the hit count. The window count explains 9 to 13 s. The spikes match
a slow phase seen twice here: in the first micro-bench every call ran 2.3 times slower (about 16.3 s instead of
7.0 s) for about 5 minutes and then stopped at once, and in the scan bench three run-2 detector calls took 14.6 to
15.9 s. `pmset` showed no thermal warning or low-power mode. The likely cause is other GPU or memory load on the
machine (training jobs, other heavy processes, other agents) or the GPU power state; it is not the image. A
smaller effect: a steady 5 to 10% upward drift over a few minutes of back-to-back calls (warming up).

## Profile of one detect() (vendanova_bh)

`profile_detector.py` (`out/profile/vendanova_bh.json`). Median detect() 7.63 s; 32 batches, 242 crops, 179 boxes
before NMS. The instrumented copy gives the same hits as the Detector.

| Phase | Seconds | Share |
|---|---|---|
| Resize to 0.28 m/px, BGR to RGB | 0.000 | 0% |
| Cut windows (slice, black check, pad) | 0.021 | 0.3% |
| rfdetr `_prepare_batch` (to tensor, normalise, resize, to MPS) | 0.229 | 3.0% |
| **Forward pass** (`_run_inference_batch`) | **7.35** | **96.4%** |
| rfdetr `_decode_batch` | 0.023 | 0.3% |
| Edge filter, NMS, hits | about 0 | 0% |

Each model is about 3.8 s. cProfile puts 6.2 s of self time in `Tensor.to`, which is where Python waits for the
MPS queue: the time is GPU compute in the transformer, not Python overhead.

Forward-pass scaling, pools model, the same 64 windows:

| Batch | 1 | 2 | 4 | 8 (product) | 16 |
|---|---|---|---|---|---|
| ms per window | 37.3 | 32.7 | 31.1 | 34.4 | 34.1 |

Batch 4 is about 10% faster than the product's batch 8. The first three calls after load: 7.87, 7.37, 7.65 s.
The MPS driver reached 2.3 GB in this process.

## UFMG test split, baseline

`accuracy.py --variant baseline` (`out/accuracy/baseline.json`). Each 512 px test tile goes through detect() as
its own mosaic; precision and recall at IoU 0.5 over the hits returned at threshold 0.4. AP50 is computed over
those hits only, so it is lower than the training report's (pools 0.943, tanks 0.675), which scores all boxes.

| Class | Tiles | Predicted / GT / TP | Precision | Recall | AP50 (thr 0.4) | ms per tile |
|---|---|---|---|---|---|---|
| pool | 176 | 1258 / 1213 / 1098 | 0.8728 | 0.9052 | 0.8911 | 73.8 |
| water_tank | 170 | 3827 / 4375 / 2852 | 0.7452 | 0.6519 | 0.5796 | 73.3 |

## Where to look for speed

- The forward pass is 96% of the detector. Candidates: rfdetr's own `model.inference(...)` export path (rfdetr
  warns that the model "is not optimized for inference"), with `compile`/torchscript or an eager export-mode
  forward; fp16 or bf16 on MPS; batch 4; Core ML or ONNX Runtime (CoreML provider); a smaller or merged model.
- Skip windows outside the scan circle (`center`, `radius`): at 580 m the square mosaic is about 1.3 times the
  circle's area.
- Both classes run the same backbone on the same windows; one two-class model would halve the work (needs
  retraining and its own accuracy check).
- For the scan as a whole, the detector is 7 s of about 105 s. Overpass, Landsat heat and Sentinel-2 dominate
  and run one after another; running them in parallel or caching them per area would save far more.

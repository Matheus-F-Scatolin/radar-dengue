# The whole scan, not the model

The question: how long does the API's scan take end to end, and how much of it is waiting that can overlap or go
away? The model is one stage among five. Numbers are in `out/pipeline.json` (runs, checks, and a `summary` block).
Scripts: `pipeline_concurrent.py` (the concurrent scan and the A/B bench), `fast_sources.py` (faster network stages,
the Overpass policy, the token fix), `summarize_pipeline.py`, `profile_network.py`, `probe_overpass.py`.

## Bottom line

- Today a scan through the API path (`scan.scan(use_context=False)` then `context.context()`) takes a median
  **137 s** (96 to 362 s, 12 runs, 6 locations). Almost all of it is waiting on the network, one source after
  another: Overpass about 45 s, the area context about 39 s, Sentinel-2 8 to 26 s, the detector about 30 s (on a
  busy GPU; other agents were training and benchmarking at the same time, so the detector ran 3 to 4 times slower
  than alone).
- Running the independent stages at the same time (`scan_concurrent`, product functions unchanged) gives a median
  **43 s** (35 to 276 s). Paired by location and round, seq/conc is 3.2x (0.5 to 8.8x); without the Overpass wait it
  is 2.3x (1.8 to 2.6x). Same sites, strategic points, counts and context in every run where Overpass gave the same
  answer to both paths.
- On top of that, parallel reads inside the context and Sentinel-2 stages (`fast`) bring the area context from 38 s
  to 13 s (2.9x) and Sentinel-2 from about 16 s to 10 s (1.4x). The whole scan does not get faster in the median
  (42 s) because the critical path is then Overpass (about 40 s for any answer at all). Without the Overpass wait,
  `fast` is 2.8x faster than sequential (2.1 to 4.4x) and 1.2x faster than `conc`.
- Overpass is the floor and the main source of slow scans. Every successful request took 31 to 57 s, even
  `/api/status` (no query at all) took 37 to 50 s, and when the main instance answers 502 the fallback instance
  (`overpass.private.coffee`) never answers: the product then spends 3 x 90 s on it, so a failed OSM lookup costs
  274 s. 6 of 36 bench runs lost OSM; no retry after a timeout ever succeeded.
- Found a product bug: `context._token` caches Planetary Computer SAS tokens for the life of the process and they
  expire within the hour, so a long-running API process fails every context read with HTTP 403 about an hour after
  its first scan. The first bench attempt hit it (3 of 3 runs at one location); with an expiry-aware cache, 0 of 36.

## How the API's scan spends its time (sequential, product code)

Medians over 12 runs (2 per location), seconds:

| stage | median | range | notes |
|---|---|---|---|
| Overpass (OSM points) | 44.6 | 37.9 to 274.8 | a success is 38 to 57 s; a failure is 274 s |
| area context | 38.8 | 28.4 to 43.9 | Landsat heat 27 s of it, DEM low ground 5 to 9 s, WorldCover 3 s |
| detector (RF-DETR, two models) | 29.9 | 14.4 to 34.2 | busy GPU, see above |
| Sentinel-2 water | 18.6 | 7.7 to 25.9 | depends on how many cloudy scenes come before a clear one |
| Esri metadata, mosaic from cache, colour detect, places, drawing | about 1.5 | | `esri_metadata` once took 13.6 s (one slow request) |

Does it change with the image? Not much through the model: the detector took 22 to 36 s at every location, and the
mosaic is the same size everywhere. What changes per place is the network: Sentinel-2 (7.7 s in Irajá, where the
first scene is clear, up to 26 s in Pampulha) and Overpass luck.

Request-level profile of the network stages (`profile_network.py`, Venda Nova, one run): Sentinel-2 13.3 s = 12
raster opens 7.5 s + reads 4.0 s + STAC and token 1.9 s; heat 31.1 s = 32 Landsat reads, one after another
(28.5 s); low ground 12.9 s (DEM read 5.5 s); WorldCover 3.4 s.

## What was tried

All variants import the product modules and change nothing in them.

### 1. `scan_concurrent` (mode `conc`): orchestration only

The main thread runs the image path (Esri metadata, mosaic, `on_mosaic`, colour detect, detector, merge); four
threads start at t=0 for Sentinel-2, Overpass, places and the context (WorldCover, heat, low ground). Results are
joined in the product's order (image, sentinel-2, osm, places, context), so `on_sites` batches and the log lines
that drive the API's stage keys arrive in the same order; the context's log lines are buffered and released after
the scan's. Errors are caught and recorded exactly as `scan()` and `build_scan()` record them. Every stage function
is the product's own.

| | seq | conc |
|---|---|---|
| total, median (range) | 136.8 s (96.3 to 361.6) | 42.7 s (34.7 to 275.5) |
| without the Overpass wait | 88.0 s (55.4 to 101.6) | 37.5 s (28.5 to 49.8) |
| paired speedup, total | | 3.2x (0.5 to 8.8) |
| paired speedup, without Overpass | | 2.3x (1.8 to 2.6) |

The one 0.5x pair is an Overpass failure in the `conc` run (275 s) against a success in the `seq` run.
The detector does not slow down noticeably with the network threads beside it (fast/seq-conc median ratio 0.94).

What the API would see: `on_sites` for Sentinel-2 now comes right after the image batch instead of when Sentinel-2
finishes (it is ready earlier but held to keep the order). To let the page show each source as soon as it lands,
the join order would have to change; that changes the order of batches and log lines, so it is left as an option.

### 2. `sentinel_water_fast` (part of mode `fast`)

Same STAC search and the same first clear scene in STAC order; B03 and SCL of the next candidates are read ahead
4 at a time, B08 and B11 together, the one-year history search is sent at the start and every history month is in
flight at once (12 threads instead of 6). Stage time 1.4x faster (per-location ratios 0.97 to 1.78; no gain in
Irajá, where the first candidate is already clear). Same ponds, same date, same masks in every run.

### 3. `heat_parallel` and `context_concurrent` (part of mode `fast`)

Heat reads the Landsat scenes (lwir11 + qa_pixel) 8 at a time, consumed in the product's order and stopped at the
same 10 clear scenes; WorldCover and the DEM low ground start together, heat starts as soon as the built mask
exists. Heat 27 s to 10 s (2.75x), whole context 38 s to 13 s (2.9x, per location 2.5 to 3.1x). The context
results (heat anomaly, low ground, scene list, text) were identical to the sequential ones in all 24 comparisons.

### 4. `gdal_env` (part of mode `fast`)

`sentinel_water` opens rasters without the GDAL options `context.py` uses, so GDAL lists the bucket directory on
each open. Setting them for the process (`GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR` and friends) took the 12 opens
from 7.4 s to 5.9 s and Sentinel-2 from 13.7 s to 11.7 s (one pair, Venda Nova, 1.17x). Not measured on its own in
the A/B; it is inside the `fast` numbers. It sets process-wide environment, so in the product it belongs in
`scan.py` next to the reads, not as a global.

### 5. `osm_points_policy`: no triple retry of a dead request

The product's `get()` tries each Overpass instance 3 times with a 90 s timeout, so the worst case is 540 s. The
policy gives each instance one attempt on a timeout and one quick retry (after 3 s) on a fast error.

Result: failures cost 95 s instead of 274 s (3 failures each way in the bench), which helps the worst case. It did
not change how often OSM was lost (fast 3 of 12, seq 2 of 12, conc 1 of 12; too few to tell apart), and in 0 of 4
product failures did a retry rescue the request (no successful request took longer than 57 s, so none succeeded
after a timeout). The likely cause, from the timings and the probe below: the main instance answers 502 within a
second, the product retries it 3 times at once, then waits 3 x 90 s on a fallback that never answers (274 s ≈
3 x 90 s + 3 quick 502s; the policy's 95 s ≈ two quick 502s + 3 s + one 90 s timeout). Not a safe change on its own: it does not lose answers the
product would have found in this bench, but 12 runs cannot show that.

### 6. Overpass query header (`probe_overpass.py`)

Hypothesis: a smaller declared `maxsize` gets the query admitted sooner. Three alternating pairs against
overpass-api.de: 5 of 6 queries answered 502 in under a second, one (`maxsize`) succeeded in 57.9 s, and
`/api/status`, which runs no query, took 37 to 50 s. The wait is in front of the query engine, so the header
cannot fix it. Inconclusive on the header itself; not worth more requests to a shared public service.

### 7. Expiry-aware SAS token cache (`fast_sources.install_token_refresh`)

Keeps `context._tok` but drops a token 5 minutes before its `msft:expiry`. All modes in the final bench run with
it. This is a bug fix for the API process, not a speedup.

## Waste that turned out not to be waste

- Places: `places.py` already keeps the csv.gz rows in memory (`_ROWS`); the stage takes 0.0 to 0.1 s.
- Drawing (map, gallery, context.png): 0.1 to 0.3 s in total.
- pysheds/numba compile: 0.24 s once per process, 0.01 s after; warming it at server start saves nothing visible.
- The context reads a 10 km box for the heat baseline; that is by design, not an oversized window.
- Minor and left alone: Sentinel-2 asks for a new token on every call (0.2 to 0.6 s); two STAC searches per scan
  (scene and history); the API re-mosaics from the tile cache after the scan (about 0.2 s); the place name lookup
  (Nominatim, 0.3 to 2.3 s) could start with the scan.

## Recommendations, in order

1. Fix the token cache in `context.py` (expiry-aware, or no cache): the API breaks after an hour without it.
2. Run the stages concurrently in `build_scan` (`scan_concurrent`): 3x faster in the median, same output.
3. Overpass: drop `overpass.private.coffee` (it never answered: 90 s timeouts here, 30 s timeouts on `/api/status`)
   or give it a short timeout, and stop retrying a 90 s timeout 3 times. Better still, cache OSM answers per area
   for days (the tags change slowly) or ship the OSM categories in the same offline extracts as `places`, which would
   take the 40 s floor out of every scan.
4. Then the parallel reads in heat and Sentinel-2 (`fast`): context 2.9x, Sentinel-2 1.4x. They matter once Overpass
   stops being the critical path; with a quiet GPU the image path is about 10 s, so a scan without Overpass would be
   bounded by the context (13 s with `fast`, 37 s without).

## Method

- `pipeline_concurrent.py --rounds 2`: 6 locations from `common.LOCATIONS`, 3 modes (`seq` = the API path with
  product code, `conc`, `fast`), mode order rotated by round and location, GDAL's in-process `/vsicurl/` cache
  cleared before every run, detector loaded and warmed once. Esri tiles come from the main checkout's cache only
  (tile fetches are blocked; the two partial locations use the cache-only mosaic). Started 13:02, 36 runs.
- Equality: `canonical()` drops `run_at` and the detector timing; everything else in meta (counts, sources,
  Sentinel-2, OSM, context) and every site and strategic point must match the sequential run of the same round.
  Result: 16 of 24 checks identical; the other 8 differ only because Overpass failed in one of the two runs. In those
  8, the non-OSM sites match exactly (ignoring ids, which are renumbered), and the non-OSM strategic points match
  except in Irajá round 1, where Overture points that duplicate OSM points are dropped when OSM answers (the product's
  own dedupe). No difference came from the orchestration.
- Times are noisy: other agents used the GPU and CPU through the whole bench. Ratios are paired by location and round.
- A first attempt (`out/pipeline/ab_attempt1_tokens_expired.json`) was stopped after 9 runs when the token bug
  showed up; its numbers agree with the final run.

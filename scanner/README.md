# Scanner: candidate breeding sites around any point

`scan.py` generalises the Brumadinho pipeline ([research/satellite/01](../research/satellite/01-detector-brumadinho.md)): give it a latitude and a
longitude (the location a person shares) and a radius, and it lists candidate *Aedes* breeding sites inside
that circle, ranked by priority and distance.

```bash
.venv/bin/python scanner/scan.py -19.8165 -43.9555 --radius 500
```

Default radius is **500 m** (allowed 100–1000). Two reasons: *Ae. aegypti* rarely flies more than a few hundred
metres in its life, so 500 m already covers every site that can reach the person's house; and it is about
250 tiles at zoom 19 (one minute cold, seconds when cached) against ~1,000 for 1 km.

Outputs in `out/<lat>_<lon>_<radius>m/`: `sites.json` (`sites`, `strategic` and `meta`: imagery date,
Sentinel-2 scene, counts, what was filtered, credits), `sites.csv`, `sites.kml`, `map.jpg` (circle and
numbered markers, red = high, orange = medium, blue = low priority), `gallery.jpg` (crop per site, first 60:
50 m, 25 m for water tanks, 120 m for ponds) and, when the crop classifier runs, `gallery_dropped.jpg` (the
colour-detector hits it rejected, captioned with its label and probability, for checking what it threw away).

## Pipeline (v2, 17 Nov 2026)

Each detection is a place to check, never a focus.

1. **Imagery.** Esri World Imagery mosaic around the point at the deepest zoom Esri's tilemap has for at least
   half of the square: 19 (0.28 m/px) where it can, else 18, 17 or 16. A tile Esri has no picture for (its grey
   "Map data not yet available" tile) is cut from the nearest level above.
2. **Pools and water tanks: trained detectors** (`detector/`, README there). Two RF-DETR Small models,
   `pools028` and `tanks028`, trained on UFMG's BH-Pools / BH-WaterTanks (Google Earth imagery resampled to
   0.28 m/px), run on the mosaic in 512 px tiles, score ≥ 0.4 (the threshold of the detector eval, not tuned).
   Sites get `kind` `pool` or `water_tank`, `source: "detector"`, `score`, `detector` (`rfdetr:<run>`), and
   box size `w_m`, `h_m`. `meta.detector` has the runs, threshold, hits within the radius
   (`hits_in_radius`), dtype, tiles run, seconds, how many colour pool hits inside the radius it replaced and
   how many of those it matched within 3 m, and the credit **"Imagery ©
   Google Earth (training data) · UFMG BH-Pools/BH-WaterTanks"**, which is also in `meta.credits`.
3. **Tarps: off by default.** The detectors have no tarp class. With `--tarps` (`use_tarps=True`) the colour
   detector + crop classifier (section below) supply tarps; the classifier's pool and tank calls are
   discarded and a tarp within 3 m of any detector hit is dropped as the same object. Off because in the
   test scans below it was mostly noise: 28 tarps listed across three points, about 6–7 plausible from the
   galleries. Most clearly blue tarps and blue covers are found anyway, by the pool detector (as `pool`). With
   tarps off and the detectors on, the classifier does not run (saves about 6 s and its 600 MB model).
4. **Ponds:** Sentinel-2 open water, minus anything within 25 m of a pool site.
5. **Strategic points.** OpenStreetMap (Overpass) as before, plus business registers from `places.py`
   (PBH Atividade Econômica in BH, Overture Maps Places elsewhere; `places/README.md`), deduplicated at 40 m
   with OSM first. They go under their own key, `strategic`, ids `s01`…, each with `source` (`osm`,
   `pbh-atividade-economica`, `overture`), `ref` (register id), `detail` (CNAE code or category) and
   `confidence`. No names: `places.py` never reads them, and OSM names are removed in `strategic`. The OSM
   points also stay in `sites`, as before, so `strategic` is a superset of the OSM sites. `meta.places` has
   counts by source; the register credits are in `meta.credits`.
6. **Area context** (`context.py`): surface heat and houses on low ground by a stream.

**Requirements.** `detector/requirements.txt` (rfdetr 1.12.1, torch) in the same `.venv`; weights in
`detector/runs/pools028` and `tanks028` (gitignored; `detector/get_weights.sh` downloads them from the
GitHub release, about 255 MB, with `gh` when it is signed in, else with `curl`).

**Fallbacks.** At zoom 18 (`meta.detector.skipped`; the models were trained at 0.28 m/px), with
`--no-detector`, or when torch, rfdetr or the weights are missing (`meta.detector.error`), pools and open
tanks come from the colour detector + classifier as before (kind `tank`, not `water_tank`). Tarps stay off
in a fallback too: the colour detector's tarp hits are counted in `meta.tarps` but not listed unless
`--tarps` is on (before 19 Nov 2026 a fallback scan listed them). `--no-places`
skips the registers; a `places.py` failure is recorded in `meta.places.error`.

**Output changes for `api/`.** Nothing removed or renamed; `scan()` takes two new keyword arguments at the end
(`use_detector=True`, `use_places=True`) and returns a new `strategic` key. New: site kind `water_tank`
(priority 2, "Caixa d'água"), site `source` value `detector`, site fields `score`, `detector`, `w_m`, `h_m`,
`meta.detector`, `meta.places`, `meta.credits`. Changed meaning: with the detector on, `pool` sites come from
it, `tank` (the colour detector's "open tank or small pool") and `tarp` no longer appear, and rooftop tanks
are `water_tank`; `meta.classifier` says `skipped`. A site's `source` is now kept when it arrives set
(detector), instead of always being computed. New keyword arguments, at the end: `use_detector=True`,
`use_places=True`, `use_tarps=False`. Cost: about 5 s per process to load both models (the API keeps them),
then 9–13 s per 500 m scan on Apple MPS; peak memory 1.5–2.3 GB per scan process. (Since 26 Nov 2026 the
models run in float16 on MPS: about 2 s per 500 m scan; `docs/decisions.md`.)

## Sources

| Source | Finds | Notes |
|---|---|---|
| Esri World Imagery tiles + RF-DETR detectors (`detector/`) | pools, rooftop water tanks | Zoom 19 only. Trained on UFMG BH-Pools / BH-WaterTanks; credit "Imagery © Google Earth (training data) · UFMG BH-Pools/BH-WaterTanks". |
| Esri World Imagery tiles, colour + classifier | blue tarps (`--tarps`); pools and open tanks when the detectors do not run | Zoom 19 (0.28 m/px) where Esri has it, else 18. Capture date read from Esri's metadata layer per point: BH centre 25 Dec 2025, Brumadinho 2 Jun 2023. |
| Sentinel-2 L2A (Planetary Computer) | ponds and reservoirs ≥ 300 m² | Latest scene in 120 days with < 5 % cloud in the circle. Rivers dropped by shape (long, thin or leaving the frame). |
| OpenStreetMap (Overpass) | tyre shops, car repair, scrap yards, recycling centres, cemeteries, building sites, landfills, brownfields | The "pontos estratégicos" the health service visits every 15 days. One instance (overpass-api.de); a fast error is retried once after 3 s, a 90 s timeout is not. |
| Business registers (`places.py`) | tyre shops, car repair, scrap yards, recycling and similar | PBH Atividade Econômica (BH, CC-BY) and Overture Maps Places (CDLA-Permissive-2.0); local extracts in `cache/places/`. Codes and points only, no names. Under `strategic`. |

## Changes from the Brumadinho code

- Everything that was hard-coded (box, Sentinel-2 scene ID, the 14 hand-picked pond indices, 0.56 m/px) is now
  derived from the point.
- **Pool colour check.** At zoom 19 in Venda Nova the original per-pixel thresholds returned 45 pool/tank hits
  of which only 14 were pools; the rest were grey-blue roofs, glass and solar panels. A fixed colour rule
  did not transfer between images (one that worked in BH dropped 45 of 51 Brumadinho pools), so the check
  is now relative: gray-world white balance of the mosaic, then mean blue−red on the blob's core ≥ 80.
  On the hand-labelled hits:

  | Image | Real pools kept | False hits kept |
  |---|---|---|
  | Venda Nova, BH (zoom 19, Dec 2025) | 13 of 14 | 5 of 29 |
  | Brumadinho (zoom 18, Jun 2023) | 50 of 51 | n/a (almost all were pools) |

  This is tuned on two images and 94 labels. It is a prototype rule, not a validated classifier.
- **Tarps:** blobs with mean brightness V < 100 are dropped. In Brumadinho the four "tarps" that were
  shadows in tree canopy had V 73–95, the rest 110+.
- The unreliable "greenish" pool tone was removed.

## Second stage: crop classifier (17 Nov 2026)

Since v2 this runs only when the detectors do not (`--no-detector`, or their fallback) or with `--tarps`.
At zoom 19 the colour rules above are replaced by a classifier. The colour detector runs without its two cuts
(blue−red ≥ 80, tarp V ≥ 100), pool and tarp hits are deduplicated against each other (8 m), and each
candidate's 24 m crop is embedded with frozen RemoteCLIP ViT-B/32 and classified by a logistic regression into
pool / water_tank / tarp / not_a_target. Pool, water_tank and tarp are kept (as `pool`, `tank`, `tarp`); the
rest are dropped. The decision is the most probable class; no threshold is tuned.

- Model: `classifier/model.json` (coefficients, scaler, label map, backbone id; 41 KB, no image data), trained
  on all 649 silver-labelled candidates of the five eval cities (training scripts in git history, commit
  `ab09525`). Inference code: `classifier/stage2.py`. Evaluation, leave one city out: keep/drop precision 0.87, recall 0.94 pooled vs 0.67 /
  0.75 for the colour rule; details and the Recife failure in `classifier/README.md`.
- Requirements: `classifier/requirements.txt` (torch, open_clip). The RemoteCLIP weights (Apache-2.0) download
  from Hugging Face on first use (~600 MB).
- Fields added, nothing removed: per site `classifier` = {label, p, p_target} (p of the winning class;
  p_target = 1 − P(not_a_target)) and `det_kind` (the colour detector's kind); `meta.classifier` = model id,
  device, candidates, kept, dropped, counts by label, how many the colour rule would have kept, agreement with
  it, seconds.
- Falls back to the colour rule, saying why in `meta.classifier`: at zoom 18 (`skipped`; the model only saw
  zoom-19 crops), if torch, open_clip or the weights are missing (`error`), or with `--no-classifier`.
- Cost: about 5 s per process to import torch and load the model (once; the API keeps it loaded), then about
  0.5 s per 100 candidates on Apple MPS.

## Test runs (16 Nov 2026)

| Point | Radius | Result |
|---|---|---|
| Brumadinho centre (−20.148, −44.208) | 1 km | 11 pools/tanks, 10 tarps; matches the first run inside the same circle (12 pools, 10 tarps) after the colour check drops 2. No open water in the circle on the 3 Nov 2026 scene. |
| Pampulha, BH (−19.852, −43.985) | 500 m | 99 pools/tanks, 28 tarps, 1 pond. About 54 of the first 60 in the gallery are pools; the misses are blue/green sports courts and a couple of roofs. |
| Venda Nova, BH (−19.8165, −43.9555) | 500 m | 17 pools/tanks, 17 tarps. |

### Colour rule vs crop classifier (17 Nov 2026)

Same mosaic, `--no-classifier` vs default, 500 m, Esri zoom 19. Sites are inside the circle; candidates are
all detector hits in the mosaic.

| Point | Imagery | Colour rule: pool / tank / tarp | Classifier: pool / tank / tarp | Candidates kept by classifier (rule) |
|---|---|---|---|---|
| Venda Nova, BH (−19.8165, −43.9555) | 25 Dec 2025, bright | 15 / 2 / 17 (34) | 21 / 2 / 5 (28) | 52 of 112 (54) |
| Irajá, Rio (−22.8368, −43.3242) | 16 Jun 2025, low sun, long shadows | 3 / 0 / 27 (30) | 19 / 0 / 30 (49) | 96 of 223 (45) |

Read from the galleries (no labels, one look each):

- **Venda Nova: better.** The classifier drops the roofs, glass, car parks, solar panels and vehicles the rule
  called tarps, and adds pools the rule dropped or called tarps (a round garden pool among them). Left: about
  three blue tarps called pool and one rooftop "tank"; one plausible dark-blue tarp dropped. Caveat: 37 of the
  BH eval candidates the model was trained on lie inside this circle, so part of it is in-sample.
- **Irajá: worse.** Many shadowed grey roofs come back as pool or tarp (kept tarps mostly have p 0.48–0.62), a
  cluster of blue rooftop water tanks is called a pool, and at least two clear blue tarps are dropped (p 0.65
  and 0.72 not_a_target). The same neighbourhood from IPP's 2024 ortho photo was classified well in the
  leave-one-city-out test (Rio P 0.92 / R 1.00), so this is the imagery, not the place: the only Esri imagery
  in training is BH's, and this capture is darker with longer shadows (10th-percentile brightness 24 vs 31–49
  in the BH, DF, Rio and SP training windows).
- A threshold on p_target does not fix it: at 0.7 Irajá still keeps 33 sites and Venda Nova starts losing
  pools; at 0.8, 24 and 19. Five thresholds were looked at, after seeing Irajá; none was adopted.

### v2: trained detectors (17 Nov 2026)

`--no-detector` (the classifier pipeline above) vs the detectors, same mosaic, 500 m, Esri zoom 19, `--no-context`,
one run each. "v2 default" has tarps off; the tarp column there is what `--tarps` would add.

| Point | Imagery | `--no-detector`: pool / tank / tarp | Detectors: pool / water_tank (+ tarps with `--tarps`) | Strategic points (OSM / PBH / Overture) | Time, detector run | Peak memory |
|---|---|---|---|---|---|---|
| Venda Nova, BH (−19.8165, −43.9555) | 25 Dec 2025 | 21 / 2 / 5 | 26 / 39 (+1) | 41 (0 / 34 / 7) | 64–74 s | 1.5–1.7 GB |
| Irajá, Rio (−22.8368, −43.3242) | 16 Jun 2025, low sun | 19 / 0 / 30 | 16 / 23 (+26) | 22 (15 / 0 / 7) | 61 s | 2.3 GB |
| Itaquera, SP (−23.5400, −46.4560) | 4 Jun 2025 | 11 / 1 / 2 | 16 / 12 (+1) | 11 (0 / 0 / 11) | 72 s | 2.3 GB |

Time is the whole scan as of 17 Nov 2026, when the stages ran one after another, mostly Sentinel-2 and Overpass; mosaic tiles were cached for Venda Nova and Irajá and
fetched for Itaquera (272 tiles). The detectors take 9–13 s of it including the model load. Without the
detector the same scans took 49–70 s.

Read from the galleries (no labels, one look each; counts are mine and approximate):

- **Pools.** Venda Nova: almost all 26 are pools; a few are blue covers or tarps (4 of the 5 old tarps sit
  on a detector pool within 2 m). Of the 21 old classifier pools, 5 have no detector pool within 3 m; 2–3 of
  those look like real small or covered pools the detector misses. Irajá: about 8 of 16 are pools, about 7
  are bright blue rectangles (tarps, blue roofs or blue tanks). Itaquera: about 12 of 16 are pools; the rest
  are a blue tarp and blue roofs, one of them a large factory roof.
- **Water tanks, new.** The colour pipeline found almost none (2, 0, 1). The detector's are mostly small dark
  or white round objects on roofs, which is what fibre caixas d'água look like here; errors seen: a car on
  the street, a shadow, a dome, a roof edge, and a row of blue tanks missed at Irajá. Two boxes on the same
  roof are listed twice.
- **Tarps.** Venda Nova 1 (plausible), Itaquera 1, Irajá 26 of which about 4–5 are clearly blue: the rest
  are shadowed grey roofs, the transfer failure described above. Hence tarps off.
- **Strategic points.** OSM alone gave 0 at Venda Nova and Itaquera; the registers add 41 and 11. Irajá has
  15 OSM points (14 car repair, 1 cemetery) plus 7 from Overture.
- **Fallback** checked with the weights path broken: same 21 / 2 / 5 as `--no-detector`, reason in
  `meta.detector.error`.

UFMG rule (every model or metric that uses the UFMG data is also reported without it): both detectors are
trained only on UFMG, so there is no "without UFMG" detector; the `--no-detector` column is the comparison
without it.

OpenStreetMap returned 0 strategic points within 500 m at both BH points, and 3 within 1.5 km of Venda Nova
(two cemeteries, one building site). Tyre shops and scrap yards are barely mapped in BH, so this layer needs
another source: the prefeitura's own register of pontos estratégicos, or a places API for borracharias.

## Limits

- **A detection is a place to look, not a focus.** A treated pool is not a breeding site, and the imagery
  cannot tell. In the Brumadinho case it is also 3.5 years old.
- **Most household foci are invisible from above**: plant pots, bottles, rubbish (LIRAa groups B and D2), and
  anything under a roof.
- **The crop classifier is trained on silver labels** (made by a Claude model, not yet audited) from five
  cities, four of them municipal ortho photos. It transfers badly to imagery unlike its training set: dark,
  low-sun Esri captures (Irajá above) and coarse 0.5 m imagery (Recife, in `classifier/README.md`). Blue roofs
  and sports courts are still kept sometimes (45% and 31% of those held out). Training on Esri crops from more
  cities is the obvious next step. Adding UFMG's human-labelled BH pools and tanks (Google Earth imagery) cut
  Irajá's shadowed-roof hits but made the five-city held-out results worse, so it is not used
  (`classifier/README.md`).
- **The detectors cannot tell an open water tank from a closed one.** A `water_tank` is a caixa d'água to
  check for a lid, nothing more. Pools look the same treated or not.
- **The detectors were trained on one dataset** (UFMG, Google Earth over BH, human labels) and evaluated on
  silver labels (made by a Claude model, not audited) in five cities, so the eval numbers in
  `detector/README.md` are agreement, not accuracy. They fail on soft imagery: Recife's 0.5 m orthophoto
  gave 3 of 41 labelled tanks. Blue tarps, blue roofs and blue tanks are often called `pool`.
- At zoom 18 (where Esri has no zoom 19) the old colour rule still runs; sports courts are its main pool
  false positive. The detectors and the classifier only run at zoom 19.
- **Strategic points are registers, not observations.** A tyre shop in the PBH register or in Overture is a
  licensed or listed activity at that address, not tyres in the open. Coverage outside BH is thin
  (`places/README.md`).
- Esri tiles are fine for a prototype. A product needs a licensed source.
- Overpass is slow and flaky (25 s to over 4 min, occasional 502); a failure is recorded in `meta.osm.error`
  and the scan still completes.

## Area context (`context.py`)

Runs at the end of every scan unless `--no-context`; also runs alone:
`.venv/bin/python scanner/context.py LAT LON --radius 500`. Writes `context.png` and a `contexto` block in
`sites.json`, with a two-line plain-Portuguese summary in `contexto.texto`.

| Layer | Source | Reading |
|---|---|---|
| Surface heat | Landsat 8/9 thermal band, last 12 months, hot-season scenes first, cloud masked | Built pixels in the circle vs built pixels in a ~10 km box: anomaly in °C and percentile. ≥ 60th = "mais quente que o entorno". |
| Low ground | Copernicus DEM 30 m → HAND with pysheds (streams drain ≥ 0.25 km²) | Share of built pixels less than 5 m above the nearest stream, graded against BH's 152 catchments (p20/p50/p80 = 7.8% / 14.2% / 21.7%). |
| Built area | ESA WorldCover 2021, 10 m | Mask for both. |

These two are the satellite signals that held against wealth controls (`research/satellite/`). The BH reference
for low ground does not transfer automatically to other cities; heat is relative, so it does.

pysheds 0.5 calls the removed `numpy.in1d`; `context.py` shims it. Keep the accumulation output as a `Raster`
when passing it to `compute_hand`.

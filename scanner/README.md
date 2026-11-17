# Scanner: candidate breeding sites around any point

`scan.py` generalises the Brumadinho pipeline (`analyses/standing-water-brumadinho/` in the dengue-alert repo): give it a latitude and a
longitude (the location a person shares) and a radius, and it lists candidate *Aedes* breeding sites inside
that circle, ranked by priority and distance.

```bash
.venv/bin/python scanner/scan.py -19.8165 -43.9555 --radius 500
```

Default radius is **500 m** (allowed 100–1000). Two reasons: *Ae. aegypti* rarely flies more than a few hundred
metres in its life, so 500 m already covers every site that can reach the person's house; and it is about
250 tiles at zoom 19 (one minute cold, seconds when cached) against ~1,000 for 1 km.

Outputs in `out/<lat>_<lon>_<radius>m/`: `sites.json` (sites plus run metadata: imagery date, Sentinel-2 scene,
counts, what was filtered), `sites.csv`, `sites.kml`, `map.jpg` (circle and numbered markers, red = high,
orange = medium, blue = low priority), `gallery.jpg` (50 m crop per site, first 60) and, when the crop
classifier runs, `gallery_dropped.jpg` (the colour-detector hits it rejected, captioned with its label and
probability, for checking what it threw away).

## Sources

| Source | Finds | Notes |
|---|---|---|
| Esri World Imagery tiles | pools, open tanks, blue tarps | Zoom 19 (0.28 m/px) where Esri has it, else 18. Capture date read from Esri's metadata layer per point: BH centre 25 Dec 2025, Brumadinho 2 Jun 2023. |
| Sentinel-2 L2A (Planetary Computer) | ponds and reservoirs ≥ 300 m² | Latest scene in 120 days with < 5 % cloud in the circle. Rivers dropped by shape (long, thin or leaving the frame). |
| OpenStreetMap (Overpass) | tyre shops, car repair, scrap yards, recycling centres, cemeteries, building sites, landfills, brownfields | The "pontos estratégicos" the health service visits every 15 days. Falls back to a second Overpass instance. |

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

At zoom 19 the colour rules above are replaced by a classifier. The colour detector runs without its two cuts
(blue−red ≥ 80, tarp V ≥ 100), pool and tarp hits are deduplicated against each other (8 m), and each
candidate's 24 m crop is embedded with frozen RemoteCLIP ViT-B/32 and classified by a logistic regression into
pool / water_tank / tarp / not_a_target. Pool, water_tank and tarp are kept (as `pool`, `tank`, `tarp`); the
rest are dropped. The decision is the most probable class; no threshold is tuned.

- Model: `classifier/model.json` (coefficients, scaler, label map, backbone id; 41 KB, no image data), trained
  by `classifier/train.py --save` on all 649 silver-labelled candidates of the five eval cities. Inference code:
  `classifier/stage2.py`. Evaluation, leave one city out: keep/drop precision 0.87, recall 0.94 pooled vs 0.67 /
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
- At zoom 18 (where Esri has no zoom 19) the old colour rule still runs; sports courts are its main pool
  false positive.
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

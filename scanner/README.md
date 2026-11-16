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
orange = medium, blue = low priority) and `gallery.jpg` (50 m crop per site, first 60).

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

## Test runs (16 Nov 2026)

| Point | Radius | Result |
|---|---|---|
| Brumadinho centre (−20.148, −44.208) | 1 km | 11 pools/tanks, 10 tarps; matches the first run inside the same circle (12 pools, 10 tarps) after the colour check drops 2. No open water in the circle on the 3 Nov 2026 scene. |
| Pampulha, BH (−19.852, −43.985) | 500 m | 99 pools/tanks, 28 tarps, 1 pond. About 54 of the first 60 in the gallery are pools; the misses are blue/green sports courts and a couple of roofs. |
| Venda Nova, BH (−19.8165, −43.9555) | 500 m | 17 pools/tanks, 17 tarps. |

OpenStreetMap returned 0 strategic points within 500 m at both BH points, and 3 within 1.5 km of Venda Nova
(two cemeteries, one building site). Tyre shops and scrap yards are barely mapped in BH, so this layer needs
another source: the prefeitura's own register of pontos estratégicos, or a places API for borracharias.

## Limits

- **A detection is a place to look, not a focus.** A treated pool is not a breeding site, and the imagery
  cannot tell. In the Brumadinho case it is also 3.5 years old.
- **Most household foci are invisible from above**: plant pots, bottles, rubbish (LIRAa groups B and D2), and
  anything under a roof.
- Sports courts are the main remaining pool false positive; a shape/texture check or a small trained
  classifier on labelled crops would be the next step.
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

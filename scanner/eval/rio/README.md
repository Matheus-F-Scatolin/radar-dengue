# Rio de Janeiro: detector eval slice

Built by `build.py` (imagery, candidates, crops, contact sheets). Labels were made by looking at the
contact sheets (`claude-opus-5-5`, silver labels) and live only in `candidates.csv` and `tiles.csv`.
A human should audit a sample before any number here is quoted.

## Source

- **Imagery**: Instituto Pereira Passos (IPP), Prefeitura da Cidade do Rio de Janeiro, *Mosaico 2024*:
  "Mosaico de trueortofotos da cidade do Rio de Janeiro, composição RGB, aquisição 1º semestre de 2024,
  resolução espacial 15 cm" (flown with LiDAR).
- **Service**: `https://pgeo3.rio.rj.gov.br/arcgis/rest/services/Imagens/Mosaico_2024/ImageServer`
  (native CRS EPSG:31983). Copyright text on the service: "Instituto Pereira Passos, PCRJ".
- **Licence**: Creative Commons Attribution 4.0 International (CC BY 4.0),
  https://creativecommons.org/licenses/by/4.0/. Stated on the city's ArcGIS Online item for this layer
  (PCRJ organisation, `pcrj.maps.arcgis.com`), https://www.arcgis.com/home/item.html?id=64ca106e893945ce9657af09cc7c34f5 ,
  licence field: "This work is licensed under a Creative Commons Attribution 4.0 International License";
  access information: "Instituto Pereira Passos, PCRJ". Attribution: *Instituto Pereira Passos, Prefeitura
  da Cidade do Rio de Janeiro, Mosaico 2024.*
- **Capture**: first half of 2024. Native resolution 0.15 m.
- **Fetch**: `exportImage` with `bboxSR=imageSR=3857`, bilinear, JPEG q92, 1024 px chunks aligned to the
  zoom-19 window grid (`common.window`), so pixels are 0.275 m (the scanner's grid at this latitude; the
  15 cm source is downsampled by the server). Cached in `images/cache/`.
- **Requests**: 20 image requests through `common.Budget` (0.6 s throttle): 4 per window, plus 4 for a first
  Irajá window that was moved off a cemetery. Outside the budget: about 10 metadata and catalogue calls
  (service JSON, ArcGIS Online search) and 1 test tile.
- The newer `Mosaico_2025` on the same server is 0.57 m, too coarse for this; `Mosaico_2023` is GeoEye-1 at
  0.30 m. 2024 was used.

## Neighbourhoods (window 250 m half-side, zoom 19)

| key | name | centre (lat, lon) | why |
|---|---|---|---|
| rocinha | Rocinha | -22.9880, -43.2480 | large hillside favela, dense self-built houses; forest edge at the top of the window |
| iraja | Irajá | -22.8368, -43.3242 | low-rise North Zone houses; moved ~200 m south of the first try to keep Cemitério de Irajá out |
| barra | Barra da Tijuca (Jardim Oceânico) | -23.0095, -43.3115 | high-income, 3 to 5 storey houses and small blocks, many rooftop pools |
| copacabana | Copacabana | -22.9690, -43.1860 | vertical, dense apartment blocks |

Each window was checked on a downscaled overview (`images/<key>_overview.jpg`).

## Counts

Candidates: 146 (all detector hits; Barra had 65, a seeded random 60 kept). Tiles: 120 (30 per neighbourhood,
30 m, seed 0). All tiles `image_ok = yes`.

Candidate labels:

| | pool | water_tank | tarp | roof | sports_court | vehicle | other | unsure | total |
|---|---|---|---|---|---|---|---|---|---|
| rocinha | 5 | 4 | 13 | 1 | 0 | 0 | 0 | 7 | 30 |
| iraja | 7 | 0 | 7 | 0 | 0 | 1 | 0 | 1 | 16 |
| barra | 56 | 1 | 0 | 0 | 1 | 0 | 2 | 0 | 60 |
| copacabana | 14 | 4 | 1 | 15 | 2 | 2 | 1 | 1 | 40 |
| **all** | 82 | 9 | 21 | 16 | 3 | 3 | 3 | 9 | 146 |

No candidate was labelled `solar_panel`, `other_water` or `shadow`. All 9 water tanks are lidded
(`tank_open = no`). Confidence: 80 high, 38 medium, 28 low.

Scanner filter (`passes_filter`):

- 78 of 146 pass. Of those, 53 are pools and 1 a water tank (54, 69 %); the rest are 13 tarps, 4 unsure,
  3 roofs, 3 other (striped awning twice, a blue stall), 1 vehicle.
- Pool/tank detections (129): 61 pass (49 pools); 68 dropped, of which **29 are real pools** (21 in Barra,
  7 Copacabana, 1 Rocinha) and 8 lidded tanks. The dropped pools have `b_r` 54 to 78; the 13 blue metal roofs
  have `b_r` 39 to 61. The `POOL_B_R = 80` threshold, set on Esri imagery, is too strict for this source.
- Tarp detections (17): all pass `v_mean >= 100`; 7 tarps, 4 pools, 3 roofs, 2 other, 1 tank.

Random tiles (sum of counts; tiles with at least one in brackets):

| | pools | water tanks | open tanks | tarps | other_water |
|---|---|---|---|---|---|
| rocinha | 0 (0) | ~259 (25) | 0 | 4 | 0 |
| iraja | 1 (1) | 20 (9) | 0 | 2 | 0 |
| barra | 17 (14) | 11 (5) | 0 | 2 | 0 |
| copacabana | 5 (4) | 16 (8) | 0 | 0 | 0 |

Tile confidence: rocinha 23 of 30 low (tank counts), the others mostly medium.

## What was hard

- **Tank counts in Rocinha** are estimates (often 10 to 30 per 30 m tile): lids touch, many sit in shadow, and
  grey-blue lids look like each other. Treat them as order of magnitude. No open tank was seen anywhere; at
  0.275 m an open tank would show as a small dark or green disc, and none could be told apart.
- **Blue things on favela roofs**: small blue rectangles could be tarps, small above-ground pools or box
  tanks. Many are `tarp` low or `unsure`.
- **Shadow**: the 2024 flight has long shadows between tall blocks (Copacabana, Barra); some pools in shade
  are dark and some tiles are half black.
- **Black rectangles with rims** on Barra roofs look like pools with dark water but are probably light
  wells; not counted as pools.
- **Duplicates**: the pool/tank and tarp detections are deduped separately, so a few objects appear twice
  (noted: rocinha c001/c029, iraja c001/c015 and c002/c016, barra c046/c058).
- Detector misses seen in tiles: a green-water pool (copacabana-t023) and small or shaded pools.
- Copacabana's blue metal roofs (15 hits) are all dropped by the filter, as intended.

# Belo Horizonte: detector eval slice

Silver labels by `claude-opus-5-5` from contact sheets, following `../SPEC.md`. Not audited by a human yet: do
not quote a number from here until a sample has been checked.

## Source

- **Imagery**: Esri World Imagery, only tiles already in `scanner/cache/esri19` from earlier prototype scans,
  read with `common.esri_cached_mosaic`. **0 new requests** (no network call of any kind in `build.py`).
- **Licence**: not open. Esri World Imagery is licensed under Esri's terms of use (item page and terms:
  https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9). Attribution: "Esri, Vantor (Maxar),
  Earthstar Geographics, and the GIS User Community". Bulk download and redistribution are not allowed, so tiles,
  mosaics and crops stay in `images/` (gitignored) and `scanner/cache/` (gitignored). Prototype use only.
- **Capture**: Venda Nova: 25 Dec 2025, provider Vantor, source resolution 0.31 m (Esri metadata recorded by
  the scanner run of 16 Nov 2026 at -19.8165, -43.9555). Pampulha: not queried (no network calls allowed here);
  the scanner README gives 25 Dec 2025 for the BH centre too, so probably the same capture, not verified.
- **Grid**: Web Mercator zoom 19, 0.281 m/px at this latitude. Every row has `z` = 19.

## Neighbourhoods

The zoom-18 cache is not "most of BH": it is a checkerboard (every other tile), so any 500 m window outside two
solid blocks has coverage about 0.5 and the 0.95 rule rejects it. The only fully cached areas are two blocks of
16 x 16 zoom-19 tiles (about 1.15 km square each): Venda Nova around Av. Vilarinho and the south shore of Lagoa
da Pampulha. All four windows sit inside them, all at zoom 19, coverage 1.000. An aglomerado (Serra, Morro do
Papagaio) and a central vertical area (Savassi, Centro) could not be sampled without fetching tiles.

| slug | centre (lat, lon) | form | why chosen |
|---|---|---|---|
| `vnw` | -19.81353, -43.95872 | Av. Vilarinho corridor: warehouses, commerce, dense low-rise houses | mixed commercial and residential periphery |
| `vnsw` | -19.81928, -43.95869 | dense self-built houses, a low-rise housing estate, a wooded lot | closest to "dense periphery" in the cache |
| `vne` | -19.81353, -43.95251 | houses, gated apartment blocks, a mall with solar carports | mixed and partly vertical |
| `pamp` | -19.85488, -43.98514 | high-income houses with pools, clubs, lagoon edge | the pool-rich case |

The three Venda Nova windows are adjacent quadrants of one block, so they share the regional character
(lower-middle income, low-rise); they differ in land use more than in income. Window half-side 250 m.

## Counts

**Candidates**: 137 crops (24 m, ring at centre). `vnw` 27, `vnsw` 21, `vne` 29 (all hits); `pamp` 60, a seeded
random sample of 79 hits. 98 pass the scanner's filter (`passes_filter`), 39 do not.

| label | vnw | vnsw | vne | pamp | all | of which pass filter |
|---|---|---|---|---|---|---|
| pool | 8 | 5 | 9 | 56 | 78 | 73 |
| roof | 6 | 8 | 7 | 0 | 21 | 3 |
| solar_panel | 2 | 0 | 7 | 0 | 9 | 4 |
| tarp | 2 | 2 | 4 | 0 | 8 | 7 |
| sports_court | 0 | 3 | 0 | 3 | 6 | 5 |
| other (kerbs, gutter) | 3 | 0 | 0 | 0 | 3 | 0 |
| vehicle | 1 | 0 | 0 | 0 | 1 | 1 |
| water_tank | 1 | 0 | 0 | 0 | 1 | 0 |
| shadow | 0 | 0 | 1 | 0 | 1 | 1 |
| unsure | 4 | 3 | 1 | 1 | 9 | 4 |
| **total** | 27 | 21 | 29 | 60 | 137 | 98 |

Confidence: 67 high, 48 medium, 22 low. The one water tank is low confidence with `tank_open` unsure.

Of the 98 that pass the filter, 73 are pools and none is a water tank (74%). Without Pampulha: 21 of 42 (50%).
By detector kind, passing only: `pool`/`tank` 61 of 69 are pools; `tarp` 6 of 29 are tarps and 12 are deep-blue
pools. Of the 39 dropped, 5 are pools (4 dark-blue pools in the `tarp` band dropped as too dark, 1 small pool).
The `tank` kind (blobs under 6 m²) had 20 hits: 6 small pools, 1 court, 9 roofs, the rest kerbs or unsure, and
no water tanks.

Two Pampulha pools were hit twice (c015/c016, c058/c059): the 8 m dedupe distance is shorter than a large pool.

**Tiles**: 120 random 30 m tiles, 30 per window, no ring. All `image_ok` = yes.

| | vnw | vnsw | vne | pamp | all |
|---|---|---|---|---|---|
| pools | 0 | 0 | 1 | 10 | 11 |
| water tanks (any) | 7 | 2 | 1 | 0 | 10 |
| open tanks | 0 | 0 | 0 | 0 | 0 |
| tarps | 0 | 0 | 1 | 0 | 1 |
| tiles with other water | 0 | 0 | 0 | 4 | 4 |

The 4 water tiles are Lagoa da Pampulha. Every tank count is low confidence (see below). Several tile pools are
cut by the tile edge and were counted.

## What was hard to label

- **Water tanks.** A 1,000 L tank is about 1.5 m across, 5 px at this zoom. On slab roofs, white or grey round
  objects can be tank lids, AC units, vents or buckets; I counted them as tanks only at low confidence and never
  called one open. Treat the tile tank counts as an upper guess, not a measurement; the open-tank count of 0 means
  "not visible", not "none there".
- **Dark blue rectangles.** Deep-blue pools, solar panel arrays, blue tarps and painted roofs look alike when
  small or seen on a roof. Pools were called from context (a deck, a garden); on roofs without context these are
  `unsure` or low.
- **Grey-blue roofs and courts.** Metal and fibre-cement roofs pass the hue test; courts were called only when
  lines were visible.
- **Edges.** A few crops at the window edge are padded black (e.g. `pamp-c042`, `pamp-c060`).

## Files

- `build.py`: rebuilds windows, candidates, crops, tiles and sheets into `images/` from the cache
  (`.venv/bin/python -I scanner/eval/bh/build.py`). Seeded; reruns give the same IDs and coordinates.
- `candidates.csv`, `tiles.csv`: columns as in `common.py`, labels added by hand from the sheets.
- `images/` (gitignored): overviews, crops, contact sheets, unlabelled tables, and the raw label files
  `labels_candidates.txt`, `labels_tiles.txt`.

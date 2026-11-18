# Low ground on a surface model: artefact or floodplain?

**Question.** The "Homes on low ground" card showed 62–64% for a high-rise São Paulo area near the Pinheiros river,
while 80% of Belo Horizonte catchments are below 22% (`BH_REF` in `scanner/context.py`). The scanner takes streams
and HAND from Copernicus GLO-30. GLO-30 is a surface model: it includes buildings and trees. Is the high value
real, or is it a DSM artefact?

**Answer.** It is real terrain, not a DSM artefact. On FABDEM, a bare-earth version of GLO-30 with buildings and
trees removed, the Vila Olímpia share goes **up** from 72% to 84%. The surface model moves the share by 5 to 17
points, sometimes up and sometimes down, and it never turns a ridge into a floodplain or the reverse. What makes
the card look alarming is the yardstick. BH is hilly, so its 80th percentile (21.7%) sits below the *median*
district of São Paulo (34%) and Rio (51%). In SP, low ground also showed no link with dengue (partial ρ 0.00,
`../05-other-cities.md`).

## Results

Six public points, chosen by hand. None are user locations. The scanner's grid, pysheds steps and stream threshold
are reused unchanged: 10 km box, 30 m cells, streams drain ≥ 0.25 km², low = HAND < 5 m, built = ESA WorldCover
2021. Values are the share of built cells in the 500 m circle.

| Point | GLO-30 (scanner) | FABDEM | ANADEM | GLO-30, 20 km box | Median HAND, GLO-30 → FABDEM |
|---|---|---|---|---|---|
| SP Vila Olímpia (high-rise, Pinheiros floodplain) | **72%** | **84%** | 77% | 72% | 2.3 → 0.5 m |
| SP Paulista Av. at MASP (high-rise, ridge) | 6% | 0% | 4% | 5% | 38 → 48 m |
| SP Jardim Helena (low-rise, Tietê floodplain) | 71% | 54% | 83% | 81% | 3.8 → 4.8 m |
| SP Cidade Ademar (low-rise, hilly) | 20% | 25% | 18% | 20% | 20 → 16 m |
| BH example (scanner README) | 27% | 33% | 29% | 27% | 14 → 11 m |
| Rio Tijuca, Praça Saens Peña (valley) | 57% | 74% | 65% | 57% | 4.1 → 2.5 m |

![Low-ground share by elevation model](low-ground-by-dem.png)

**Checks against mapped ground truth** (full columns in `results.csv`):

- **Bare-earth heights (SP, GeoSampa `ponto_cotado` spot heights, 1:5,000, 1.5 km around each point, 1,860–4,641
  points per point).** Median DEM minus spot height:
  - GLO-30: +1.8 to +5.8 m. Largest on the Paulista ridge (+5.8 m) and in Vila Olímpia (+3.7 m).
  - FABDEM: −0.9 to +2.2 m. It is the closest to the ground at all four SP points.
  - ANADEM: within 0.2 m of GLO-30 at every point. It corrects vegetation only, not buildings.
  - The vertical datums differ (EGM2008 vs the municipal datum), so compare the DEMs with each other rather than
    reading the offsets as absolute.
- **Streams.** Share of derived stream cells within 90 m of a mapped stream, within 2 km of the point:
  - Against GeoSampa `drenagem`, which includes buried and canalised streams: 0.64 to 1.00 on GLO-30, and 0.65 to
    1.00 on FABDEM. In Vila Olímpia, 0.64 on GLO-30 and 0.65 on FABDEM.
  - Against OSM waterways: 0.46 to 0.91 on GLO-30, and 0.49 to 0.93 on FABDEM.
  - Removing buildings does not move the derived streams closer to the mapped ones.
  - The unmatched derived streams look alike on all three DEMs, so they are not a building effect.
  - Map: `streams-vila-olimpia.png`.
- **Rank order.** Across the six points, GLO-30 and FABDEM agree on the order except Jardim Helena and Tijuca, which
  swap places (Spearman 0.94).
- **Domain size.** Doubling the box to 20 km changes nothing except in the flat Tietê floodplain (Jardim Helena:
  71% to 81%). There, streams leave a 10 km box before the network connects.

![Vila Olímpia: derived streams and low built cells on each DEM](streams-vila-olimpia.png)

**What was run.** 6 points × 4 DEM variants = 24 low-ground values, plus 24 stream comparisons against OSM, 16
against GeoSampa and 16 spot-height comparisons (SP only). All of this is descriptive; no significance test was run.
A sanity check reproduces the scanner's own `low_ground()` value for Vila Olímpia exactly (0.716).

## Why the card reads "high" in São Paulo

`BH_REF` comes from BH's 152 health-centre catchments. The same pipeline, run city-wide on GLO-30 in the dengue-alert
repo (`analyses/other-cities/*/context.csv`, `features_context.csv`), gives very different distributions. All
values are built cells with HAND < 5 m, per area unit:

| City (units) | p20 | p50 | p80 |
|---|---|---|---|
| BH (152 catchments), `BH_REF` | 7.8% | 14.2% | 21.7% |
| São Paulo (96 distritos) | 23.5% | 33.6% | 45.0% |
| Rio (157 units) | 38.1% | 51.4% | 67.5% |

Measured against BH, nearly every SP and Rio location reads "high". Itaim Bibi, the distrito that contains Vila
Olímpia, scores 42.9% (78th percentile of SP). Bela Vista, on the Paulista ridge, scores 18.8% (6th percentile).

## Proposed fix (not applied; `scanner/context.py` unchanged)

1. **Change the yardstick, not the DEM.** Use a per-city reference where one exists: BH, SP and Rio above, plus
   Recife and Campinas, which are in the same dengue-alert outputs. Elsewhere, show the share without a
   "high/low" level.
   - Another option is a level relative to the surroundings, as heat already does: the circle's percentile among
     all 500 m circles of built ground in the same 10 km box.
   - Cost: nothing. The percentiles exist already, and the relative version needs no extra downloads.
   - Separately, the card's dengue sentence rests on BH, Rio and Recife. In SP, low ground showed no link with
     dengue at district level.
2. **Keep Copernicus GLO-30.** Its licence allows commercial use free of charge, and here the surface-model effect
   is smaller than the difference between cities.
   - FABDEM is the most accurate on bare ground, but CC BY-NC-SA 4.0 rules out a product. A commercial licence
     comes from Fathom, price on request.
   - ANADEM fixes vegetation only (no change in built areas), and its data licence is not stated.
   - No building mask or height correction is needed for this measure.
3. **Optional, low priority.** Use a 20 km box only when the 10 km box is very flat, which roughly quadruples DEM
   pixels but downloads in seconds. HAND cells with no stream downhill (NaN) are counted as "not low"; they were
   at most 0.7% of cells.

## Data and licences

| Source | Used for | Licence / access |
|---|---|---|
| Copernicus DEM GLO-30 (Planetary Computer, anonymous SAS) | scanner DEM | Copernicus DEM licence: free, commercial use allowed, attribution |
| FABDEM v1-2 (Univ. Bristol; 1° tiles via the Hugging Face mirror `pavelzaitsau/fabdem-v12`) | bare-earth DEM | CC BY-NC-SA 4.0 (non-commercial); commercial licence from Fathom |
| ANADEM v1 (ANA / IPH-UFRGS; `metadados.snirh.gov.br/files/anadem_v1_tiles/`, read by HTTP range) | vegetation-corrected DEM | data licence not stated; paper (Laipelt et al. 2024, *Remote Sensing* 16:2321) CC BY 4.0; code MIT |
| GeoSampa WFS `ponto_cotado`, `drenagem` | SP spot heights, mapped streams | GeoSampa portal licence CC BY-SA 4.0 (per-layer licence not stated); 2 small bbox requests per SP point |
| OpenStreetMap waterways (Overpass) | mapped streams | ODbL |
| ESA WorldCover 2021 | built cells | CC BY 4.0 |
| SP LiDAR MDT 2017/2020 (GeoSampa) | not used | LAZ point clouds, downloaded one tile at a time in the portal; a 10 km HAND box would need many tiles |

## Files

- `compare.py`: everything. Run `.venv/bin/python -I research/satellite/low-ground-dsm/compare.py`, which takes about
  12 minutes. Use `--chart-only` to redraw the bar chart and `--maps-only` to redraw the maps.
- `results.csv`, `results.json`: one row per point and DEM.
- `low-ground-by-dem.png`, `streams-vila-olimpia.png`: figures.
- `raw/` (gitignored): FABDEM tiles, and WFS and Overpass responses.

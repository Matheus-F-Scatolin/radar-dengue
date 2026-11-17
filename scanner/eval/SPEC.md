# Detector eval set: spec

Goal: measure the scanner's colour detector (`scan.detect`) on imagery from several Brazilian cities, and get
labelled crops for the next step (a crop classifier, then a trained detector with a water-tank class).

Labels are made by a Claude model looking at crops (silver labels). A human audits a sample before any number
from this set is quoted.

## Layout

```
scanner/eval/
  SPEC.md, common.py          shared; do not edit from a city folder
  <city>/                     one folder per city, written only by that city's agent
    README.md                 source, licence (URL + text), capture year, native resolution, requests used,
                              neighbourhoods (name, centre, why chosen), counts, caveats
    build.py                  reproduces imagery, candidates, crops and sheets (not the labels)
    candidates.csv            columns: common.CANDIDATE_COLS
    tiles.csv                 columns: common.TILE_COLS
    images/                   gitignored: mosaics, crops, contact sheets, tile cache
```

## Imagery

- Everything on the Web Mercator grid at zoom 19 (`common.window(lat, lon, 250, 19)`), the scanner's grid.
  Municipal orthophotos are requested in EPSG:3857 at that pixel size (`common.wms_mosaic`), or reprojected
  to it with rasterio if the server has no 3857.
- Openly licensed municipal orthophotos only. Record the licence. Throttle (≥ 0.5 s between requests), at most
  3,000 requests per city (`common.Budget`). Never Google tiles. No Esri downloads.
- BH only: Esri tiles already in `scanner/cache/` (`common.esri_cached_mosaic`), no new requests. Zoom 19 where
  cached, else zoom 18 (what the scanner does where 19 is missing). Record z per row.

## Sampling, per city

- 3 or 4 neighbourhoods of different form: informal settlement / dense periphery, low-rise middle-income
  houses, high-income houses with pools, and a mixed or vertical area. Window: 250 m half-side.
- **Candidates**: every detector hit in the window (`common.candidates`), all of them, also those the
  scanner's filters drop (`passes_filter` = False). If more than 60 in a neighbourhood, a seeded random 60.
  Crop 24 m, ring at centre.
- **Tiles**: 30 random 30 m tiles per neighbourhood (`common.random_tiles`, seed fixed), no ring. These
  measure what the detector misses.
- IDs: `<city>-<nbhd>-c<NNN>` for candidates, `<city>-<nbhd>-t<NNN>` for tiles.

## Labelling

Contact sheets (`common.sheet`), at most 3×3 candidate crops or 2×2 tiles per sheet, opened with the Read
tool. The sheet shows only the ID: do not show `det_kind` or filter results to the labeller.

Candidates, `label` (the object under the ring):
`pool` · `water_tank` (caixa d'água, any) · `tarp` (loose plastic sheet or cover) · `sports_court` · `roof`
(painted or metal roof, skylight) · `solar_panel` · `vehicle` · `other_water` (pond, flooded ground, puddle) ·
`shadow` · `other` · `unsure`.
`tank_open`: `yes` / `no` / `unsure` for water tanks, `na` otherwise.

Tiles: counts `n_pools`, `n_water_tanks`, `n_open_tanks`, `n_tarps`; `other_water` yes/no; `image_ok` no if
cloud, blur, missing data or too coarse to judge.

`confidence`: high / medium / low. Use `unsure` and low freely; a confident wrong label is worse than an
honest unsure. `note`: a few words when it helps (e.g. "blue roof", "pool, green water"). `labeler`: model id.

## UFMG BH-Pools / BH-WaterTanks (`bh_ufmg/`)

Human-annotated tanks and pools from Belo Horizonte, resampled to the scanner's resolution. Same CSV columns,
plus `split` (UFMG's own train/test) and `objects.csv` (one box per annotated object). `source` is
`ufmg-google-earth` on every row and `labeler` is `ufmg-human`.

- The images are Google Earth exports and the dataset has no licence. Integrated into training, eval and the
  demo by the owner's decision (17 Nov 2026, non-profit hackathon). Images and crops stay out of git; credit
  Google Earth and UFMG where its pixels or models trained on it are shown.
- Tank images annotate only tanks, pool images only pools: the other class's count is empty, not 0.
- Reported apart from the cities (`summarize.py`), never pooled with them: different imagery and labels.
- Every model or metric that uses it must also be reported without it.

## Privacy

Crops show private homes. Images stay in `images/` (gitignored). The CSVs hold coordinates of objects seen in
public imagery, like the scanner output; no names, no addresses.

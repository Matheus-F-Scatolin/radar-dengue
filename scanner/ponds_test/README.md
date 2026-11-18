# Ponds test: building shadows vs water (18 Nov 2026)

In dense high-rise areas `scan.py` listed building shadows as "Pond". Ponds come from `sentinel_water()`: the
latest clear Sentinel-2 L2A scene, water = `(NDWI > 0.05 and MNDWI > 0.1) or SCL == 6`, components of 3 px or
more, rivers dropped by shape. This folder labels pond candidates on aerial imagery, tests filters against the
labels, and checks the filter that went into `scan.py`.

```bash
.venv/bin/python -I scanner/ponds_test/test_ponds.py collect  [--rule reflectance|dn]  # features, crops, sheets
.venv/bin/python -I scanner/ponds_test/test_ponds.py evaluate [--rule reflectance|dn]  # filter table
.venv/bin/python -I scanner/ponds_test/test_ponds.py validate                          # scan.py as shipped
```

Files: `test_ponds.py`; `features_reflectance.csv` + `labels_reflectance.csv` (the rule now in `scan.py`),
`features_dn.csv` + `labels_dn.csv` (the old rule); `validate.csv` (end-to-end check); `out/` (crops and
contact sheets, gitignored).

## Method

- **Points.** The 19 public points in `test_ponds.py` (the test points of `scanner/README.md`, then high-rise
  blocks and urban lakes in SP, Rio, BH, Curitiba, Brasília, Balneário Camboriú and Recife) and the finished
  scans in `api/cache`, called "cache scan 1..n". For cache scans no coordinates, keys or Sentinel-2 tile ids
  are written; rows carry only offsets from the scan centre. The numbering follows the cache contents on 18 Nov
  2026 and changes when scans are added.
- **Candidates.** Every clear scene of 15 Nov 2025 to 18 Nov 2026 (cloud and nodata at most 5 % in the box, the
  production rule) on one 10 m UTM grid. Candidates are the production pond rule inside the circle on two scenes
  per point: the latest clear one and the latest clear one of the southern winter (15 Jun to 31 Aug, low sun,
  long shadows).
- **Labels.** Each candidate's footprint was drawn on an aerial crop (the cached `aerial.jpg` for cache scans,
  a few Esri z18 tiles around the candidate for public points, about 170 tiles in all, cached in
  `scanner/cache/`) and labelled by eye: `water` (split into pond and pool by the note), `shadow`, `other`
  (roofs, sand, trees) or `unsure`. One person labelled; no second rater.
- **Features per candidate** (`features_*.csv`): band means, pixels that only SCL 6 calls water, how often the
  same pixels are water in the other clear scenes, ESA WorldCover 2021 shares, colour of the aerial footprint.

### The index rule had a units bug

`scan.py` took NDWI and MNDWI on the raw L2A digital numbers. Since processing baseline 04.00 (Jan 2022) those
carry a +1000 offset, so the indices were computed on reflectance + 0.1, which makes both thresholds much
stricter. Dark lakes then failed the index rule and were found only through SCL 6, the same class that takes in
building shadows. Both rules were collected:

| Rule | File | Candidates | pond | pool | shadow | other | unsure | pond bodies |
|---|---|---|---|---|---|---|---|---|
| reflectance (offset removed; now in `scan.py`) | `features_reflectance.csv` | 123 | 16 | 9 | 63 | 30 | 5 | 7 |
| dn (as `scan.py` had it) | `features_dn.csv` | 102 | 12 | 8 | 51 | 28 | 3 | 6 |

Labels of the dn run were carried over from the reflectance labels by point, scene and position (within
25 m); the 8 new footprints were labelled on their crops.

## Results

21 filters and thresholds were tried on each rule (including 4 combinations built after seeing the single
filters). Cells are rows kept out of the labelled total; "pond bodies" counts distinct lakes kept by at least
one row. Thresholds were picked post hoc on few lakes (7 bodies, 16 rows); treat them as a first setting, not a
validated one.

**Reflectance rule** (what `scan.py` now uses):

| Filter | pond /16 | pool /9 | shadow /63 | other /30 | unsure /5 | bodies /7 |
|---|---|---|---|---|---|---|
| A. none (old production mask) | 16 | 9 | 63 | 30 | 5 | 7 |
| B. drop SCL-6-only pixels (index rule alone gives 3 px or more) | 13 | 9 | 17 | 11 | 2 | 6 |
| C. B03 >= 0.03 | 13 | 9 | 28 | 30 | 5 | 7 |
| C. B03 >= 0.04 | 11 | 9 | 24 | 30 | 5 | 5 |
| C. B03 >= 0.05 | 11 | 9 | 24 | 30 | 3 | 5 |
| D. B02+B03+B04 >= 0.18 | 4 | 9 | 22 | 28 | 3 | 2 |
| E. index-rule water in >= 25 % of the other scenes | 14 | 9 | 1 | 7 | 0 | 5 |
| E. same, >= 50 % | 9 | 9 | 0 | 6 | 0 | 3 |
| F. index-or-SCL-6 water in >= 25 % of the other scenes | 15 | 9 | 20 | 20 | 0 | 6 |
| F. same, >= 50 % | 12 | 9 | 1 | 15 | 0 | 4 |
| G. index-rule water in >= 50 % of summer scenes (Nov-Feb) | 11 | 9 | 0 | 6 | 0 | 4 |
| H. aerial brightness V >= 40 | 8 | 9 | 37 | 30 | 5 | 5 |
| H. aerial brightness V >= 60 | 1 | 9 | 31 | 29 | 5 | 1 |
| I. aerial saturation S >= 100 | 16 | 3 | 8 | 2 | 0 | 7 |
| J. WorldCover built share within 50 m < 0.5 | 16 | 0 | 0 | 8 | 0 | 7 |
| J. same, < 0.8 | 16 | 5 | 10 | 12 | 1 | 7 |
| K. WorldCover water on the footprint > 0 | 15 | 0 | 0 | 3 | 0 | 6 |
| L. NIR ceiling B08 < 0.15 | 14 | 7 | 60 | 11 | 4 | 6 |
| M. B and F 25 % | 13 | 9 | 1 | 7 | 0 | 6 |
| **N. B and F 25 % and L (chosen)** | **12** | **7** | **1** | **0** | **0** | **6** |
| O. B and E 25 % and L | 11 | 7 | 1 | 0 | 0 | 5 |
| P. F 25 % and L and any summer water, SCL kept | 14 | 7 | 1 | 0 | 0 | 6 |

**dn rule** (the old index rule), same filters, main rows:

| Filter | pond /12 | pool /8 | shadow /51 | other /28 | unsure /3 | bodies /6 |
|---|---|---|---|---|---|---|
| A. none | 12 | 8 | 51 | 28 | 3 | 6 |
| B. drop SCL-6-only pixels | 5 | 8 | 3 | 6 | 0 | 2 |
| F. 50 % | 10 | 7 | 1 | 13 | 0 | 5 |
| N. B and F 25 % and L | 4 | 5 | 0 | 0 | 0 | 2 |
| P. F 25 % and L and summer, SCL kept | 6 | 5 | 1 | 0 | 0 | 3 |

With the dn rule no filter separates shadows from the SP lakes: Ibirapuera and Aclimação have 0 index-rule
pixels and are water only through SCL 6, like the shadows. The fix has to start with the units.

### What each filter does

- **B (drop SCL 6)** removes most shadows, but the index rule alone still passes some shadows (Copacabana in
  winter) and bright white roofs and sand (Recife, Copacabana beach).
- **E, F, G (persistence)**: shadows move with the sun and the season, water stays. Index-rule persistence alone
  (E) drops lakes that are index-rule water only part of the year; index-or-SCL-6 persistence (F) keeps them.
  F at 25 % keeps the shadows of one dense block (cache scan 4) that SCL 6 marks in many scenes; B removes those.
- **L (NIR ceiling)** removes the bright roofs and sand that pass B and F; water reflects almost no NIR.
- **H, I (aerial colour)**: confounded. The Esri image has its own shadows and dark lakes look like shadow.
- **J, K (WorldCover)**: the cleanest single split here, but untested where it matters: a flooded pit or
  pool of standing water inside a built-up block (exactly the dengue case) would be dropped. WorldCover is
  also 2021. Not used.

### Chosen: N (B and F 25 % and L)

Kept 12 of 16 pond rows (6 of 7 lakes), 7 of 9 pools, 1 of 63 shadows, 0 of 30 other, 0 of 5 unsure. Lost:
the two Aclimação winter rows (SCL-6-only; the lake is still found on the latest scene), the Aclimação inlet
half covered by plants (bright NIR, rarely water), and one Brasília lake piece under a bridge (B08 0.17). The
one shadow kept is a tower roof among taller towers in Balneário Camboriú. Pools lost to L are rooftop and club
pools; `scan.py` takes pools from the detector, so this costs little.

## What changed in `scan.py` (inside `sentinel_water` and new helpers next to it)

- `_s2_index_water`: NDWI and MNDWI on surface reflectance (the L2A offset, from `s2:processing_baseline`, is
  removed first; `_s2_offset`).
- The water mask of the scene is the index rule alone; SCL 6 is no longer in it.
- For each pond: `b08` (mean NIR reflectance) and `persist` (share of the other clear scenes of the last
  year, one per month, where at least a third of its pixels are index-or-SCL-6 water; `_s2_water_history`).
  A pond is dropped if `b08 >= 0.15` (`S2_NIR_MAX`) or `persist < 0.25` (`S2_PERSIST_MIN`). With no other
  clear scene, persistence is not checked.
- `meta`: `history_scenes` and `ponds_dropped` (`bright_nir`, `not_persistent`). Rivers are not filtered;
  more of them can appear now that the index rule is no longer too strict.
- `sentinel_water(..., end=None)`: optional end date, for tests.
- Cost: when there is a pond candidate, the history reads up to 12 scenes (SCL and 3 bands, the scan box
  only) in 6 threads.

## End-to-end check (`validate.csv`)

`validate` runs `scan.sentinel_water` as shipped on every point, once with today as the end date and once
ending on 31 Aug 2026 (winter window), and matches the ponds it keeps to the labelled candidates of the same
scene (centre within half the side of the candidate's equivalent square, 25 m at least, since without SCL 6 a
lake can come out in pieces). Run on 18 Nov 2026:

| Label | kept by `scan.py` / candidates on the scenes it picked |
|---|---|
| pond | 12 / 16 |
| pool | 6 / 9 |
| shadow | 0 / 62 |
| other | 0 / 30 |
| unsure | 0 / 5 |
| kept but not among the candidates | 5, all checked on the image: 4 pieces of the Brasília lake, 1 club pool at Pampulha |

The pond rows lost are the four the test predicted (Aclimação winter rows and inlet, the Brasília piece under
the bridge). Shadows in a high-rise cache scan and at Copacabana, Paulista, Praça da República and
Balneário Camboriú: none kept. A whole `sentinel_water` call took about 40 s with the history on two SP points;
the history part alone was not timed (Planetary Computer started answering 403 and 429 after the test runs).

## Limits

- One labeller, 123 candidates, 7 lakes, 2 high-rise cities with many rows (SP, Balneário Camboriú). The
  thresholds were set on the same rows they are scored on.
- Small ponds (3 to 10 px) are the least certain: one bad pixel moves the NIR mean and the persistence share.
- A pond that dries out for most of the year (seasonal pools, flooded pits) will fail the persistence check.
  That is a real loss for dengue; these are better found by the detector on aerial imagery.
- Most breeding sites are invisible from above; a pond list is places to check, not a risk map.

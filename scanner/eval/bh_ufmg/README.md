# bh_ufmg: UFMG BH-Pools and BH-WaterTanks, in the eval-set format

Status, 17 Nov 2026: built from the real `BH-DATASET.zip` at a measured 0.10 m/px, resampled to 0.28 m/px.
325 annotated images, 27,300 tiles, 3,381 colour-detector hits, 18,100 objects. Blind calibration of the
silver-label method on 40 tiles: see "Calibration".

## Source and licence

- Fernandes, Wildemberg, dos Santos, "Water Tanks and Swimming Pools Detection in Satellite Images: Exploiting
  Shallow and Deep-Based Strategies", WVC 2020, UFMG (DOI 10.5753/wvc.2020.13491). Dataset page
  http://www.patreo.dcc.ufmg.br/bh-pools-watertanks-datasets/ (live page broken on 17 Nov 2026; read from the
  Wayback copy of 21 Apr 2024). Download: `BH-DATASET.zip`, 1.9 GB, Google Drive. Full findings:
  `scanner/detector/README.md` section 1.
- **Imagery: Google Earth Pro exports**, 3840×2160, eye altitude 330 m, Belo Horizonte. Capture date not
  stated.
- **Licence: none stated** for the dataset (the authors' MIT licence covers their code only).
- **Use: free for this project, by the owner's decision of 17 Nov 2026** ("Não precisa se preocupar com esses
  termos. Pode baixar tudo livremente. Isso é tudo só para um hackathon e sem fins lucrativos"): training,
  eval, and models used in the demo. Images, crops and weights stay out of git (the repo will be public).
  Credit "Imagery © Google Earth" and the UFMG dataset wherever its pixels or a model trained on it are shown.
  AGENTS.md forbids Google tiles; this folder is the one recorded exception, and the scanner still never
  fetches them.

## What is in it

| | BH-Pools | BH-WaterTanks |
|---|---|---|
| Images | 200 (8 neighbourhoods × 25) | 150 (6 × 25) |
| Objects (paper) | 3,980 pools | 16,216 water tanks |
| Images with a mask (zip) | 180 (20 without a mask, skipped) | 145 (148 in the zip, 3 without a mask) |
| Objects read here | 3,984 pools | 14,116 tanks |
| Median box short side at 0.28 m/px | 19.6 px (0.3% under 6 px) | 7.5 px (0.5% under 6 px) |
| Labels | human polygons, as instance colour masks | same |

Each set annotates **one class only**. In tank images pools are unlabelled, and vice versa. So:
- `tiles.csv`: tank images fill `n_water_tanks` only, pool images `n_pools` only; the other count is empty
  (unknown), never 0. `n_open_tanks`, `n_tarps`, `other_water` are empty: UFMG does not tell open from closed
  tanks.
- `candidates.csv`: a colour-detector hit on (or within 2 px of) an annotated object gets that class; any other
  hit has an empty label (unknown), because it may be an object of the class the image does not annotate.

## Files

`build.py` writes these next to itself; they are not committed (the last committed copies are in git history at
commit `ab09525`). `scanner/detector/train.py prepare --bh-ufmg` reads `build_meta.json`, `objects.csv`,
`tiles.csv` and `images/resampled/`.

| File | Rows | Columns |
|---|---|---|
| `tiles.csv` | 30 m tiles on a grid centred in each resampled image | `common.TILE_COLS` + `split`, `image`, `px`, `py` |
| `candidates.csv` | every `common.candidates()` hit | `common.CANDIDATE_COLS` + `split`, `image`, `px`, `py` |
| `objects.csv` | one annotated object | `id, image, neighbourhood, split, class, x0, y0, x1, y1, w_px, h_px, side_px, cx, cy` |
| `build_meta.json` | measured and target m/px, sets read, counts, object sizes | |
| `images/` (gitignored) | `resampled/<image>.jpg`, `calib/` sheets | |

- `source` = `ufmg-google-earth`, `labeler` = `ufmg-human`, `confidence` = `high`: these are **gold labels**.
- **Not georeferenced**: `lat`, `lon` and `z` are empty. `image` + `px`, `py` (pixels of the resampled image)
  locate each tile and hit; boxes in `objects.csv` are in the same pixels.
- `split`: **ours, not UFMG's.** The zip has no train/test folders (the authors' split was 80/20 of
  1280×1080 crops per neighbourhood, paper §III-A, never published). build.py draws a seeded 20% of each
  region's images as `test` (seed 2026 + set index), by whole image, so no test pixel is in train.
  `scanner/detector/train.py prepare --bh-ufmg` keeps this split (valid comes out of train).
- `image` = `<p|t>-<region>-<original file stem>`; tile, hit and object ids are `bh_ufmg-<image>-t/c/o<NNN>`.
- Images without a mask are listed in `build_meta.json` (`unannotated_images_skipped`).
- Tanks: 14,116 read vs 16,216 in the paper. Every mask with a file is read (connected components per
  instance value); the gap is not explained. Possibly the paper counts on the 1280×1080 crops, where an
  object cut by a crop border counts twice.

## Resolution

UFMG does not state the ground resolution. Measured **≈ 0.10 m/px (±10%)**: cars 40–47 px long (≈ 4.3 m),
a rooftop tennis court 251 × 110 px (23.77 × 10.97 m), matching the 330 m eye-altitude field of view. Passed as
`--native-mpp`; every image is resampled to 0.28 m/px (Esri zoom 19 in BH, the scanner's grid) with
`INTER_AREA`, masks with nearest neighbour. Object boxes are scaled from native resolution.

## Build

```bash
.venv/bin/python -I scanner/eval/bh_ufmg/build.py scanner/detector/data/ufmg --native-mpp 0.10 --sheets 40
```

The dataset folder is untrusted data: the script takes its path and never runs anything from inside it.
`--sheets 40` writes 2×2 sheets of 40 seeded test-split tank tiles (IDs only) to `images/calib/`, for the
blind count that calibrates the five-city eval set's silver labels.

## Calibration

The blind counts were in `calibration.csv` (git history, commit `ab09525`). The five-city eval set's tank counts
(also in git history) are silver labels: a model counted tanks on 2×2 sheets of 30 m crops. To see how
far to trust that method, the same kind of sheet was made for 40 seeded test-split tank tiles here, and the
counter (Claude, the same model and method) counted tanks blind, before reading `tiles.csv`.

| | |
|---|---|
| Tiles | 40 (24 with tanks per the human labels, 16 without) |
| Tanks, human / blind | 46 / 43 |
| Mean absolute error | 0.33 tanks per tile (mean signed error −0.07) |
| Said 0 where there were tanks | 3 of 24 (12%) |
| Said >0 where there were none | 1 of 16 |

Caveat: these crops are Google Earth at 0.10 m/px resampled to 0.28, sharper than Esri z19 in most cities,
so the city labels are likely somewhat worse than this. One test, n = 40.

## Reporting

Reported apart from the cities, never pooled with them, and every model or metric that uses this folder is
also reported without it (the owner's condition for using the UFMG data).

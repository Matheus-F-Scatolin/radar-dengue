# Trained detector (pool, water_tank)

Status, 17 Nov 2026: two single-class RF-DETR Small models trained on UFMG only (`scanner/eval/bh_ufmg/`,
Google Earth, measured 0.10 m/px, resampled to 0.28 m/px, 512 px tiles), on MPS with batch 1, accum 16,
no workers, multi-scale off. Weights in `runs/` (gitignored); `get_weights.sh` downloads the two the scanner
uses from the GitHub release `detector-weights-v1`. Credit "Imagery © Google Earth" and UFMG.

**UFMG test images** (our seeded split, not UFMG's):

| Model | Epochs | Test AP50 | AP50:95 | Precision | Recall | Train time | Peak memory |
|---|---|---|---|---|---|---|---|
| `tanks028` (median tank 7.5 px) | 30 | 0.675 | 0.286 | 0.76 | 0.66 | 98 min | 6.40 GB (5.96 GiB) |
| `pools028` (median pool 19.6 px) | 15 | 0.943 | 0.666 | 0.90 | 0.89 | 55 min | 5.68 GB |

UFMG reported AP50 ≈ 0.73 for tanks at 0.10 m/px with an unpublished split; not comparable.

**Five-city eval set** (`eval_tiles.py`, score threshold 0.4, one run, no tuning; 596 tiles of 30 m with
`image_ok`; silver labels, so this is agreement, not accuracy). Baseline = the colour detector's
candidates (`scan.detect`) counted the same way.

| Class | City | Labelled | Detected | Tile MAE | Spearman | Presence P | Presence R | Baseline R |
|---|---|---|---|---|---|---|---|---|
| water_tank | bh | 10 | 3 | 0.07 | 0.38 | 0.67 | 0.25 | 0 |
| | df | 35 | 38 | 0.23 | 0.70 | 0.70 | 0.76 | 0 |
| | recife | 41 | 3 | 0.32 | 0.24 | 1.00 | 0.07 | 0 |
| | rio | 306 | 116 | 1.97 | 0.68 | 0.75 | 0.77 | 0.04 |
| | sp | 98 | 96 | 0.47 | 0.78 | 0.80 | 0.80 | 0 |
| | **all** | 490 | 256 | 0.61 | 0.65 | 0.76 | 0.61 | 0.01 |
| pool | bh | 11 | 9 | 0.02 | 0.89 | 1.00 | 0.80 | 0.50 |
| | df | 12 | 10 | 0.02 | 0.88 | 1.00 | 0.78 | 0.44 |
| | recife | 9 | 5 | 0.05 | 0.57 | 0.80 | 0.44 | 0 |
| | rio | 23 | 22 | 0.07 | 0.79 | 0.83 | 0.79 | 0.16 |
| | sp | 9 | 7 | 0.03 | 0.74 | 0.86 | 0.67 | 0.11 |
| | **all** | 64 | 53 | 0.04 | 0.79 | 0.89 | 0.71 | 0.23 |

Colour-detector candidates with a trained-model hit within 3 m, by their silver label (703 candidates):
pool 244 of 263 confirmed as pool; water_tank 14 of 18 as tank; tarp 13 of 46 as pool and 6 as tank; roof 3 of
69; shadow 0 of 143; vehicle 0 of 21. So the pool model also works as a filter on the colour detector.

Reading: the models transfer off Google Earth to Esri z19 (BH, DF, Rio) and the municipal orthophotos
(SP GeoSampa) for pools everywhere and for tanks where tanks are visible. Recife's 2015 PE3D orthophoto is
too soft for tanks (3 of 41). Rio has many more labelled tanks per tile than detected (MAE 1.97). BH has only
10 labelled tanks. 24 agreement rows (2 classes × 6 groups × model/baseline) plus one candidate table; no
significance tests.

Multi-scale training (RF-DETR's default) with batch 4 used 12 GB and swapped on this 16 GB Mac; `fit` now
leaves it off unless `--multi-scale`.

> **UFMG data: owner's decision, 17 Nov 2026.** "Não precisa se preocupar com esses termos. Pode baixar tudo
> livremente. Isso é tudo só para um hackathon e sem fins lucrativos." The UFMG BH-Pools/BH-WaterTanks data
> (Google Earth pixels, no dataset licence) joins our training and eval data (`scanner/eval/bh_ufmg/`), and
> models trained on it may be used in the demo. Conditions: images, crops and weights stay out of git (the repo
> will be public); credit "Imagery © Google Earth" and the UFMG dataset (Fernandes, Wildemberg, dos Santos,
> WVC 2020) wherever its pixels or a model trained on it are shown; every model or metric that uses it is also
> reported without it (`scanner/eval/SPEC.md`). Earlier the same day: "Sim, só pesquisa", then "Pode usar ele
> integrado no nosso dataset de treino e eval".

Step 3 of the detector plan: (1) eval set in `scanner/eval/`, (2) crop classifier on the colour detector's
candidates, (3) a trained detector that also finds rooftop water tanks (caixas d'água), which colour rules
cannot.

## 1. UFMG BH-Pools and BH-WaterTanks

Sources read:
- Paper: Fernandes, Wildemberg, dos Santos, "Water Tanks and Swimming Pools Detection in Satellite Images:
  Exploiting Shallow and Deep-Based Strategies", WVC 2020 (Workshop de Visão Computacional), UFMG.
  https://sol.sbc.org.br/index.php/wvc/article/view/13491 (DOI 10.5753/wvc.2020.13491).
- Dataset page: https://patreo.dcc.ufmg.br/?p=2172, same as
  http://www.patreo.dcc.ufmg.br/bh-pools-watertanks-datasets/. On 17 Nov 2026 the live site returns only the
  word "ready" (also in Chrome). Read from the Wayback Machine copy of 21 Apr 2024
  (`web.archive.org/web/20240421003307/http://www.patreo.dcc.ufmg.br/bh-pools-watertanks-datasets/`).
- Code: https://github.com/EduardoFernandes1410/PATREO-Dengue (MIT licence, code only; last push Sep 2020).

| Question | Finding | Where |
|---|---|---|
| **Imagery source** | **Google Earth Pro.** "The data was acquired through the Google Earth Pro tool." Exported views, not a provider's orthophoto. | Paper §III and Table I; dataset page |
| Capture date | Not stated. | |
| Image size | 3840×2160 (4K), RGB. | Paper §III, Table I |
| Ground resolution | **Not stated.** Only "eye altitude of 330 meters". With Google Earth's default ~60° horizontal field of view, 330 m above ground gives about 2 × 330 × tan 30° ≈ 380 m across 3840 px, so **≈ 0.10 m/px**. That is my estimate: the field of view used and whether "eye altitude" was above ground or above sea level are not stated. Measure it (cars ≈ 4.5 m long) before training. | Paper; estimate |
| Contents | BH-Pools: 200 images, 8 neighbourhoods × 25, 3,980 pools. BH-WaterTanks: 150 images, 6 neighbourhoods × 25, 16,216 water tanks. All in Belo Horizonte. Each set labels **one class only**: pools are unlabelled in the tank images and vice versa. Open and closed tanks are not told apart. | Paper §III; dataset page |
| Annotation format | A polygon per object, stored as instance masks. The authors' notebook reads `images/` and `annotation_color/` (one colour per instance) and derives boxes from the masks. No COCO/VOC/YOLO file is mentioned. | Paper §III; `Deep Learning Method/trainwatertank.ipynb` |
| Paper's split | Each 4K image cut into six 1280×1080 crops, crops with no labels dropped, 80/20 per neighbourhood: pools 655 train / 160 test crops, tanks 608 / 148. | Paper §III-A |
| Paper's results | Faster R-CNN, MobileNetV2 backbone, Tesla T4: pools AP50 93.1 %, AP50:95 64.8 % (2.7 h training); tanks AP50 73.4 %, AP50:95 33.0 % (4.6 h). | Paper Table II |
| **Licence** | **None stated** on the dataset page or in the paper. The paper says the data "can be freely downloaded". The GitHub MIT licence covers the code, not the images. | |
| Download | One file, `BH-DATASET.zip`, **1.9 GB**, on Google Drive (`drive.google.com/file/d/1Ph1Ubtk2jAYHhEO6whTTvdBKRkhvH7bZ`). Size from Drive's "too large to scan" page; the file itself was not downloaded. | Dataset page (archived); Drive |

### Verdict

The pixels are Google Earth imagery, and AGENTS.md forbids Google tiles for the product; the dataset itself
has no licence. The owner decided (17 Nov 2026, quoted at the top) that for this non-profit hackathon project
the data may be used freely, for training, eval and the demo, with the credit and git conditions above. This
is the one recorded exception to the Google rule; the scanner still never fetches Google tiles.

### The resolution problem, whatever the data

A household caixa d'água is about 1.0 to 1.5 m across (a 1,000 l tank is ≈ 1.4 m). The scanner reads Esri at
zoom 19, ≈ 0.28 m/px, so a tank is **about 4 to 6 pixels wide**. UFMG reached AP50 73 % at ≈ 0.10 m/px
(tanks ≈ 10 to 15 px). Expect worse at 0.28 m/px. `train.py prepare` prints the median box side and the share
under 6 px so this is visible before any training. Two levers: train at `--target-mpp 0.14` (the scanner
mosaic is then upsampled 2× at inference, which adds pixels but not detail), and keep sources whose native
resolution is finer than zoom 19. The eval set (`scanner/eval/`) will say whether tanks are even visible at
zoom 19 in each city (`image_ok`, `n_water_tanks` per tile).

## 2. A clean data path

Openly licensed municipal orthophotos, the same sources the eval set uses (see each
`scanner/eval/<city>/README.md`):

| City | Licence | Native resolution | Note |
|---|---|---|---|
| Rio de Janeiro (IPP) | CC BY 4.0 | 15 cm | Cleanest choice. |
| São Paulo (GeoSampa) | CC BY-SA 4.0 | 10 cm | ShareAlike: trained weights may count as adapted material. Owner's call. |
| Distrito Federal | Codeplan's answer to an e-SIC request; see `scanner/eval/df/README.md` | 24 cm | Check the terms before training. |
| Recife (PE3D) | PE3D terms, free use with attribution | 50 cm | Coarser than zoom 19: little use for tanks. |

Labels: start from the eval set's silver labels (candidates labelled `pool` or `water_tank`), have a human
check them, then box tanks by hand on a few hundred tiles (CVAT or Label Studio, COCO export). Feed them with
`--coco JSON:IMGDIR:MPP`. Labelling both classes on the same tiles avoids the one-class-per-image problem.

The product still reads Esri at inference, which is a prototype-only source (AGENTS.md). Training on
Rio/SP orthophotos and running on Esri is also a domain shift to measure on the eval set.

## 3. Detector stack: RF-DETR

- **RF-DETR** (Roboflow), `rfdetr==1.12.1` (12 Nov 2026). The package and the **Nano, Small, Medium and Large**
  detection weights are **Apache 2.0**. The `rfdetr[plus]` sizes (Atto, Femto, Pico, XL, 2XL) are under the
  Roboflow Platform Model License 1.0; `requirements.txt` does not install them and `train.py` does not
  offer them.
- Rejected: Ultralytics YOLO (v8, 11, 26) is AGPL-3.0, which would force the app's source open or a paid
  licence.
- Fine-tunes from COCO weights; reads COCO or YOLO datasets (`train/ valid/ test/`); writes
  `checkpoint_best_total.pth`, which `rfdetr.from_checkpoint()` reloads with its resolution.
- **Apple Silicon.** Training runs on PyTorch Lightning, whose `accelerator="auto"` picks MPS on a Mac. On MPS
  the batch size must be an integer (`batch_size="auto"` probes CUDA only). FP8 training is CUDA-only. Sources:
  RF-DETR docs `docs/faq.md`, `docs/learn/train/training-parameters.md`. `train.py` sets
  `PYTORCH_ENABLE_MPS_FALLBACK=1` so an op MPS lacks falls back to CPU instead of failing.
- Default here: **RF-DETR Small at 512×512 tiles** (its native resolution, a multiple of 32).

### Expected training time on this Mac (Apple M5, 16 GB)

Arithmetic, not a measurement:
- 150 BH-WaterTanks images at ≈ 0.10 m/px resampled to 0.28 m/px become ≈ 1,370×770 px, i.e. 6 tiles of 512
  each: **≈ 900 tiles** (≈ 3,600 at 0.14 m/px). The 200 BH-Pools images add ≈ 1,200.
- 900 tiles × 40 epochs = 36,000 tile passes. If MPS trains Small at 512 at 2 to 5 tiles a second, that is
  **2 to 5 hours**; at 0.14 m/px, 4× that. With 16 GB, start at `--batch 4 --accum 4` and lower the batch if
  memory runs out.
- Measure first: `fit --epochs 1` and time it. A Colab T4 is the fallback (UFMG's Faster R-CNN took 4.6 h on
  one).

## 4. Scripts

Install (adds PyTorch and RF-DETR to the repo's `.venv`):

```bash
uv pip install --python .venv/bin/python -r scanner/detector/requirements.txt
```

`train.py prepare` resamples each image to `--target-mpp`, cuts 512 px tiles with 64 px overlap, keeps 20 % of
empty tiles as negatives, converts masks or COCO boxes to COCO boxes, splits by source image or by
`--group-regex` (use the neighbourhood, as UFMG did), and writes `detector_meta.json`. It refuses to mix
datasets that label different classes unless `--allow-partial` is passed.

```bash
# UFMG: build scanner/eval/bh_ufmg first (its README), then read it with its own train/test split
scanner/detector/.venv/bin/python -I scanner/detector/train.py prepare \
    --bh-ufmg scanner/eval/bh_ufmg:water_tank --out scanner/detector/data/tanks028
scanner/detector/.venv/bin/python -I scanner/detector/train.py fit --data scanner/detector/data/tanks028 \
    --model small --epochs 40 --batch 4 --accum 4 --device mps --out scanner/detector/runs/tanks028
```

The raw zip has a region layout (`BH-WATERTANKS/REGION_n/{IMAGES,ANNOTATION_COLOR}`) and no split, so UFMG
goes through `--bh-ufmg` (images already at 0.28 m/px, boxes from `objects.csv`, test images kept as test,
valid drawn from train). `--ufmg` is kept for a flat `images/` + `annotation_color/` folder. With UFMG, train
one model per class and pass both runs to `infer.py`.

`infer.py` takes the mosaic `scan.mosaic()` builds (BGR image, `ox`, `oy`, `z`) and the mosaic's m/px,
resamples to the model's pixel size, runs overlapping tiles, drops boxes cut by an inner tile edge, merges
with per-class NMS, and returns dicts like `scan.detect()`: `kind`, `lat`, `lon`, `area_m2` (box area), `px`,
`py`, plus `w_m`, `h_m`, `score`, `src`. `kind` is `pool` or `water_tank`; `scan.KINDS` has no `water_tank`
entry yet (its `tank` means "open tank or small pool"), so wiring it into `scan.py` needs one.

```bash
.venv/bin/python -I scanner/detector/infer.py LAT LON --radius 250 --weights scanner/detector/runs/tanks028
```

**Speed (26 Nov 2026, `scanner/speed/RESULTS.md`).** On MPS the models run in float16
(`model.inference(dtype=torch.float16)`, `Detector(fp16="auto")`), in batches of 8 tiles through
`predict()`. Tiles that lie wholly outside the scan circle plus 5 m are skipped, which is exact for every hit
inside the radius. `meta.detector` records `dtype` and the tile counts per model (`windows`: grid, outside
the circle, run). bfloat16 changed hits and is not used. On CPU or CUDA the models stay in float32.

`eval_tiles.py` runs the detector on the eval set's 20 neighbourhood windows (rebuilt from files already in
`scanner/eval/`, read-only, no fetching) and compares hits per 30 m tile with `n_water_tanks` and `n_pools`
on tiles with `image_ok == yes`: sums, MAE, Spearman, and presence precision/recall per city. The eval labels
are silver labels, so this is agreement, not accuracy. `--check` rebuilds the mosaics and maps the tiles
without a model (checked: tile positions match the eval set's saved crops within about 1 px).

```bash
.venv/bin/python -I scanner/detector/eval_tiles.py --weights scanner/detector/runs/tanks028 --draw
```

Labelled totals on usable tiles, for scale: water tanks BH 10, DF 35, Recife 41, Rio 306, SP 98 (490 over
596 tiles); pools 64.

`data/`, `runs/`, `out/` and weights are gitignored here. Only `checkpoint_best_total.pth` and
`detector_meta.json` of `pools028` and `tanks028` are published, as release files (`get_weights.sh`).

## 5. What the owner must decide

1. **UFMG data.** Decided 17 Nov 2026: use freely for training, eval and the demo (see the top of this file).
2. **Training data for the product.** Label our own tiles on Rio (CC BY 4.0) and/or São Paulo (CC BY-SA 4.0;
   ShareAlike may reach the weights)? How many hours of labelling?
3. **Pixel size.** Train at 0.28 m/px (matches the scanner, tanks ≈ 5 px) or 0.14 m/px (upsampled, slower)?
   Decide after the eval set shows whether tanks are visible at zoom 19.
4. **Where to train.** This Mac on MPS (hours, measure one epoch first) or a cloud GPU.
5. **Open vs closed tanks.** No dataset here separates them; the detector would say "water tank, check if it
   has a lid", not "open tank".

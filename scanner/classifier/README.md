# Crop classifier: a second stage for the colour detector

The scanner's colour detector (`scan.detect`) finds blue blobs. The current rule keeps a blob when its colour
passes a threshold (`passes_filter` in `scanner/eval/common.py`: blue minus red ≥ 80 for pools and tanks,
brightness ≥ 100 for tarps). This folder tests a cheap replacement for that rule: embed a 24 m crop around each
candidate with a frozen pretrained image model, then classify it with logistic regression into
**pool / water_tank / tarp / not_a_target**.

**Labels are silver.** Every label in `scanner/eval/` was made by a Claude model looking at crops. No human has
audited them yet (an audit page exists in `scanner/eval_review/`). Treat every number below as provisional.

## Run

```bash
uv pip install --python .venv/bin/python -r scanner/classifier/requirements.txt
.venv/bin/python scanner/classifier/embed.py     # crops + embeddings -> cache/ (gitignored), ~3 min first run
.venv/bin/python scanner/classifier/train.py     # -> results.md, predictions.csv (~10 s)
.venv/bin/python scanner/classifier/train.py --save   # also -> model.json, used by scanner/scan.py
.venv/bin/python scanner/classifier/ufmg.py      # cities with vs without UFMG in training -> results_ufmg.md
```

- `embed.py` rebuilds each neighbourhood window from the city's own local cache (`scanner/eval/<city>/images/cache`,
  or `scanner/cache/esri19` for BH) with a zero-request budget, so it never touches the network. It crops 24 m
  around each candidate with `common.crop(mark=False)` (no ring), resizes to 224 px and embeds it. Vectors are
  cached by candidate id and position, so a rerun only embeds new or moved candidates. New cities are picked
  up automatically. For `bh_ufmg` (not georeferenced) it crops the resampled images at the hit's pixel, and
  also a seeded 300 annotated tank boxes per split.
- `train.py` reads every city's `scanner/eval/<city>/candidates.csv` (not `bh_ufmg`, see below), drops `unsure` and unlabelled rows, collapses labels
  (pool, water_tank, tarp kept; sports_court, roof, solar_panel, vehicle, other_water, shadow, other become
  not_a_target), and evaluates **leave one city out**: train on four cities, test on the fifth. The
  regularisation C is chosen inside each training fold by an inner leave-one-city-out over the training cities
  (macro F1), so the held-out city never influences it. Class weights are balanced.
- `results.md` has every table (per city, per class, confusion matrices). `predictions.csv` has the held-out
  prediction for every labelled candidate, for auditing errors.
- Crops and embeddings stay in `cache/` (gitignored): they come from Esri tiles (BH) and municipal photos of
  private homes.

## Use in the scanner

`train.py --save` also fits a final RemoteCLIP model on all labelled candidates (C chosen by leave one city out
over all five cities) and writes `model.json`: scaler, coefficients, label map, backbone id and crop spec, no
image data. `stage2.py` loads it and classifies crops from a scan mosaic; `scanner/scan.py` uses it at zoom 19
(see `scanner/README.md`, which also has the Venda Nova and Irajá comparison). Its embeddings match
`embed.py`'s exactly (max difference 0.0 on the cached crops).

Decision rule: the most probable class (argmax). A threshold on p_target = 1 − P(not_a_target) was checked
after the Irajá scan, at five values, on the held-out predictions:

| p_target ≥ | pooled P / R | mean of 5 cities P / R |
|---|---|---|
| argmax (current) | 0.87 / 0.94 | 0.89 / 0.81 |
| 0.5 | 0.86 / 0.95 | 0.81 / 0.82 |
| 0.6 | 0.88 / 0.94 | 0.89 / 0.79 |
| 0.7 | 0.89 / 0.89 | 0.70 / 0.73 (Recife keeps none) |
| 0.8 | 0.91 / 0.85 | 0.72 / 0.71 |
| 0.9 | 0.92 / 0.73 | 0.73 / 0.62 |

None was adopted: the gain is small, and on Irajá no value removes the shadowed roofs without also losing
pools.

## Adding UFMG to training (17 Nov 2026): not adopted

`scanner/eval/bh_ufmg/` holds UFMG's BH-Pools and BH-WaterTanks: human labels, Google Earth imagery of BH
resampled to 0.28 m/px, one class annotated per image, so only pool and water_tank hits have labels and there
are no labelled non-targets. `ufmg.py` (→ `results_ufmg.md`) retrains with its train split added as extra
training rows in every fold, never held out and never pooled into the city metrics (SPEC.md). Three training
sets, fixed before any result: cities only; + 919 UFMG detector hits (862 pool, 57 water_tank); + those and 300
sampled annotated tank boxes (crop centred on the box). 543 model fits.

| training set | mean of 5 cities P / R | pooled P / R | water_tank R (n 18) | Recife P / R | UFMG test: pool hits / tank hits / tank boxes kept |
|---|---|---|---|---|---|
| cities (model.json) | 0.89 / 0.81 | 0.87 / 0.94 | 10/18 | 1.00 / 0.17 | 0.87 / 0.62 / 0.48 |
| + UFMG hits | 0.74 / 0.84 | 0.85 / 0.94 | 6/18 | 0.28 / 0.42 | 1.00 / 1.00 / 0.99 |
| + UFMG hits and tank boxes | 0.78 / 0.83 | 0.86 / 0.92 | 4/18 | 0.42 / 0.42 | 1.00 / 1.00 / 1.00 |

Without UFMG metrics (the first five columns) nothing improves: pooled precision and recall move within their
intervals, water-tank recall on the cities falls, and Recife starts keeping shadows. The UFMG test gains are
in-domain (same imagery, same labelling) and measure recall only, since UFMG has no labelled non-targets. Run in
the scanner (same mosaics as `scanner/README.md`): Irajá 49 → 36 sites, Venda Nova 28 → 23. Of the 14 Irajá
sites it removes, about 11 are shadowed roofs, one is a clear blue tarp and one a cluster of rooftop tanks; the
5 Venda Nova sites it removes are 3–4 real-looking small pools and a sports court. So `scan.py` keeps the
cities-only model. `train.py --save --ufmg [--out PATH]` builds the UFMG variant; credit the UFMG dataset and
Google Earth if it is ever used.

## Backbones

| name | model | weights and licence | output |
|---|---|---|---|
| `dinov2` | DINOv2 ViT-B/14 (`timm` `vit_base_patch14_dinov2.lvd142m`) | Meta, via Hugging Face `timm/`; Apache-2.0 | 768-d CLS token |
| `remoteclip` | RemoteCLIP ViT-B/32 (`open_clip`) | Hugging Face `chendelong/RemoteCLIP`, `RemoteCLIP-ViT-B-32.pt`; Apache-2.0 (GitHub ChenDelong1999/RemoteCLIP; the HF card states none) | 512-d image embedding |

Both are frozen; nothing is fine-tuned. DINOv2 is a general self-supervised model; RemoteCLIP is CLIP
continued on remote-sensing image–text pairs. Both run on Apple MPS.

## Data (17 Nov 2026)

| city | imagery | native res. | labelled (excl. unsure) | pool | water_tank | tarp | not_a_target | unsure dropped |
|---|---|---|---:|---:|---:|---:|---:|---:|
| bh | Esri World Imagery (cache) | 0.31 m | 128 | 78 | 1 | 8 | 41 | 9 |
| df | GDF ortho 2015 | 0.24 m | 86 | 57 | 4 | 10 | 15 | 8 |
| recife | PE3D ortho 2015 | 0.5 m | 225 | 10 | 1 | 1 | 213 | 15 |
| rio | IPP Mosaico 2024 | 0.15 m | 137 | 82 | 9 | 21 | 25 | 9 |
| sp | GeoSampa ORTO 2020 | 0.10 m | 73 | 36 | 3 | 6 | 28 | 14 |
| **all** | | | **649** | **263** | **18** | **46** | **322** | **55** |

All on the zoom-19 grid (~0.27–0.30 m/px). Candidates are capped at a seeded random 60 per neighbourhood. Recife
is unlike the rest: 143 of its 213 not_a_target rows are `shadow`, many labelled with low confidence, and its
imagery is 0.5 m upsampled, visibly blurry. Water tanks (18) and tarps (46) are small classes.

## Results: keep or drop (any target vs not_a_target), leave one city out

Precision = of the candidates a method keeps, the share that are a pool, tank or tarp. Recall = of the
candidates that are a pool, tank or tarp, the share it keeps. Recall here is **among detector candidates
only**; objects the detector never found are measured by the eval tiles, not here.

| method | bh P / R | df P / R | recife P / R | rio P / R | sp P / R | mean of 5 cities P / R | pooled P / R (n = 327 targets) |
|---|---:|---:|---:|---:|---:|---:|---:|
| rule (`passes_filter`) | 0.85 / 0.92 | 0.94 / 0.93 | 0.04 / 0.25 | 0.91 / 0.60 | 0.61 / 0.67 | 0.67 / 0.67 | 0.67 [0.62–0.72] / 0.75 [0.70–0.80] |
| DINOv2 + LR | 0.79 / 0.91 | 0.87 / 0.94 | 0.06 / 0.50 | 0.88 / 0.96 | 0.66 / 0.96 | 0.65 / 0.85 | 0.65 [0.61–0.69] / 0.93 [0.89–0.95] |
| **RemoteCLIP + LR** | 0.93 / 0.93 | 0.93 / 0.96 | 1.00 / 0.17 | 0.92 / 1.00 | 0.65 / 0.98 | **0.89 / 0.81** | **0.87 [0.83–0.90] / 0.94 [0.91–0.96]** |

n targets per held-out city: bh 87, df 71, recife 12, rio 112, sp 45. n not_a_target: bh 41, df 15, recife
213, rio 25, sp 28. Brackets: 95% Wilson intervals.

## Results: per class, all held-out cities pooled

| class | n true | rule P | rule R | DINOv2 P | DINOv2 R | RemoteCLIP P | RemoteCLIP R |
|---|---:|---:|---:|---:|---:|---:|---:|
| pool | 263 | 0.87 (144/166) | 0.55 (144/263) | 0.78 (232/296) | 0.88 (232/263) | 0.94 (225/239) | 0.86 (225/263) |
| water_tank | 18 | 0.03 (1/40) | 0.06 (1/18) | 0.14 (4/28) | 0.22 (4/18) | 0.34 (10/29) | 0.56 (10/18) |
| tarp | 46 | 0.12 (20/160) | 0.43 (20/46) | 0.16 (23/140) | 0.50 (23/46) | 0.42 (35/84) | 0.76 (35/46) |
| not_a_target | 322 | 0.71 (202/283) | 0.63 (202/322) | 0.87 (161/185) | 0.50 (161/322) | 0.93 (277/297) | 0.86 (277/322) |

Macro F1 over the four classes: rule 0.39, DINOv2 0.47, RemoteCLIP 0.69. The rule's class is its detector kind
(pool, tank → water_tank, tarp). The scanner describes `tank` as "open water tank or small pool", and 30 of the
rule's 40 water_tank calls are labelled pool, so the rule's per-class pool and water_tank rows understate it; its
keep/drop row above is unaffected. Per-city per-class cells (often n < 10) are in `results.md`.

Share of each kind of non-target that is wrongly kept (pooled, held out):

| original label | n | rule | DINOv2 | RemoteCLIP |
|---|---:|---:|---:|---:|
| shadow | 143 | 0.47 | 0.38 | 0.00 |
| roof | 69 | 0.32 | 0.68 | 0.45 |
| other | 65 | 0.15 | 0.57 | 0.05 |
| vehicle | 21 | 0.52 | 0.62 | 0.29 |
| sports_court | 13 | 0.38 | 0.31 | 0.31 |
| solar_panel | 11 | 0.45 | 0.55 | 0.09 |

## What this says

1. **RemoteCLIP + logistic regression matches or beats the colour rule on the keep/drop decision in four of five
   held-out cities** (in DF precision is 0.01 lower, recall 0.03 higher), mainly by keeping pools the rule drops. Across the four cities other than Recife, the mean is
   precision 0.86 vs 0.83 and recall 0.97 vs 0.78. The rule loses most in Rio (recall 0.60) and São Paulo
   (0.67), where pools fail the blue-minus-red threshold; that threshold was set on 94 hits in BH.
2. **DINOv2 does not help.** Its recall is high but it keeps roofs, vehicles and "other" more than the rule
   does; its precision is below the rule's in BH, DF and Rio and pooled. A remote-sensing backbone matters here.
3. **It also separates the classes the rule cannot**: tarp precision 0.42 vs 0.12, water-tank recall 10/18 vs
   1/18. Both are small (46 tarps, 18 tanks); water_tank especially is a hint, not a result.
4. **Blue roofs remain the hard case.** RemoteCLIP keeps 31 of 69 roofs (45%); São Paulo, with 23 roofs, has
   precision 0.65 for every method.
5. **Recife does not transfer.** Held out, RemoteCLIP calls almost everything not_a_target: it rejects all 143
   shadows (the rule keeps 47%) but also 10 of 12 targets, including clear pools. Recife's imagery is 0.5 m
   native and blurry, unlike the four sharper training cities. With 12 targets this is a small cell, but it is
   the warning that matters for a product: a classifier trained on sharp ortho photos can fail silently on
   coarser imagery. Training with Recife included (or with blur augmentation) is the obvious fix to test.
6. **Cost of transfer.** With cities mixed (stratified 5-fold), RemoteCLIP reaches P 0.89 / R 0.95 and macro F1
   0.70, close to its leave-one-city-out 0.87 / 0.94 / 0.69: outside Recife, transfer between cities costs
   little. DINOv2 loses more (0.83 / 0.92 mixed vs 0.65 / 0.93 held out).

## How many tests, and limits

- Three methods (rule, two backbones) on five held-out cities: 15 city × method cells, plus three mixed-city
  reference rows. No significance tests; intervals are Wilson 95% on pooled proportions. C was searched on a
  grid of seven values inside each training fold (300 model fits in total); I widened the grid once after the
  first run showed C at the grid's edge, which changes model selection inside training folds only.
- Both backbones were chosen before seeing results. No other features or classifiers were tried.
- Silver labels. If the audit finds systematic label errors (Recife's low-confidence shadows are the largest
  stratum in the audit sample), rerun `train.py`; it reads the CSVs fresh.
- Candidate-level only: this cannot raise the detector's recall, only decide what to keep among its hits.
- The 24 m crop includes context (neighbouring roofs, yards); some of the gain may come from context rather than
  the object. Not tested.

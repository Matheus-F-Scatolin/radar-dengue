# Eval label audit

The eval set in `scanner/eval/<city>/` is labelled by a Claude model (silver labels). Before any precision or
recall number from it is quoted, a human audits a sample. This folder is that audit. It only reads
`scanner/eval/`; it never writes there.

```bash
.venv/bin/python scanner/eval_review/serve.py        # open http://127.0.0.1:8765
python3 scanner/eval_review/agreement.py             # model vs human agreement, per class and city, with n
```

## The page

Keyboard first. Candidates: `Enter` agrees with the model; `1` pool, `2` water tank, `3` tarp, `4` other water,
`5` roof, `6` sports court, `7` solar panel, `8` vehicle, `9` shadow, `0` other, `U` unsure. Tiles: `Enter` agrees
with the counts; `E` opens the counts for correction (`Enter` saves, `Esc` cancels). Everywhere: `←` back,
`→` skip, `C` wider context view (60 m around a candidate, 2.5× a tile with the tile boxed), `T` switches
candidates and tiles. The city menu filters. The page opens at the first unaudited row.

The page shows the model's label, confidence and note, as the audit asks "is this right?". It hides `det_kind`
and the filter result, as the labeller never saw them either.

Crops are cut on demand from each city's imagery cache (`scanner/eval/<city>/images/cache/`, or
`scanner/cache/esri<z>/` for BH), at the row's lat/lon, so they match the labeller's crops pixel for pixel. If a
row has no cached pixels the page falls back to `images/<id>.jpg`. Images never leave the machine; the server
binds to 127.0.0.1 only.

## Sample

`sampling.py`. A row is in the sample when `hash(id) < p`: 0.20 for high confidence, 0.35 medium, 0.60 low,
1.0 when the model said `unsure` (or a tile's `image_ok` is no). Each (city, kind, label) stratum gets at least
3 rows; tiles are stratified by "something counted" vs "nothing". The sample is stable as agents add rows and
cities: rows already in it stay in it. Rows with no label yet are skipped.

## audit.csv

Append-only: `id, kind, city, model_label, model_confidence, sample_p, human_label, timestamp`. Going back and
changing a label appends a row; the latest row per id wins. For tiles, both labels are one string,
`pools=0 tanks=3 open=0 tarps=0 water=no img=yes`. No images and no personal data, only IDs and labels.

## agreement.py

- Candidates: agreement = the human picked the model's class. Per model label (silver precision), per human
  label (silver recall within the sample), per city, per model confidence, per city × label, the top
  disagreements, and what the human said where the model said `unsure`. Each rate has n and a 95% Wilson
  interval. Rows the human marked `unsure` are counted apart, not scored.
- The sample oversamples low-confidence rows, so the raw overall rate is pessimistic. The weighted line (1/p)
  estimates agreement over all labelled rows.
- Tiles: per field, exact agreement and presence agreement (both zero or both above zero), and how many
  objects the human counted above the model (what the silver tiles miss).
- If the model relabels a row after it was audited, the audit is scored against the label the human saw, and
  the report says how many such rows there are.

# Crop classifier: a second stage for the colour detector

Since v2 the trained detectors (`scanner/detector/`) find pools and water tanks. This classifier runs only
at zoom 19, and only when the detectors do not run (`--no-detector`, or their fallback) or when tarps are on
(`--tarps`). It replaces the colour detector's fixed colour rule (blue minus red ≥ 80 for pools and tanks,
brightness ≥ 100 for tarps; `scan.POOL_B_R`, recorded as `passes_filter` by `scanner/eval/common.py`).

## At scan time

`scan.py` crops 24 m around each colour-detector candidate on the zoom-19 mosaic, resizes it to 224 px, embeds
it with frozen RemoteCLIP ViT-B/32 and classifies it with the logistic regression in `model.json` into
**pool / water_tank / tarp / not_a_target**. The decision is the most probable class; no threshold is tuned.

- `stage2.py`: loading and inference (`load()`, then `classify(im_bgr, points, mpp)`, which returns
  `(label, p, p_target)` per point, where p_target = 1 − P(not_a_target)). The crop matches the training crops
  exactly (same size in metres, same zero padding at the mosaic edge, same cubic resize).
- `model.json`: scaler, coefficients, label map, backbone id and crop spec (41 KB, no image data).
- `requirements.txt`: torch and open_clip. The RemoteCLIP weights (Hugging Face `chendelong/RemoteCLIP`,
  `RemoteCLIP-ViT-B-32.pt`, Apache-2.0 per GitHub ChenDelong1999/RemoteCLIP) download on first use (~600 MB).

```bash
uv pip install --python .venv/bin/python -r scanner/classifier/requirements.txt
```

How the scanner uses it, its output fields and the Venda Nova and Irajá comparison: `scanner/README.md`.

## How it was trained (17 Nov 2026)

**Labels are silver**: made by a Claude model looking at crops, not yet audited by a human. Treat every number
here as provisional.

Training data: 649 labelled colour-detector candidates from five cities (BH on Esri, DF, Recife, Rio and São
Paulo on municipal orthophotos, all on the zoom-19 grid): 263 pools, 18 water tanks, 46 tarps and 322
not_a_target (sports courts, roofs, solar panels, vehicles, shadows and other, collapsed into one class);
`unsure` rows dropped. Evaluated leave one city out (train on four cities, test on the fifth; C chosen by an
inner leave-one-city-out on the training cities; balanced class weights). On the keep/drop decision (any target
vs not_a_target), pooled over the held-out cities, RemoteCLIP + logistic regression reached precision 0.87
[0.83–0.90] and recall 0.94 [0.91–0.96] (95% Wilson), against 0.67 / 0.75 for the colour rule; mean of the five
cities 0.89 / 0.81 against 0.67 / 0.67. DINOv2 was the other backbone tried and did worse (pooled precision
0.65). Per class, RemoteCLIP's tarp precision was 0.42 (rule 0.12) and water-tank recall 10 of 18 (rule 1 of
18); both classes are small. Blue roofs stay the hard case (31 of 69 held-out roofs kept). Recife, whose 0.5 m
imagery is blurry, did not transfer: held out, 10 of its 12 targets were dropped (P 1.00 / R 0.17). A
threshold on p_target (five values) and adding UFMG's BH-Pools/BH-WaterTanks to training were both tested
and not adopted: neither improved the five-city held-out results. The final `model.json` was fitted on all 649
candidates.

The labelled eval set, the embedding and training scripts (`embed.py`, `train.py`, `ufmg.py`) and the full
result tables are in git history at commit `ab09525`.

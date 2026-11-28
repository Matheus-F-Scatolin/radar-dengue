# Other detector architectures

The question: is there a faster model that can replace the two single-class RF-DETR Small detectors (`pools028`, `tanks028`) without losing accuracy? Numbers are in `out/altmodels.json` and `out/alt/bench_summary.json`. Scripts are in `alt/`.

## Bottom line

- **No candidate here is safe yet.** None is trained, so no agreement is measured, and every variant is marked `safe=false`.
- **The detector is a small share of a scan:** about 7 s of about 105 s. Speedups on that share:

  | Detector speedup | Time saved per scan |
  |---|---|
  | 2x (one two-class model) | about 3.5 s (3%) |
  | 15x (YOLOX two-class) | about 6.5 s (6%) |

  So an architecture change is worth doing only if its accuracy holds.
- **Ranked recommendation, what to train:**
  1. **RF-DETR Small, two-class, 512 px.**
     - Exactly 2x on detector forward time: one pass instead of two, same network.
     - Lowest accuracy risk: same backbone, stride and resolution, and `infer.py` already reads its output.
     - Train with `alt/train_rfdetr.py --model small --epochs 30`.
     - About 7 min per epoch and **about 3.5 h** on a quiet M5. The product's two models took 2.55 h together.
     - Score it with `accuracy.py --variant baseline:runs=["<run dir>"]`.
  2. **D-FINE-N, two-class** (Apache-2.0, HF transformers, COCO weights 15 MB).
     - **4.6x** forward vs the product: 2.32x per window, 3.7M params.
     - Strides 16 and 32 only, so the finest level matches RF-DETR's. Its backbone (HGNetv2-B0) is far weaker than DINOv2-S, so tanks are at risk.
     - Train with `alt/train_hf.py --model dfine_n --epochs 80`.
     - Estimate **1.6 to 3.2 h** quiet. Score it with `variants/hf2cls.py`.
  3. **YOLOX-tiny or YOLOX-nano, two-class** (Apache-2.0, Megvii).
     - **12.7x and 14.2x** vs the product, decode and NMS included.
     - Stride-8 head: the best fit for 7.5 px tanks of any Apache candidate.
     - Needs a custom loop (written: `alt/train_yolox.py`) and MPS patches (`alt/yolox_mps.py`).
     - Estimate **1.5 to 2.8 h** quiet for 150 epochs from COCO weights. Score it with `variants/yolox2cls.py`.
     - The biggest speed win and the biggest unknown.

  If time allows only one run, do 1. If the goal is real speed, do 3 next, then compare its P/R with 1 on UFMG test before using it.

## How the bench was run

Script: `alt/bench_alt.py`, with one subprocess per candidate.

- **Inputs:** 8 real 512 px crops from the `vendanova_bh` bench mosaic, ImageNet-normalised.
- **Device:** batch 8 on MPS. Each child process loads the product RF-DETR Small (`pools028`) as the reference, then the candidate.
- **Rounds:** 3 warm-up calls, then 10 rounds in alternating order. Each call is wrapped in `torch.mps.synchronize()` under `inference_mode`.
- **Speedup:** reference ms divided by candidate ms per round, then the median.
- **The GPU was not quiet.** Up to four other heavy processes from other agents ran (runtime_bench, accuracy, pipeline_concurrent, bench_detector). The reference ran at 48 to 120 ms per window, against about 30 when quiet.
  - Absolute ms are meaningless. Ratios are what the bench measures, and their spread is wide (min and max are in the JSON).
  - A re-time on a quiet machine is needed before any decision.
- **Untrained models:** candidates are random-init (HF from `config.json`, rfdetr with `pretrain_weights=None`, yolox, ultralytics yaml).
  - Forward cost does not depend on the weights.
  - The exception is post-processing that depends on the scores. For YOLOX, the `_post` rows time top-300 boxes per window plus class-wise NMS on CPU, a busy-tile stand-in.

| Candidate | Licence | Params | Speedup per window vs Small | Two-class vs product (2 models) | Notes |
|---|---|---|---|---|---|
| rfdetr_small_512 (self-check) | Apache | 31.8M | 1.01 [0.87-1.19] | **2.01** | the bench's noise floor |
| rfdetr_nano_512 | Apache | 30.3M | 1.08 | 2.17 | same encoder as Small; only 2 vs 3 decoder layers |
| rfdetr_small_384 | Apache | 31.6M | 1.56 | 3.12 if 512 windows are downscaled; 1.93 (r500) and 1.76 (r580) with native 384 windows | see below |
| rfdetr_nano_384 | Apache | 30.2M | 1.68 | 3.35 downscaled; 2.07 and 1.89 native | |
| dfine_n | Apache | 3.7M | 2.32 [1.22-2.76] | **4.64** | strides 16 and 32 |
| dfine_s | Apache | 10.2M | 1.62 | 3.25 | strides 8, 16 and 32 |
| deimv2_n | Apache (third-party HF conversion) | 3.6M | 1.90 | 3.80 | |
| deimv2_pico | Apache (third-party HF conversion) | 1.5M | 2.17 | 4.34 | stride 16 only, 200 queries |
| rtdetrv2_r18 | Apache | 20.1M | 1.06 | 2.13 | no gain over Small |
| lwdetr_tiny | Apache | 11.7M | 1.76 | 3.53 | 100 queries vs up to 95 tanks per tile |
| lwdetr_small | Apache | 14.2M | 1.26 | 2.52 | |
| yolox_nano | Apache | 0.9M | 7.90 | 15.8 | raw head output |
| yolox_nano_post | Apache | 0.9M | 7.08 | **14.2** | with decode, top-300 and CPU NMS |
| yolox_tiny | Apache | 5.0M | 7.64 (6.67 in the first run) | 15.3 | raw head output |
| yolox_tiny_post | Apache | 5.0M | 6.35 | **12.7** | with decode, top-300 and CPU NMS |
| yolox_s | Apache | 8.9M | 5.22 | 10.4 | |
| yolo11n | **AGPL-3.0, reference only** | 2.6M | 11.02 | 22.1 | head output without NMS |
| yolo11s | **AGPL-3.0, reference only** | 9.4M | 4.19 | 8.4 | |
| yolov8n | **AGPL-3.0, reference only** | 3.0M | 8.22 | 16.4 | |
| yolov8n_p2 | **AGPL-3.0, reference only** | 2.9M | 5.29 | 10.6 | stride-4 head |

Load time for every candidate is 0.14 to 1.9 s. The product checkpoint loads in 1.4 s. Per child process holding two models, peak RSS is 0.75 to 1.06 GB and the MPS driver uses 1.2 to 2.3 GB.

What the numbers say:

- **Small DETRs gain only about 2x per window, however small they are.**
  - D-FINE-N has a ninth of RF-DETR Small's parameters but is only 2.3x faster.
  - The fixed cost of 200 to 300 queries, deformable attention (grid_sample) and per-layer box refinement dominates on MPS.
  - RT-DETRv2-r18 is no faster than Small.
- **RF-DETR Nano at 512 equals Small.** Nano is Small with one fewer decoder layer and a 384 default. The encoder is the cost.
- **384 px is a trap for this data.**
  - Downscaling the 512 windows to 384 shrinks a median 7.5 px tank to about 5.6 px.
  - Keeping 0.28 m/px with 384 px windows needs 196 windows instead of 121 at r500 (256 vs 144 at r580). Most of the gain is eaten: 1.9 to 2.1x two-class, no better than Small two-class at 512.
- **CNN detectors are 5 to 11x faster per window.**
  - YOLOX keeps 6.4 to 7.1x per window after decode and NMS. The post-processing costs 10 to 17%.
  - Ultralytics models are faster still but AGPL-3.0. The repo goes public, so they appear only as a reference.
- **A hybrid** (a fast pool model next to RF-DETR tanks) is capped at 2 / (1 + 1/s). With YOLOX-tiny that is about 1.73x, less than two-class RF-DETR Small, so it is not worth it.

## Can one two-class model be trained from UFMG?

UFMG labels one class per image: tanks are unlabelled on BH-Pools tiles and pools on BH-WaterTanks tiles. On the plain union, a model learns that the other class is background. There are two fixes.

**Pseudo-labelling** (done: `alt/make_twoclass.py`, 208 s, peak RSS 0.71 GB, one model at a time):

- The product's other model labels the missing class at threshold 0.4.
- Output: `out/alt/twoclass/{train,valid,test}`. Tiles are symlinked and splits follow the source sets.
- Every annotation carries `pseudo`, and every image carries `labelled`, the class its humans labelled.

| Split | Pool tiles | Human pools | Pseudo tanks on pool tiles | Tank tiles | Human tanks | Pseudo pools on tank tiles |
|---|---|---|---|---|---|---|
| train | 628 | 3968 | 1432 | 558 | 14680 | 376 |
| valid | 116 | 708 | 255 | 92 | 2153 | 72 |
| test | 176 | 1213 | 460 | 170 | 4375 | 137 |

- **Weak point: pseudo-tanks.** At the product's UFMG tank P 0.745 and R 0.652, about a quarter of pseudo-tanks are wrong, and about a third of real tanks on pool tiles stay unlabelled (taught as background). Pseudo-pools (P 0.87, R 0.91) are much cleaner.
- **Evaluation:** `train_hf.evaluate` and `train_yolox.evaluate` score each class only on the tiles where humans labelled it. A two-class model's UFMG test P/R is therefore comparable with the baseline's per-class numbers.

**Loss masking** (not implemented; the better fix for tanks):

- Keep human labels only, and drop the classification loss for the unlabelled class on each image, so missing tanks are not punished as background.
- Needs a patched criterion:
  - rfdetr: SetCriterion's `loss_labels`, masking the focal-loss column of the unlabelled class per image.
  - HF: the same in D-FINE's loss.
  - YOLOX: mask `cls_targets` and the objectness of non-matched anchors for that class. YOLOX's objectness is shared across classes, so masking it is messier there.
- The `labelled` field on each image is already in the two-class set for this.
- Training on pseudo-pools with masked tanks is a reasonable middle path.

## Smoke tests

Each smoke test was 1 epoch on 96 train tiles, with 32 valid tiles, on the contended GPU. Total training time was about 6 min.

| Run | Init | Batch | Time | Speed | Full-epoch estimate (contended) | Peak MPS driver | Peak footprint |
|---|---|---|---|---|---|---|---|
| RF-DETR Small two-class 512 (`train_rfdetr.py --smoke`) | random | 1, accum 16 | 4.0 min (3:24 train, the rest eval) | 2.13 s/tile | 49.6 min | 2.75 GB | 4.5 GB |
| D-FINE-N (`train_hf.py --model dfine_n --smoke`) | COCO (ustc-community/dfine-nano-coco, 15 MB) | 8 | 1.26 min | 2.92 s/iter | 7.3 min | 3.4 GB | 4.7 GB |
| YOLOX-tiny (`train_yolox.py --size tiny --smoke`) | random | 16 | 0.45 min | 2.71 s/iter (median of 3 iters) | 3.4 min | 4.4 GB | |

Contention calibration: RF-DETR Small trained 6x slower than the product's quiet runs (0.353 s per tile: 628 tiles in 3.7 min, same settings).

Quiet estimates in the recommendation above:
- RF-DETR comes from the product runs.
- D-FINE and YOLOX are the contended times divided by 3 to 6.

All three fit in 16 GB with room to spare. Validation P/R after one epoch on 96 tiles is 0, as expected, and says nothing about the architectures.

## What failed or needed work

- **yolox 0.3.0 on MPS.**
  - It casts with legacy type strings (`.type('torch.mps.FloatTensor')`), which raises `ValueError: invalid type`. This happens in four places: the grid in `get_output_and_grid`, `decode_outputs`, `bboxes_iou` (SimOTA) and `IOUloss`.
  - `alt/yolox_mps.py` monkeypatches all four with `.to(dtype)`. Checked: training loss and backward run on MPS, and decode plus NMS run.
  - Its CPU-fallback branch calls `.cuda()` but only runs in `mode == "cpu"`, which is never used.
  - Install: `--no-build-isolation`, plus loguru and tabulate, all with `--no-deps`.
- **DEIMv2 Atto and Femto:** the HF repos returned 401, so they are not benched. DEIMv2 S and larger use a DINOv3 backbone with its own licence, so they are excluded.
- **DEIMv2 N and Pico:** the only HF conversion is third-party (`harshaljanjani/...`). The original is Intellindust, Apache-2.0. Prefer converting from the original before shipping.
- **LW-DETR-tiny:** 100 queries against up to 95 tanks per UFMG train tile (p99 79). That leaves too little slack, and it is not recommended.
- **YOLO-family raw timings** exclude decode and NMS. YOLOX was re-timed with them (the `_post` rows). Ultralytics was not, but it is AGPL anyway.
- **Ultralytics settings file:** the first `ultralytics` import wrote `~/Library/Application Support/Ultralytics/settings.json` before `YOLO_CONFIG_DIR` was set. Later runs use `out/alt/ultralytics_cfg`. The stray file is harmless and can be deleted.
- `ultralytics` 8.4.219 (AGPL-3.0) is installed in the worktree venv for the reference timings only. Nothing under `scanner/` outside `speed/alt/models.py` imports it. Uninstall it before the repo goes public if that matters.

## Files

| File | What it does |
|---|---|
| `alt/models.py` | candidate builders |
| `alt/bench_alt.py` | the interleaved bench |
| `alt/collect.py` | writes `out/altmodels.json` |
| `alt/make_twoclass.py` | builds the pseudo-labelled two-class set |
| `alt/train_rfdetr.py` | RF-DETR Nano or Small two-class; its output is readable by `infer.py` |
| `alt/train_hf.py` | D-FINE, DEIMv2, RT-DETRv2 and LW-DETR |
| `alt/train_yolox.py` | YOLOX training |
| `alt/yolox_mps.py` | YOLOX MPS patches |
| `variants/hf2cls.py` | `Windowed`, infer.Detector's window logic for any model, plus `HF2Cls` |
| `variants/yolox2cls.py` | YOLOX variant, built on `Windowed` |

`variants/yolox2cls.py` was checked on the full 4096 px bench mosaic with a random-init checkpoint. It ran 121 windows in 7.4 to 11.6 s on the contended GPU, and the hit fields match `infer.py`'s.

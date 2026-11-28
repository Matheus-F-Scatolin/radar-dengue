# Tiling: doing less work per scan with the same models

Track: change which windows the detector runs and how they are cut, keeping the two RF-DETR Small models
(`pools028`, `tanks028`) and their weights. Baseline (`infer.Detector`): 512 px windows, overlap 128, batch 8,
threshold 0.4, all-black windows skipped, a box cut by an inner window edge dropped, per-class NMS at IoU 0.5.

All code is under `scanner/speed/`; numbers are in `out/tiling.json` (built by `summarize_tiling.py`).

## How it was measured

- Engine: `variants/_tiling.py` (class `Tiled`). With every option at its default it reproduces the baseline
  exactly (`tiling_identity`: recall and precision 1.0 per class on all six mosaics).
- Variants: `variants/tiling_{circle,overlap,bigwin,hsv,uniform,combo,safe,shift}.py`, each a thin `make()`.
- Windows: `count_windows.py` plans the windows with the models stubbed out (`out/tiling_windows.json`,
  `out/tiling_windows_580.json`). Window counts are totals over the six saved mosaics, both models.
- Agreement with the baseline: `accuracy.py` (and `accuracy580.py` for the synthetic 580 m mosaics), per class,
  pooled over the six mosaics, hits within the scan radius, matched within 3 m.
- Ground truth, tile level: the UFMG test tiles (512 px, one window each). Blind to grid changes, so useful only
  for window size and pre-filters.
- Ground truth, whole images (new, `ufmg_full.py`): the 65 whole resampled UFMG test images (35 pool images with
  811 pools, 30 tank images with 2911 tanks, 1371 x 771 px at 0.28 m/px, the detector's own test split) go through
  `detect()` as mosaics, so overlap and window size do show. Baseline: pool P 0.8632 R 0.9260 AP50 0.9108;
  tank P 0.7054 R 0.7214 AP50 0.6410.
- Time: `bench_detector.py`, variants interleaved per mosaic, 3 repeats, median per mosaic, summed. Other agents
  were using the GPU at the same time, so per-mosaic ratios are noisy (0.6 to 1.3); the totals track the window
  counts closely, and the window count is the number to trust.
- Safe rule: per class, recall and precision against the baseline hits >= 0.97 (500 m, in radius) and UFMG test
  P and R within 0.01 of the baseline.

## Window counts

Baseline: 1416 windows at 500 m, 1732 on the synthetic 580 m mosaics.

| Variant | 500 m | 580 m | vs baseline |
|---|---|---|---|
| circle skip, margin 0 | 1204 | 1462 | 0.850 / 0.844 |
| circle skip, margin 5 m (`tiling_circle`) | 1216 | 1478 | 0.859 / 0.853 |
| circle skip, margin 30 m | 1266 | 1548 | 0.894 / 0.894 |
| uniform skip, grey std < 6 | 1380 | 1682 | 0.975 / 0.971 |
| uniform skip, grey std < 12 | 1364 | 1662 | 0.963 / 0.960 |
| HSV pool pre-filter h 80-120 s>=50 v>=60, 60 px | 1314 | 1591 | 0.928 / 0.919 |
| HSV pool pre-filter h 85-115 s>=80 v>=80, 30 px | 1144 | 1370 | 0.808 / 0.791 |
| `tiling_safe` (circle 5 m + uniform 6 + HSV 60 px) | 1119 | 1353 | 0.790 / 0.781 |
| overlap pool 128, tank 64 | 1206 | 1518 | 0.852 / 0.876 |
| overlap pool 96, tank 64 | 1092 | 1390 | 0.771 / 0.803 |
| overlap pool 64, tank 64 | 996 | 1304 | 0.703 / 0.753 |
| overlap pool 128, tank 32 | 1180 | 1439 | 0.833 / 0.831 |
| `tiling_combo` (circle 5 m + tank overlap 64) | 1036 | 1292 | 0.732 / 0.746 |
| windows 640 (area in 512 px units) | 697 (1089) | 916 (1431) | 0.769 / 0.826 by area |
| windows 768 | 516 (1161) | 602 (1354) | 0.820 / 0.782 by area |
| windows 1024 | 300 (1200) | 320 (1280) | 0.847 / 0.739 by area |

Black windows: the baseline already skips all-black windows (11 in jdeuropa, 7 in vilaolimpia, where the
mosaic edge leaves no tiles). Partly black windows are few (20 over 90% black, all in jdeuropa) and still need
running, because the image part can hold a pool. Near-uniform windows exist only over open water (Pampulha lagoon).

## Results per technique

### Circle skip (safe, recommended)

`scan.py` keeps a site only if its centre is within the radius. A box whose centre is inside the circle lies
wholly inside every window that sees it whole, and each of those windows touches the circle, so skipping
windows whose square is farther than radius + margin from the centre cannot lose an in-radius box. With margin 0
the only possible difference is in the variant's favour (the baseline can drop an in-radius box to an
out-of-radius NMS duplicate). 5 m covers rounding of `dist_m` and the Mercator versus haversine difference.

- Agreement in radius: 1.0 / 1.0 for both classes at 500 m (margins 0, 5, 30) and at 580 m (585 hits:
  266 pools, 161 tanks). UFMG tile and whole-image checks identical (no centre given there, nothing skipped).
- Windows: -14% (1216 / 1416 at 500 m; 1478 / 1732 at 580 m).
- Time: total ratio 0.847 at 580 m (speed-up 1.18x), 0.858 at 500 m (1.17x) at 500 m.
- Hits outside the radius change (the corners are no longer scanned), which nobody sees: the scan drops them.

### Uniform-window skip (safe, tiny)

Skips windows whose grey standard deviation is below a threshold. Only Pampulha (lagoon water) triggers it:
36 windows at std 6, 52 at std 12 (both models). Agreement 1.0 / 1.0; UFMG identical. About -2.5% windows
overall; worth keeping only because it costs nothing.

### HSV pre-filter for the pool model (safe only when loose; small gain)

Runs the pool model only on windows with at least N water-blue pixels. Blue pixels are in almost every urban
window (cars, roofs, tarps), so a loose filter skips little, and a tight one loses pools:

- h 80-120, s>=50, v>=60, 60 px: pool windows -14% (102 skipped of 708), almost all in Pampulha (lagoon) and
  jdeuropa (park); pool agreement R 0.9946 (1 of 185 lost), P 1.0; tanks untouched; UFMG tile and whole-image
  checks identical (no UFMG test tile skipped). Passes the safe rule.
- h 85-115, s>=80, v>=80, 30 px: pool windows -38%, but pool R 0.9676 (6 of 185 lost): fails.
- The pool that px60 loses is a real hit of the baseline. The gain is concentrated in scenes with big water or
  park areas; in dense city it skips nothing.

### Smaller overlap (not safe by the rule; the ground truth says it is a fair trade for tanks)

Overlap must stay above the largest object for the edge-drop rule. Tanks are small (a few metres), so tank
overlap 64 or 32 is geometrically fine; pools need more.

- Pool overlap 96 or 64: pool agreement R 0.90-0.92, P 0.93-0.94; whole-image UFMG pool P +0.006 / +0.009,
  R -0.002 / -0.001, AP50 -0.003. So the pool model is no worse against ground truth, but its hits move.
- Tank overlap 64: tank agreement R 0.632, P 0.625 at 500 m (0.658 / 0.741 at 580 m). Tank overlap 32: R 0.540,
  P 0.797. Whole-image UFMG for tank overlap 64: P +0.016, R -0.013, AP50 -0.014 (overlap 32: P +0.017,
  R -0.014).
- Windows -15% (tank overlap 64 alone), time ratio 0.857 at 500 m (1.17x), 0.851 at 580 m (1.18x).

Why the tank agreement is so low: tank hits sit right on the threshold. The median tank score is 0.51 and 115 of
159 baseline tank hits are below 0.6; any change of grid shifts tank scores by 0.06 to 0.12, so about a third of
them cross 0.4 either way. The noise floor proves it: the same baseline grid moved by 192 px (`tiling_shift`,
which runs more windows than the baseline) agrees only R 0.644, P 0.583 on tanks and R 0.903, P 0.918 on pools
(64 px shift: tanks 0.667 / 0.644, pools 0.914 / 0.934). On the whole UFMG images the shifted grid moves tank P by
-0.026 and R by +0.010. So "agreement with the baseline hits" cannot tell a grid change from a loss for tanks;
the whole-image ground truth can, and it shows tank overlap 64 inside the shift noise (|dP| 0.016, |dR| 0.013
versus 0.026 / 0.010 for a pure shift). It still misses the strict 0.01 rule by 0.003 on recall.

### Bigger windows (rejected)

The model runs at the window size (`predict(shape=(T, T))`), so objects keep their 0.28 m/px scale.

- Forward cost per 512 px area (`out/tiling_winsize.json`, under contention): 512 b8 76.8 ms, 640 b4 70.2,
  768 b4 73.2, 1024 b2 90.9. Fewer windows means less overlap area, but the cost per area barely drops (-5 to
  -9%) and is 18% higher at 1024. Net area saving 18-25% at most, before accuracy.
- Accuracy falls as the input moves away from the training size: whole-image UFMG for 640: pool R -0.006,
  tank P +0.014 R +0.007 (fine); 768: pool R -0.016, tank R -0.053, AP50 -0.055; 1024: pool R -0.163,
  tank R -0.284. Baseline agreement at 640: pool 0.919 / 0.939, tank 0.655 / 0.722.
- 640 is the only size that holds up, and it saves less than circle skip with no exactness. Not worth it.

## Time

Interleaved bench, 3 repeats, five variants per run (`out/bench/*tiling580.json`, `*tiling500.json`).
Ratio = variant total / baseline total; speed-up = its inverse.

| Variant | 580 m ratio | 580 m speed-up | 500 m ratio | 500 m speed-up | windows ratio 580 / 500 |
|---|---|---|---|---|---|
| `tiling_circle` (5 m) | 0.847 | 1.18 | 0.858 | 1.17 | 0.853 / 0.859 |
| `tiling_safe` | 0.824 | 1.21 | 0.841 | 1.19 | 0.781 / 0.790 |
| overlap pool 128, tank 64 | 0.851 | 1.18 | 0.857 | 1.17 | 0.876 / 0.852 |
| `tiling_combo` (circle + tank overlap 64) | 0.721 | 1.39 | 0.733 | 1.36 | 0.746 / 0.732 |

Baseline: 50.1 s for the six 500 m mosaics (35 ms per window; the GPU was quieter) and 94.7 s for the six 580 m
mosaics under heavier contention (55 ms per window). The 500 m run is the cleaner one: every mosaic moved the same
way. Detector time is proportional to the windows run. The HSV and uniform checks cost about 2 ms per window on
the CPU (measured) and run on every window, about 3 s per six mosaics, which is why `tiling_safe` lands at 0.841
rather than at its window ratio 0.790; vectorising the checks over the whole mosaic once would recover most of it.

## Recommendation

1. Adopt the circle skip with a 5 m margin (`tiling_circle`). It is exact for what the scan returns and saves
   about 15% of detector time on every scan. It needs `center` and `radius` passed to `Detector.detect`, which
   `scan.py` already knows.
2. Add the uniform skip (std 6): free, exact here, helps only over open water.
3. The HSV pool pre-filter at h 80-120, s>=50, v>=60, 60 px passes the rule (1 of 185 pools lost) and helps big
   water or park scenes (Pampulha runs 81 of 121 pool windows, jdeuropa 73 of 110); in a dense city it does nothing. Optional.
   `tiling_safe` bundles 1 to 3: windows -21 to -22%, time ratio 0.841 at 500 m (1.19x), 0.824 at 580 m (1.21x).
4. Tank overlap 64 is a judgement call: ground truth moves within the grid-shift noise (tank P +0.016, R -0.013,
   AP50 -0.014), the pool model is untouched, and it saves another ~13%. It fails the strict rule because tank
   hits are unstable under any grid change, not because the model sees less. `tiling_combo` (circle + tank
   overlap 64) is the fastest tested option: 1.36x at 500 m, 1.39x at 580 m.
5. Rejected: pool overlap below 128 (moves pool hits for -8 to -15% windows), windows of 768 or 1024 (lose
   recall), HSV filters tight enough to matter (lose pools), and black-window work beyond the existing skip.

Not tried here: changing models, precision or backends (other tracks).

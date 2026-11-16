# What if 2026-27? Analogue seasons instead of a fitted dial

**Answer:** If 2026-27 runs +1 °C warmer with +30% rain, the four most similar BH seasons (2015-16, 2023-24, 2019-20, 2010-11) had 6.6k to 332k Jan-Jun cases (median 102k). On past seasons this method was no better than the all-season median, so the band is the message, not the median.

**Why analogues, not a regression dial:** A's weekly model explains 7-10% out of sample, and its season-level heat effect leans on two seasons. A fitted dial would print a precise-looking number that history does not support. Analogues show real years, with their real spread, and they cannot extrapolate.

## Method

- Input: `../rain-heat-lag/seasons.csv`.
- Pool: 16 seasons, 2010-11 to 2025-26.
- Three dimensions, standardised: Oct-Mar temperature anomaly, Oct-Mar rain as a ratio to the 2010-26 mean (1,016 mm), and log prior-season Jan-Jun cases. The prior value is fixed at 19,234, the Jan-Jun 2026 count.
- For each dial setting, take the 4 nearest seasons by Euclidean distance with equal weights, as briefed, and report their min, median and max.
- Grid: temperature −1 to +2 °C in 0.25 steps × rain ×0.5 to ×2.0 in 0.1 steps (208 cells).
- Dials are clamped to the observed range: temperature −1.22 to +1.46 °C, rain ×0.70 to ×1.56. Above +1.46 °C the dial just repeats the hottest seasons.

## Key numbers (Jan-Jun cases of the 4 analogues: min / median / max)

| Dial | Brief: 3 equal dims | Rain dropped (temp + prior) |
|---|---|---|
| Normal | 4.9k / 5.9k / 144k (20-21, 17-18, 10-11, 18-19) | 4.9k / 12k / 28k |
| +1 °C, +30% rain | 6.6k / 102k / 332k (15-16, 23-24, 19-20, 10-11) | 28k / 162k / 332k |
| +1 °C, normal rain | 28k / 162k / 332k (15-16, 23-24, 14-15, 12-13) | same |
| Normal temp, +30% rain | 6.6k / 18k / 56k | 4.9k / 12k / 28k |
| +2 °C (capped) | same as +1 °C | same |

Leave-one-season-out test (predict each season from the other 15, using its actual dials):
- **Brief's 3-dial version:** Spearman 0.11 (p=0.70). Mean absolute log error 1.26 vs 1.25 for the plain median of all seasons. Band coverage 11/16. It predicted 26k for 2023-24 (actual 332k) and 17k for 2018-19 (actual 144k).
- **Temperature + prior:** Spearman 0.40 (p=0.13), error 1.15, coverage 10/16.
- **Temperature only:** Spearman 0.39, error 1.15, coverage 9/16.
- No version shows significant skill.

## Robust vs fragile

**Robust:** warm settings pull in the two El Niño epidemics; cool settings pull in quiet years. A normal-weather setting can still return 2018-19 (144k), which shows that immunity and serotype matter as much as weather.

**Fragile:** everything else.
- In BH, warm seasons have been dry (temperature vs rain r = −0.54 across seasons). "+1 °C with +30% rain" has no close precedent: the nearest season is 1.6 SD away, so that cell mixes hot-dry and cool-wet years.
- With equal weights, the rain dial moves the band by swapping which years are nearest, not because rain matters (see A).

## Honesty notes (must print)

"15 seasons; immunity and serotype not observed; this is a range of history, not a forecast." The pool is in fact 16 seasons, and `grid.json` prints 16. The analogue band does not beat the long-run median out of sample.

## On the site

Demo panel "What if 2027?":
- Two sliders: Oct-Mar temperature (−1 to +2 °C) and Oct-Mar rain (×0.5 to ×2). The track beyond the observed range is greyed out, labelled "no BH season this hot yet" (or "this wet").
- Output: a horizontal band on a log axis from min to max, with a median dot and 4 season chips. Clicking a chip shows that season's weekly curve.
- I recommend shipping the "rain dropped" weighting (`by_weighting.temp_prior` in `grid.json`). Moving the rain slider then leaves the band unchanged, and a note explains why: "In 16 seasons, rain has not changed how big dengue got."

Copy: *"These four past seasons looked most like your setting. Their cases ranged from X to Y. History, not a forecast."*

Files: `analysis.py`, `grid.json`, `skill.json`, `analogues.svg`.

Self-score: novelty 4, robustness 2, usefulness 3.

# El Niño and dengue in Brazil's 27 state capitals

Does the Belo Horizonte pattern (`../README.md`) hold for the rest of Brazil? Short answer: only for **strong**
El Niños, and BH is the strongest case of all.

## Data and method

- Reported dengue cases, weekly, 2010 to mid-2026, for the 27 state capitals, from the InfoDengue `alertcity`
  API (`fetch.py`, one request per city, raw files in `raw/`, not in git).
- Season = January to June of year Y (epi weeks 1 to 26), the same window as `../build.py`. Calendar-year totals
  are run as a check.
- El Niño = NOAA ONI for Nov–Jan ≥ +0.5. Strong = ≥ +1.5, NOAA's own band, fixed before looking at the data.
  Strong seasons: 2009-10, 2015-16, 2023-24. Weak or moderate: 2014-15, 2018-19, 2019-20.
- `analyse.py`: per region and for all capitals summed, El Niño vs other seasons on log cases (permutation test,
  10,000 shuffles) and Spearman ONI vs log cases; per city, the same, with Benjamini–Hochberg over 27 cities.
- `chart.py`: a "bad year" for a city = January–June cases at or above that city's own 75th percentile over the
  17 seasons, so small and large cities count the same. Then: how many capitals had a bad year, per season.

## Results

**Bad-year count (the chart, `bad-years.png`).**

| Season type | Seasons | Capitals in a bad year (median) |
|---|---|---|
| Strong El Niño | 3 | 13 (10, 13, 23) |
| Weak or moderate El Niño | 3 | 6 |
| No El Niño | 11 | 7 |

Strong vs the rest: permutation p = 0.006. Spearman ONI vs count: ρ = 0.21 (weak; the link is with strong
events, not with El Niño as a sliding scale).

**Any El Niño, summed cases** (January–June, geometric-mean ratio El Niño / other seasons):

| Group | Ratio | Permutation p | Without 2024 |
|---|---|---|---|
| All 27 capitals | ×1.85 | 0.11 | ×1.33 |
| North | ×0.96 | 0.91 | ×0.84 |
| Northeast | ×1.32 | 0.28 | ×1.26 |
| Southeast | ×2.30 | 0.16 | ×1.48 |
| Southeast without BH | ×1.30 | 0.69 | – |
| South | ×1.24 | 0.81 | ×0.65 |
| Center-West | ×2.55 | **0.006** | ×2.03 |

**Per city.** 20 of 27 capitals have a ratio above 1 and 22 of 27 a higher El Niño median, but none survives
Benjamini–Hochberg (q < 0.05: 0 of 27).

## What this means for the story

- Do not tell the story with BH. BH is the most extreme capital; the Southeast without BH shows nothing.
- The national claim that holds: the three strong El Niño summers since 2009 came before the seasons with the
  most capitals in a bad year. 2023-24 put 23 of 27 capitals in a bad year, the national record season
  (about 6.5 million probable cases).
- Weak or moderate El Niños did not stand out. That matters because NOAA's November 2026 outlook calls the
  2026-27 event strong to very strong (recheck before quoting).

## Caveats (keep next to any number used)

- Three strong events. A pattern, not proof. 2009-10 (10) and 2015-16 (13) are close to the busiest non-El Niño
  seasons (2011-12: 12, 2021-22: 11); 2023-24 carries most of the contrast.
- Immunity and the virus type also decide a season: DENV-3 returned in 2024; in 2016 Zika and chikungunya
  circulated and some cases may have been confused.
- Reported cases, not infections. Reporting changed over the years.
- Tests run: 6 groups × 2 windows × (permutation + Spearman), 6 without-2024 ratios, 1 Southeast-without-BH test,
  27 city tests (permutation + Spearman), 1 strong-vs-rest bad-year test plus its Spearman. The strong-vs-rest
  split was chosen after the any-El-Niño tests came back weak; it uses NOAA's fixed bands, but read it as
  exploratory.

## Run

```bash
.venv/bin/python research/el-nino/capitals/fetch.py
.venv/bin/python -I research/el-nino/capitals/analyse.py
.venv/bin/python -I research/el-nino/capitals/chart.py
```

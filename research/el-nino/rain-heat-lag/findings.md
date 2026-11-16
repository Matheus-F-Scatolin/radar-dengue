# Rain, heat and the seasonal illusion (BH, 2010-2026)

**Answer:** In Belo Horizonte, rain predicts *when* the dengue season comes but not *how big* it gets. Warm anomalies 2-4 months earlier do go with bigger years, mostly because the two hottest seasons (2015-16, 2023-24) were the two largest epidemics.

Data: Open-Meteo archive (ERA5, one cell at -19.92, -43.94), daily, 2009-01-01 to 2026-11-05. InfoDengue `alertcity` 3106200, 2010w01 to 2026w26; where it overlaps the scout's pull, it is identical. Weeks are epi weeks from `data_iniSE`. `analysis.py` reproduces everything.

## Key numbers (95% CI from 1,000 bootstrap resamples of Jul-Jun seasons)

| | Rain | Temperature |
|---|---|---|
| Raw r with log weekly cases, best lag | 0.31 at 12 wk (0.26 to 0.39) | 0.54 at 10 wk (0.48 to 0.61) |
| Seasonal cycle removed, lag 14 | **−0.07 (−0.15 to 0.03)** | **0.30 (0.15 to 0.41)** |
| Season level, Oct-Mar vs Jan-Jun cases, Spearman (n=17) | −0.24 (p=0.35) | 0.71 (p=0.002) |

- **Scout's claim re-checked:** on his exact window (2010-2024) I get rain −0.07 and temperature 0.31 at lags 12-16. Confirmed.
- **Distributed-lag model:** deseasonalised log cases on temperature anomaly at lags 8, 12 and 16 weeks, plus log prior-season cases (835 weeks, 16 seasons, 2010-11 to 2025-26). Leave-one-season-out R² is **0.07**.
  - Temperature lags alone: 0.10.
  - 4-week-mean lags plus prior: 0.20.
  - Prior-season cases alone: −0.10.
  - Rain lags plus prior: −0.10.
  - Intercept only: −0.06.
  - On the brief's 15 seasons (to 2024-25): 0.07, 0.10 and 0.21 for the first three.
- **+1 °C:** a +1 °C anomaly held at lags 8-16 weeks goes with **+58% weekly cases** (bootstrap CI +21% to +85%; season-clustered CI +29% to +94%). The residual SD is 0.96 log units, so a typical week is still off by a factor of about 2.6.
- At season level: ×4.5 Jan-Jun cases per +1 °C Oct-Mar anomaly (bootstrap ×2.0 to ×10.4), leave-one-out R² 0.35.
- Rain:
  - 2025-26, the wettest Oct-Mar in the record (1,588 mm): 19k cases.
  - 2021-22 (1,527 mm): 7.7k cases.
  - 2023-24 (922 mm): 332k cases.

## Robust vs fragile

**Robust: the rain null.** At lags 12-16, deseasonalised rain r stays between −0.09 and 0.00 in every variant: harmonic (3-term) climatology, excluding 2020-21, linear detrending, log growth, log Rt and within-season only. Adding rain to the model lowers out-of-sample R².

**Fragile: the temperature effect.**
- It survives the harmonic climatology (0.29), excluding 2020-21 (0.33) and detrending (0.28).
- It **collapses with week-to-week growth as the outcome (0.07 at lag 14, CI −0.00 to 0.14; peak 0.17 at lag 9), with log Rt (0.08), or when each season's mean is removed (0.11)**. Heat explains which years are big, not the weekly rhythm inside a year.
- Dropping 2015-16 and 2023-24 cuts the season-level slope to 1.17 (CI −0.11 to 2.45) and leave-one-out R² to 0.03.
- Prior-season cases, the immunity proxy, add nothing linear (coef −0.01, CI −0.18 to 0.15). After a big year the next one is small, but small years also follow small years.
- Serotype turnover (DENV-4 in 2013, DENV-2 in 2019) is not observed. It probably explains 2012-13 and 2018-19, which were not hot seasons.

## Honesty notes

- Reanalysis not gauge.
- One 0.25° cell.
- Notifications not infections.
- 15 seasons. This is the brief's count. With 2025-26 now complete, this run uses 16 seasons for the model and 17 Jan-Jun windows for the season table. The sample is still tiny, and two El Niño seasons carry the heat result.

## On the site

Landing page, a section titled "Does rain bring dengue?":
- `lag-curves.svg` becomes one interactive chart with a **"Raw / Season removed"** toggle. On toggle, the blue rain curve sinks to zero and the red heat curve stays up.
- A lag slider (0-24 weeks) shows both r values with their intervals.
- Below it, the 17-season scatter (`seasons.svg`), one dot per season; hovering shows the year and its cases.

Copy: *"Rain tells Belo Horizonte that dengue season is coming. It has never told us how bad it will be. Heat, three months earlier, has, but only in part."*

In the demo, drop any rain-driven risk input. Show the Oct-Mar temperature anomaly so far as context, not as a forecast.

Files: `analysis.py`, `lag-curves.json` (all curves and variants), `seasons.csv`, `model.json`, `lag-curves.svg`, `seasons.svg`.

Self-score: novelty 3, robustness 4 for the rain null and 2 for the size of the heat effect, usefulness 4.

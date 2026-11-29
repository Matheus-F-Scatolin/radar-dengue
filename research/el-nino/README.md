# El Niño and dengue (Belo Horizonte, 2009-10 to 2025-26)

The evidence behind the "why now". `rain-heat-lag/` and `what-if-2027/` come from the
owner's earlier work, unchanged except for paths; `build.py`, the chart and `capitals/` were made here. Notes
inside their `findings.md` about "the brief", "the scout" or "the site" refer to that earlier work.

![El Niño seasons](el-nino-seasons.png)

## The finding

**Big dengue years in BH come with El Niño.** 3 of the 4 biggest seasons followed an El Niño summer
(2023-24, 2015-16, 2018-19; the exception is 2012-13). Median January–June cases: **105,805 after El Niño**,
6,552 after La Niña (6 and 7 seasons of 17).

**The mechanism we can show is heat, not rain.**
- October–March ran +0.5 °C above normal in El Niño summers and −0.55 °C in La Niña ones.
- Warmer summers went with bigger seasons: Spearman ρ = 0.71 (p = 0.002, n = 17).
- Wetter summers did not: ρ = −0.24. The wettest, 2025-26 with 1,588 mm, had 19,234 cases.
- Weekly: with the seasonal cycle removed, rain's link with cases 14 weeks later is −0.07 (95% CI −0.15 to
  0.03); temperature's is 0.30 (0.15 to 0.41). Rain marks *when* the season comes, not *how big* it gets.

**What it cannot prove.** It is one city and 17 seasons, a correlation. Immunity and the virus type in
circulation also decide a season and are not observed; 2012-13 was big without El Niño. The heat effect at
season level leans on the two hottest seasons (2015-16 and 2023-24). The weekly model explains 7–10% out of
sample. Weather is one ERA5 reanalysis cell over the city.

**Do not turn this into a forecast.** `what-if-2027/` tried "the four most similar past seasons" for a warmer
2026-27: on past seasons it was no better than the plain median (leave-one-out Spearman 0.11). If a page uses
it, the band of real past years is the message, never a number.

## How it links to the product

The national "why now" is El Niño (see `docs/narrative.md`). The local half is the same variable: heat. The
scanner's area context measures whether the built ground around the person is hotter than its surroundings,
which is the satellite signal that held in four of five cities (`research/satellite/`). So the story runs
from the Pacific to the block: El Niño → hotter summer → bigger dengue year → and the hottest blocks of the city
are where it lands hardest.

## Files

| File | What |
|---|---|
| `build.py` | Reads `rain-heat-lag/seasons.csv`, adds NOAA ONI (Nov–Jan), writes `el-nino-seasons.json` and `el-nino-seasons.png`. |
| `el-nino-seasons.json` | One row per season (rain, temperature anomaly, Jan–Jun cases, ONI, phase) and the summary numbers above. |
| `rain-heat-lag/` | Analysis A: lag curves (raw and deseasonalised), season table, distributed-lag model. `findings.md` has every number. Rerun: `.venv/bin/python research/el-nino/rain-heat-lag/analysis.py` (downloads InfoDengue and Open-Meteo into `raw/`, not in git). |
| `what-if-2027/` | Analysis E: analogue seasons for a warmer 2026-27, with its no-skill test. |
| `capitals/` | The same question for the 27 state capitals; the source of the landing page's El Niño section. See `capitals/README.md`. |
| `national/` | Brazil per year, 2008–2025: notified cases, SUS admissions and deaths; the main README's chart. See `national/README.md`. |

Sources: InfoDengue `alertcity` (geocode 3106200), Open-Meteo archive (ERA5, −19.92, −43.94), NOAA Oceanic
Niño Index v5 (https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt, checked 11 Nov 2026).

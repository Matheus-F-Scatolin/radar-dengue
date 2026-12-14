# Dengue in Brazil by year, three measures (2008-2025)

The chart in the main README's "Why now". `chart.py` draws `three-measures.png` and its Portuguese twin `three-measures-pt.png` from `national.csv`.

![Dengue in Brazil per year, 2008-2025](three-measures.png)

**What it shows.** 2024, after the strong 2023-24 El Niño, is the highest year since 2008 in notified cases
(10.3 million), SUS hospital admissions (167 thousand) and confirmed deaths (6,322). 2010, after the strong 2009-10
El Niño, was the highest so far in all three. Admissions set only these two highs in 18 years.

**What it cannot show.** Three strong El Niño seasons only, and most of the contrast is 2024: in an exploratory
search of 89 tests across national, state and capital measures, no strong-vs-rest difference held once 2024 was
left out (p = 0.13 to 0.44). 2016, also a strong El Niño, was below 2015. Weak or moderate El Niños do not stand
out. Immunity and the virus type in circulation also decide a season. A pattern, not proof, and not a forecast.

## Data

`national.csv`, one row per year:

| Column | What | Source |
|---|---|---|
| `oni_ndj` | NOAA Oceanic Niño Index, Nov (year-1) to Jan (year) | https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt |
| `notified_cases` | all notified dengue cases, epi year (includes suspected cases later discarded, so above the "probable" counts in the news, about 6.5 million in 2024) | Ministério da Saúde/Sinan, "Série histórica de casos notificados de dengue 2000-2026" |
| `sus_admissions` | SUS hospital admissions, ICD-10 A90 + A91, by month of care and place of residence, calendar year | DATASUS TabNet SIH/SUS, `sih/cnv/nruf.def` |
| `confirmed_deaths` | confirmed dengue deaths, epi year (lab + clinical-epidemiological criteria since 2007) | Ministério da Saúde/Sinan, "Série histórica de óbitos confirmados de dengue 2000-2026" |

All checked 29 Nov 2026. Ministry pages:
https://www.gov.br/saude/pt-br/assuntos/saude-de-a-a-z/d/dengue/situacao-epidemiologica/serie-historica-de-casos-notificados-de-dengue-2000-2026
and the matching `serie-historica-de-obitos-confirmados-de-dengue-2000-2026`. The numbers were copied from the
Ministry PDFs and a TabNet query (item 42 + 43 of the ICD-10 morbidity list); the fetch scripts are not kept.
El Niño bands are NOAA's, fixed before looking: strong ≥ +1.5, weak or moderate +0.5 to +1.4.

# Research

The evidence behind Radar Dengue: why now (El Niño and dengue), and what satellite imagery can and cannot say
about dengue (which sets what the scan is allowed to claim). Nulls are kept: they are why the product shows no
risk percentage and no forecast.

Some write-ups were copied from the owner's earlier repo, dengue-alert (private). Scripts and files they name
that are not in this folder live there; each sub-README says which.

| Study | Question | Answer in one line | Rebuild | Used on the product pages |
|---|---|---|---|---|
| [El Niño, Belo Horizonte](el-nino/README.md) | Do big BH dengue seasons follow El Niño, and through what? | 3 of the 4 biggest of 17 seasons followed El Niño; warmer summers went with bigger seasons (ρ 0.71), wetter ones did not (ρ −0.24). | `el-nino/build.py` (after `rain-heat-lag/analysis.py`) | `docs/narrative.md`: BH as a close-up only, and the heat mechanism (ρ 0.71 and −0.24). |
| [El Niño, 27 capitals](el-nino/capitals/README.md) | Does the BH pattern hold across Brazil? | Only for strong El Niños: 10, 13 and 23 of 27 capitals had a bad year, against a median of 7 in other seasons (p = 0.006); no single city survives correction. | `el-nino/capitals/fetch.py`, `analyse.py`, `chart.py` | Landing page section "27 capitais, 17 temporadas": the bar chart (`seasons` in `prototypes/7-tampa/data.js`, from `capitals/seasons.csv`), "10, 13 e 23" and the median 7. Also `docs/narrative.md`. |
| [Rain, heat and lag](el-nino/rain-heat-lag/findings.md) | Does rain or heat months earlier predict BH's weekly cases? | Rain marks when the season comes, not how big (r −0.07 with the season removed); heat holds at 0.30, mostly through the two hottest seasons. | `el-nino/rain-heat-lag/analysis.py` | Feeds the BH numbers above (`rain-heat-lag/seasons.csv`). No number of its own on a page. |
| [What if 2027](el-nino/what-if-2027/findings.md) | Can past seasons like a warmer 2026-27 say how big it will be? | No (null): on past seasons the analogue method was no better than the plain median (leave-one-out Spearman 0.11). | `el-nino/what-if-2027/analysis.py` | None. It is why no page carries a forecast. |
| [01 Detector, Brumadinho](satellite/01-detector-brumadinho.md) | Can a colour detector find pools, tarps and open water? | Yes, as a proof of concept; no case data. | dengue-alert | None. The origin of the scanner's colour pipeline. |
| [02 Visible sites vs cases, BH](satellite/02-foci-vs-cases-bh.md) | Do catchments with more visible pools and tarps have more dengue? | No (null): they mark wealth; at the same literacy and house share, ρ −0.03. | dengue-alert | The rule "a place to check, never a focus" (`docs/narrative.md`). No number on a page. |
| [03 Hotspot hypotheses, BH](satellite/03-hotspot-hypotheses-bh.md) | What marks BH's hotspots? | Hotspots are stable and in low-rise house areas; of the satellite signals only surface heat and low ground by a stream survive wealth controls. | dengue-alert | The two area traits the scan reads (`scanner/context.py`) and the landing page's description of them. |
| [04 Trees and streams, BH](satellite/04-trees-and-streams-bh.md) | Do trees, woods and streams next door go with more dengue? | No (null): woods go with less, but that is the heat gradient again. | dengue-alert | None. |
| [05 Other cities](satellite/05-other-cities.md) | Does the BH pattern hold in São Paulo, Rio, Recife and Campinas? | Heat repeats in 4 of 5 cities (partial ρ +0.27 to +0.47), low ground in 3 of 5; visible objects are not a general marker. | dengue-alert | `docs/narrative.md`: "hotter areas had more dengue in BH, São Paulo, Rio and Recife". |
| [Low ground on a surface model](satellite/low-ground-dsm/README.md) | Is São Paulo's high low-ground share an artefact of the elevation model? | No: on bare-earth FABDEM it goes up (Vila Olímpia 72% → 84%); BH's yardstick does not transfer to flatter cities. | `satellite/low-ground-dsm/compare.py` | None yet; a proposed fix to the low-ground card (`docs/decisions.md`). |

Sources: dengue cases from InfoDengue (`alertcity`) and, for the BH catchment studies, SINAN notifications by health
centre; weather from Open-Meteo (ERA5); El Niño from NOAA's Oceanic Niño Index; census proxies from IBGE
Censo 2022; imagery from Landsat, Sentinel-2, Copernicus DEM, ESA WorldCover and Esri World Imagery. Each study
names its own.

Statistics convention for new area-level tests: [satellite/README.md](satellite/README.md). Charts are
Matplotlib. The SVGs came over from dengue-alert as they were: those in `el-nino/rain-heat-lag/` and
`el-nino/what-if-2027/` are Matplotlib output; `satellite/02-foci-vs-cases-bh.svg` was written by hand-rolled
SVG code there.

## Layout

```
research/
├── el-nino/                 BH study (build.py, el-nino-seasons.json/.png)
│   ├── capitals/            27 state capitals
│   ├── rain-heat-lag/       weekly lag analysis (BH)
│   └── what-if-2027/        analogue seasons; a null
└── satellite/               01..05 write-ups, each figure named after its write-up
    └── low-ground-dsm/      elevation-model check, run here
```

Run scripts from the repo root with `.venv/bin/python` (add `-I` when a script reads downloaded files). Raw
downloads go to each study's `raw/` folder, which is not in git.

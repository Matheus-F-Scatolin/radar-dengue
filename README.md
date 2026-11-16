# Radar Dengue

Entry for **Hack Brasil 2026**, track **Saúde & bem-estar**.

Share your location and Radar Dengue looks at the 500 m around you from above. It lists the places where the
*Aedes* mosquito could breed (pools, open water tanks, tarps, ponds, tyre shops and scrap yards) and reads two
traits of the area that went with more dengue in Brazilian cities: built ground hotter than its surroundings,
and houses on low ground near a stream. Then it tells you what to check.

**Why now.** On 4 Nov 2026 the Health Ministry said El Niño could raise dengue cases by 20% to 40% in 2027. In
Belo Horizonte, 3 of the 4 biggest dengue seasons since 2010 followed an El Niño summer, and the link runs
through heat. The full story and its sources are in [docs/narrative.md](docs/narrative.md).

## Status (16 Nov 2026)

| Part | State |
|---|---|
| Scanner (`scanner/`) | Works end to end from the command line for any point. Prototype detector, tuned on two images. |
| Landing page | Not started. Being rewritten from zero. |
| App (share location → result) | Not started. |

## Repository

| Path | What |
|---|---|
| [`scanner/`](scanner/README.md) | `scan.py LAT LON --radius 500`: candidate breeding sites plus area context (heat, low ground). Outputs JSON, CSV, KML, a map, a gallery and a context figure. |
| [`research/el-nino/`](research/el-nino/README.md) | El Niño and dengue in BH, 17 seasons: the evidence for the why-now, with its season table and chart. |
| [`research/satellite/`](research/satellite/README.md) | What satellite imagery can and cannot say about dengue, tested in BH, São Paulo, Rio, Recife and Campinas. |
| [`docs/narrative.md`](docs/narrative.md) | The story, the why-now sources, the Health Ministry guidance (verbatim), what the scan may claim. |
| [`docs/decisions.md`](docs/decisions.md) | Why things are the way they are, newest last. |

This repo was split from **dengue-alert** (private), which keeps the original BH data-story website and the
full analysis code. See `docs/decisions.md`.

## Run the scanner

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python scanner/scan.py -19.8165 -43.9555 --radius 500
```

Results go to `scanner/out/<lat>_<lon>_<radius>m/`. A cold run fetches about 250 imagery tiles and Landsat,
DEM and WorldCover windows from Planetary Computer; expect a few minutes.

## Data sources

Esri World Imagery (prototype only; a product needs licensed imagery), Sentinel-2 L2A, Landsat 8/9, Copernicus
DEM GLO-30 and ESA WorldCover via Microsoft Planetary Computer, OpenStreetMap (Overpass), InfoDengue, Open-Meteo
(ERA5), NOAA Oceanic Niño Index, Ministério da Saúde.

# Radar Dengue

Entry for **Hack Brasil 2026**, track **Saúde & bem-estar**.

Share your location and Radar Dengue looks at the 500 m around you from above. It shows places where the
*Aedes* mosquito could breed: pools, water tanks and ponds seen on aerial and satellite images, plus tyre
shops, scrap yards, building sites and other places from open maps and business registers. It also reads two
traits of the area that went with more dengue in Brazilian cities: built ground hotter than its surroundings,
and houses on low ground near a stream. Each place is a place to check, not a focus. A health agent gets the
same places as a walking route along the streets.

**Why now.** NOAA (12 Nov 2026) puts a strong to very strong El Niño through January–March 2027 above a 79%
chance. On 4 Nov 2026 the Health Ministry told the press it expects 20% to 40% more dengue cases in 2027,
without giving data. In Brazil's 27 state capitals, the three strong El Niño summers since 2009 came before
seasons with 10, 13 and 23 capitals in a bad dengue year, against a median of 7 in other seasons
(InfoDengue + NOAA ONI, 17 seasons). Three events are a pattern, not proof: immunity and the virus type also
decide a season. The full story and its sources are in [docs/narrative.md](docs/narrative.md).

## Status (19 Nov 2026)

| Part | State |
|---|---|
| Scanner (`scanner/`) | v2 (17 Nov). Trained detectors for pools and water tanks, ponds from Sentinel-2, places from OSM, the BH business register and Overture, heat and low-ground context. Checked on an eval set in 5 cities. |
| API (`api/`) | Works locally. Scans any point in Brazil in about 2 minutes (instant when cached), streams places as each source finishes, plans a walking route along streets. Refuses points outside Brazil or at sea. |
| App (`demo/`) | One demo with a resident mode and a health-agent mode, running on the local API. A bundled example (Venda Nova, BH) also opens from disk. Fixes from a six-city usability test and from iOS Safari are in (19 Nov). |
| Landing page (`prototypes/`) | "A tampa" (`prototypes/7-tampa/`) picked; first full version in three.js, 20 Nov 2026. Older openings stay for reference. |
| Deploy | Cloud Run, one service for the pages and the API (`deploy/`, 26 Nov). Esri imagery and the public OSRM, Nominatim and Photon servers are for the prototype only. |

## Repository

| Path | What |
|---|---|
| [`scanner/`](scanner/README.md) | `scan.py LAT LON --radius 500`: candidate breeding sites plus area context (heat, low ground). Outputs JSON, CSV, KML, a map, a gallery and a context figure. Also the detectors (`detector/`), the eval set (`eval/`, audit page in `eval_review/`), the crop classifier (`classifier/`) and the places lookup (`places.py`). |
| [`api/`](api/README.md) | Local server for the demo: `/scan` with live progress, `/route`, `/suggest` (search as you type), `/place`. Also serves `demo/`. Privacy rules for the shared location are in its README. |
| `demo/` | The app: share a location (GPS, address or map), watch the radar scan, browse the places, or get the agent's worklist and route. |
| `prototypes/` | Landing page prototypes; `prototypes/index.html` lists them. |
| [`research/el-nino/`](research/el-nino/README.md) | El Niño and dengue: Belo Horizonte over 17 seasons and the 27 capitals (`capitals/`), the evidence for the why-now. |
| [`research/satellite/`](research/satellite/README.md) | What satellite imagery can and cannot say about dengue, tested in BH, São Paulo, Rio, Recife and Campinas. |
| [`video/`](video/README.md) | The submission film: a path tracer, simulation and synthesised sound written for it (macOS, Metal), joined to the demo recording. The videos are not in git; the submission video is in the GitHub release [`film-v1`](https://github.com/Matheus-F-Scatolin/radar-dengue/releases/tag/film-v1). |
| [`docs/narrative.md`](docs/narrative.md) | The story, the why-now sources, the Health Ministry guidance (verbatim), what the scan may claim. |
| [`docs/storyline.md`](docs/storyline.md) | The four beats the landing page tells. |
| [`docs/decisions.md`](docs/decisions.md) | Why things are the way they are, newest last. |

This repo was split from **dengue-alert** (private), which keeps the original BH data-story website and the
full analysis code. See `docs/decisions.md`.

## Run it

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt
uv pip install --python .venv/bin/python -r scanner/detector/requirements.txt
bash scanner/detector/get_weights.sh   # detector weights, about 255 MB; needs `gh auth login`
```

Without the weights the demo still runs, but live scans use the older colour pipeline.

The demo and its backend:

```bash
.venv/bin/python -I api/server.py
```

Open <http://localhost:8765/>: it goes to the landing page, "A tampa". The app is at <http://localhost:8765/demo/>;
"Ver um exemplo" plays the bundled scan, and any other point is scanned live.

The scanner alone, from the command line:

```bash
.venv/bin/python scanner/scan.py -19.8165 -43.9555 --radius 500
```

Results go to `scanner/out/<lat>_<lon>_<radius>m/`. A cold run fetches about 250 imagery tiles and Landsat,
Sentinel-2, DEM and WorldCover windows from Planetary Computer; expect a couple of minutes.

## Data sources

Esri World Imagery (prototype only; a product needs licensed imagery), the municipal orthophotos of São Paulo
(GeoSampa 2020, CC BY-SA 4.0) and Rio (IPP Mosaico 2024, CC BY 4.0) where they cover the point, Sentinel-2 L2A, Landsat 8/9, Copernicus
DEM GLO-30 and ESA WorldCover via Microsoft Planetary Computer, OpenStreetMap (Overpass, Nominatim, Photon, OSRM),
Prefeitura de Belo Horizonte business register (CC-BY), Overture Places, UFMG BH-Pools and BH-WaterTanks
(imagery © Google Earth) for detector training, InfoDengue, Open-Meteo (ERA5), NOAA Oceanic Niño Index,
Ministério da Saúde.

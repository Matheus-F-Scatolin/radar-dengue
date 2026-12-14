# Radar Dengue

![The Radar Dengue start screen, with the radar spinning](docs/img/radar.gif)

**Share your location and see, from above, the places to check within 500 m of you.**

Hack Brasil 2026 · the Saúde & bem-estar (Health & Wellbeing) track

[Open Radar Dengue](https://radar-dengue.vercel.app/) ·
[See an example](https://radar-dengue.vercel.app/demo/?start=example) ·
[Watch the video](https://youtu.be/sy8A1FjOBZY) (in Portuguese)

## Why now

NOAA (Nov 12, 2026) gives a greater than 79% chance of a strong to very strong El Niño through January–March 2027.
The last strong El Niño, in 2023-24, came before Brazil's worst dengue year since 2008: 2024 had 10.3 million
reported cases, 167,000 hospital admissions in SUS (the public health system) and 6,322 deaths, a record on all
three measures. In 2010, after another strong El Niño, all three also set records (Brazil's Ministry of
Health/Sinan, DATASUS/SIH/SUS, NOAA ONI).

![Reported cases, SUS hospital admissions and deaths from dengue in Brazil by year, 2008–2025, with the El Niño summers highlighted](research/el-nino/national/three-measures.png)

## What it does

- **For residents:** pools, water tanks and ponds seen in aerial and satellite imagery, plus tire shops,
  scrapyards and construction sites from open maps and business registries. Each one is a place to check.
- **For the health agent:** the same places become a walking route through the streets.
- **About the area:** two traits that went with more dengue in Brazilian cities: built ground hotter than its
  surroundings, and homes on low ground near a stream.

## How it works

### Architecture

![How the parts fit together: browser, Cloud Run, Modal and the open data](docs/diagrams/system.svg)

### The scanner

A scan reads several sources at once, and places reach the app as each source finishes.

![A scan: the steps run at the same time](docs/diagrams/scan.svg)

### The detectors on the GPU

The pool and water tank detectors are RF-DETR models we trained. So that a scan does not wait minutes, they run
on a Modal GPU, and the scan falls back to the Cloud Run CPU if anything fails.

![The detectors: training and how long they take on each machine](docs/diagrams/detectors.svg)

| What we did | Gain |
|---|---|
| float16 inference | 3.5x faster on the Apple GPU (7.4 s to 2.1 s); identical pools, 247 of 248 water tanks kept |
| Skip the windows outside the scan circle | about 13% to 15% fewer windows, same findings |
| Detectors on a Modal GPU | 1.3 s of inference on an A10G, against 60 to 120 s on the Cloud Run CPU; about US$0.01 per scan |
| Warm the container at the start of the scan | the cold start of about 15 s runs alongside the downloads |
| CPU as a fallback | with no token, no free GPU within 60 s or any error, the same models run on the CPU |

Our own measurements, from Nov 26 and 27, 2026; the method is in [docs/decisions.md](docs/decisions.md).

### The landing page

The landing page is a three.js scene, with no build step.

![How the landing page is made](docs/diagrams/landing.svg)

### The film

The submission film was rendered by a Metal path tracer written for it, with synthesized sound.

![How the film is made](docs/diagrams/film.svg)

## Run

Prerequisites: [uv](https://docs.astral.sh/uv/) and Python 3.13 (`uv venv` downloads Python if it is missing).

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt -r scanner/detector/requirements.txt
bash scanner/detector/get_weights.sh   # detector weights, about 255 MB (with `gh` or `curl`)
mkdir -p ~/.config/radar-dengue && cp .env.example ~/.config/radar-dengue/.env   # optional: Google Maps key
.venv/bin/python -I api/server.py      # http://localhost:8765/
```

To install exactly the tested versions, replace `uv pip install` with one of the lock files:

```bash
uv pip sync --python .venv/bin/python requirements.lock   # without the detectors
uv pip sync --python .venv/bin/python --index-strategy unsafe-best-match scanner/detector/requirements.lock   # with them; CPU-only PyTorch on Linux
```

Optional, the business registries (Overture Places and Belo Horizonte City Hall), which bring tire shops,
scrapyards and auto repair shops:

```bash
uv pip install --python .venv/bin/python -r scanner/places/requirements-build.txt
.venv/bin/python -I scanner/places.py build   # about 4 min
```

Without the weights, the app runs with the old color pipeline. Without the registries, the Google key and Modal,
it also runs: with OpenStreetMap, the detectors on the CPU and no places from the registries.

Tests:

```bash
.venv/bin/python -m unittest discover -s tests -t .
```

Environment variables, all optional. The server also reads the Google key from the `.env` file; the others only
from the environment (`set -a; . ~/.config/radar-dengue/.env; set +a` before starting the server).

| Variable | What it does | Default |
|---|---|---|
| `GOOGLE_MAPS_API_KEY` | Street map, place names and address search from Google (Map Tiles, Geocoding and Places API (New)) | empty: OpenStreetMap |
| `RADAR_ENV_FILE` | File the server reads the Google key from | `~/.config/radar-dengue/.env` |
| `PORT` | Server port | `8765` |
| `RADAR_CACHE` | Folder for finished scans | `api/cache/` |
| `RADAR_IMAGERY` | `esri` always uses Esri; `auto` reads the São Paulo and Rio orthophotos inside those cities | `auto` |
| `RADAR_MODAL_APP` | Modal app that runs the detectors on a GPU | empty: detectors on this machine |
| `RADAR_MODAL_TIMEOUT` | Seconds to wait for the GPU before falling back to the CPU | `60` |
| `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET` | Modal credentials, read by the `modal` library | empty |
| `RADAR_ORIGINS` | Other sites allowed to call the API, comma-separated | empty |
| `RADAR_CLIENT_HOPS` | Which `X-Forwarded-For` entry is the client, for the usage limits | empty: automatic choice |
| `RADAR_COMMIT` | Commit that `deploy/deploy.sh` writes into the image; `/health` returns it in `commit` | the local git commit, or `unknown` |
| `RADAR_CSP_REPORT_ONLY` | `1` sends the security policy (CSP) as report-only, without blocking; for testing a stricter policy | empty: CSP enforced |

Since Dec 14, 2026 the site is a static copy on Vercel, with the Venda Nova example (`deploy/vercel/build.sh`).
The full deploy on Google Cloud (Cloud Run, Firebase Hosting and the Google key's daily quotas) is in
[deploy/README.md](deploy/README.md).

The details of each part are in [AGENTS.md](AGENTS.md).

| Folder | What |
|---|---|
| [`scanner/`](scanner/README.md) | The scan: detectors, open maps, heat and low ground |
| [`api/`](api/README.md) | The server: scan with live progress, walking route, address search |
| [`deploy/`](deploy/README.md) | The deploy on Google Cloud |
| `demo/` | The app |
| `landing/` | The landing page |
| [`video/`](video/README.md) | The film |
| [`research/`](research/README.md) | The studies behind each claim |

## Sources

Esri World Imagery (prototype only), orthophotos of São Paulo (GeoSampa 2020, CC BY-SA 4.0) and Rio (IPP 2024,
CC BY 4.0), Sentinel-2, Landsat 8/9, Copernicus DEM and ESA WorldCover via Microsoft Planetary Computer,
OpenStreetMap (Overpass, Nominatim, Photon, OSRM), Belo Horizonte City Hall business registry (CC-BY),
Overture Places, UFMG BH-Pools and BH-WaterTanks (images © Google Earth) for training the detectors,
InfoDengue, Open-Meteo (ERA5), NOAA Oceanic Niño Index and Brazil's Ministry of Health.

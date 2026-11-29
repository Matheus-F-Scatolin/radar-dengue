# AGENTS.md

Notes for coding agents working in this repository. Read these first, in order:
1. `README.md`: what Radar Dengue is and its status.
2. `docs/narrative.md`: the story, the why-now and its sources, and what the product may and may not claim.
3. `docs/decisions.md`: why things are the way they are (newest section last).

## What is here

Radar Dengue, an entry for Hack Brasil 2026 (track Saúde & bem-estar). A person shares a location; the product
scans 500 m around it for candidate *Aedes* breeding sites and reads area traits linked to dengue (surface heat,
low ground near streams). A health agent gets the same places as a walking route.

| Part | Where | Stack |
|---|---|---|
| Scanner (v2) | `scanner/` | Python 3.13: OpenCV, rasterio, pyproj, pysheds; RF-DETR detectors (`detector/`, PyTorch) |
| API, local backend for the demo | `api/` | Python standard library HTTP server; OSRM, Nominatim and Photon |
| App (the demo) | `demo/` | Plain HTML, CSS and one classic script, no build step |
| Landing page | `prototypes/7-tampa/` (chosen; the other folders are older openings) | Plain HTML and JS; three.js 0.170 from a CDN, no build step; needs an http server |
| Landing page as a film | `prototypes/7-tampa/filme.html` (plays in a browser), `record.cjs` renders `filme.mp4` | The page's `app.js` on a clock (`filme.js`); Playwright and ffmpeg for the render |
| Platform page (unofficial alternative to the landing page) | `prototypes/8-el-nino/` | Plain HTML, CSS and one classic script; reads data from `7-tampa/` and `demo/shared/`; needs an http server |
| Flood app (Radar Enchentes) | `enchentes/`, backend in `api/flood.py` | Plain HTML, CSS and one classic script; canvas map, no imagery; the route is computed in the browser; `example.js` is rebuilt by `api/flood.py --example` |
| Flood studies, three versions | `prototypes/10-enchentes/` | Plain HTML, CSS and classic scripts; `prep.py` builds `data.js` (terrain and routes of the example); version 01 calls Open-Meteo from the browser |
| Rio film, a Blender version of the mosquito's flight | `prototypes/11-rio/` | Blender 5.2 (EEVEE), one command: `python3 prototypes/11-rio/rio.py` (`world`, `film`, `still`, `preview`, `render`, `compose`). `sequence.py` is the film as data, `scene/` one module per part of the world, `shots/` one file per shot; `index.html` plays `rio.mp4` with the copy on top. Read `prototypes/11-rio/README.md` |
| Submission film | `video/` | C++/Objective-C++ host, Metal path tracer, Python audio and end card; outputs in `video/out/` (gitignored); the submission video is in the GitHub release `film-v1` |
| Evidence for the why-now | `research/el-nino/` | Python, matplotlib |
| Satellite research write-ups | `research/satellite/` | Markdown only |

Deploy: Cloud Run, one service for pages and API (`Dockerfile`, `deploy/README.md`).

This repo was split on 16 Nov 2026 from `dengue-alert` (github.com/Matheus-F-Scatolin/dengue-alert, private,
locally at `../dengue-alert`). That repo has the old BH data-story site and every analysis script and dataset.
When a write-up here names a file that does not exist here, it is there. Do not copy the BH data story back.

## Scanner

```bash
uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python scanner/scan.py LAT LON --radius 500      # [--no-context] [--no-s2] [--no-osm]
.venv/bin/python scanner/context.py LAT LON --radius 500   # heat and low ground only
```

- Outputs in `scanner/out/` (gitignored): `sites.json`, CSV, KML, `map.jpg`, `gallery.jpg`, `context.png`.
- Use `-I` when a script reads downloaded files.
- Details, test runs and limits: `scanner/README.md`.
- The detectors need `scanner/detector/requirements.txt` on top of the repo's requirements.

## API and demo

```bash
.venv/bin/python -I api/server.py                          # http://localhost:8765/ = landing page; app at /demo/
```

- The flood app runs on the same server at <http://localhost:8765/enchentes/>. `GET /flood` answers 202 while a place is
  being read (about a minute: DEM, HAND, one Overpass query) and caches the result in `api/cache/flood/`
  (terrain per 0.02 degree cell, so a nearby place is quick). Bump `V` in
  `api/flood.py` when the result changes. No risk score and no flood forecast: HAND shows where water collects. `?still=1` gives the
  settled frame for screenshots. Known limit: towers read as high ground (`docs/decisions.md`, 24 Nov 2026).

- `/` redirects to the landing page, <http://localhost:8765/prototypes/7-tampa/>; its buttons open the demo at
  `/demo/`. The platform page (`/prototypes/8-el-nino/`) is an unofficial second option. A plain static server shows the page, but the demo then has no API.

- Scans are cached in `api/cache/` (gitignored). Bump the data version when the scan output changes, so old
  cached scans run again.
- The exact spot a person shares never leaves the browser; the server sees a rounded point and logs no
  coordinates. Rules and endpoints: `api/README.md`.
- `demo/shared/` holds the bundled example, rebuilt by `api/build_example.py`. Its aerial image and crops are
  Esri pixels; they are committed so a fresh clone shows the example (owner, 23 Nov 2026). The film's map tiles in
  `video/assets/esri18/` are the second exception (owner, 29 Nov 2026). No other Esri pixels go in git.
- The detector weights are not in git. `scanner/detector/get_weights.sh` downloads them from the GitHub release
  `detector-weights-v1`; without them a scan falls back to the colour pipeline.

**Esri World Imagery.**
- Do not bulk-download it; the terms forbid it. A single small scan that fetches a few tiles is fine.
- Tiles are cached in `scanner/cache/` (gitignored, never committed or published). The exceptions are the
  bundled example's aerial image and crops in `demo/shared/` and the film's 150 tiles in `video/assets/esri18/`.
- Never use Google tiles. The one exception is the UFMG BH-Pools/BH-WaterTanks dataset (Google Earth exports),
  allowed for training and the demo with credit; its images stay out of git (`docs/decisions.md`).
- A product needs a licensed imagery source; Esri is for the prototype.

**Imagery for other cities.** Use only openly licensed municipal orthophotos (GeoSampa, IPP Rio). Record the
licence, throttle requests, cap them at about 3,000 per city.
- A live scan inside São Paulo or Rio reads these orthophotos instead of Esri (`ORTHO` in `scanner/scan.py`,
  `RADAR_IMAGERY=esri` to turn off). Never add a request per detected place during a scan: GeoSampa blocks
  after a few hundred requests in a few minutes (`docs/decisions.md`, 23 Nov 2026).

**Open rasters.** Landsat, Sentinel-2, Copernicus DEM and ESA WorldCover come from Planetary Computer STAC with
an anonymous SAS token (see `scanner/context.py`).

**Known pysheds quirks.** pysheds 0.5 calls the removed `numpy.in1d` (shimmed in `context.py`). Keep the
accumulation output as a `Raster` when passing it to `compute_hand`.

## Claims and copy

- UI copy is in Brazilian Portuguese (owner, 19 Nov 2026). Code, comments, docs and findings stay in English.
- A detected object is "a place to check", never "a focus". Most breeding sites are invisible from above: never
  claim that no visible sites means no risk, but the demo UI carries no caveat notes (owner, 17 Nov 2026). One exception: a
  full-screen notice when a spot has no zoom-19 imagery (owner, 27 Nov 2026).
- No risk percentages or forecasts: no validated model supports them (`research/satellite/`,
  `research/el-nino/what-if-2027/`).
- Health guidance is only the Health Ministry's text, quoted verbatim with a link (`docs/narrative.md`).
- Every number on a page names its source. Keep the El Niño caveat next to the El Niño numbers.
- Colours carry meaning when used for data (heat orange, water teal in the old site; see `docs/narrative.md`).

## Research

- `research/el-nino/build.py` rebuilds the season table and chart. `rain-heat-lag/analysis.py` downloads
  InfoDengue and Open-Meteo into `raw/` (gitignored).
- Statistics convention for new area-level tests: `research/satellite/README.md`.
- Charts: Matplotlib PNG, no top or right spines. Look at a chart for overlapping text before calling it done.
- A null is a result. Say how many tests were run.

## Working rules

- The owner writes in Portuguese. Answer in Brazilian Portuguese; keep code, docs and findings in English.
- Commit only when asked, and never push without being asked.
- Commit messages end with the co-author line used in the history.
- Keep personal data out of files and requests: names from data portals, emails, tokens, and any location a
  user shares.
- The GitHub repo is private by the owner's decision. Do not change its visibility. (The hackathon needs it
  public by 30 Nov 2026, 23:59 Brasília; that is the owner's call.)
- When several independent heavy units can run in parallel (cities, hypothesis sets), one subagent per unit is
  fine. Each writes only in its own folder; do the join step afterwards in one place.

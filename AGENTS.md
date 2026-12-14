# AGENTS.md

Notes for coding agents working in this repository. Read these first, in order:
1. `README.md`: what Radar Dengue is, in short (written for the jury; in English since 14 Dec 2026).
2. `docs/narrative.md`: the story, the why-now and its sources, and what the product may and may not claim.
3. `docs/decisions.md`: why things are the way they are (newest section last).

## What is here

Radar Dengue, an entry for Hack Brasil 2026 (track Saúde & bem-estar). A person shares a location; the product
scans 500 m around it for candidate *Aedes* breeding sites and reads area traits linked to dengue (surface heat,
low ground near streams). A health agent gets the same places as a walking route.

| Part | Where | Stack |
|---|---|---|
| Scanner (v2) | `scanner/` | Python 3.13: OpenCV, rasterio, pyproj, pysheds; RF-DETR detectors (`detector/`, PyTorch) |
| API, local backend for the demo | `api/` | Python standard library HTTP server; Google Maps with a key, else OSM (Nominatim, Photon); Overpass, OSRM |
| App (the demo) | `demo/` | Plain HTML, CSS and one classic script, no build step |
| Landing page | `landing/` | Plain HTML and JS; three.js 0.170 from a CDN, no build step; needs an http server |
| Submission film | `video/` | C++/Objective-C++ host, Metal path tracer, Python audio and end card; outputs in `video/out/` (gitignored); the submission video is in the GitHub release `film-v1` |
| Evidence for the why-now | `research/el-nino/` | Python, matplotlib |
| Satellite research write-ups | `research/satellite/` | Markdown only |

Deploy, since 14 Dec 2026: a static copy on Vercel's free Hobby plan at <https://radar-dengue.vercel.app/>, the
landing page and the demo with only the bundled example (`window.RADAR_STATIC`; `deploy/vercel/build.sh`, then
`(cd dist && npx vercel deploy --prod --yes)`). Every Google Cloud resource was deleted and the project's billing
unlinked (owner, 14 Dec 2026). The old setup, to bring it back: Cloud Run, one service for pages and API
(`Dockerfile`, `deploy/README.md`), with Firebase Hosting in front at radardengue.web.app, which cut requests at
60 s, so long work answers `202` and the page polls.

Some research write-ups name analysis scripts and datasets that are not in this repository; `research/README.md`
says which.

## Scanner

```bash
uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python scanner/scan.py LAT LON --radius 500      # [--no-context] [--no-s2] [--no-osm]
.venv/bin/python scanner/context.py LAT LON --radius 500   # heat and low ground only
```

- Outputs in `scanner/out/` (gitignored): `sites.json`, CSV, KML, `map.jpg`, `gallery.jpg`, `context.png`.
- Use `-I` when a script reads downloaded files.
- Details, test runs and limits: `scanner/README.md`.
- The detectors need `scanner/detector/requirements.txt` on top of the repo's requirements; training needs
  `scanner/detector/requirements-train.txt`. `scanner/places.py build` needs `scanner/places/requirements-build.txt`.

## API and demo

```bash
.venv/bin/python -I api/server.py                          # http://localhost:8765/ = landing page; app at /demo/
```

- Tests: `.venv/bin/python -m unittest discover -s tests -t .` (stdlib unittest, no network, no keys or weights);
  CI (`.github/workflows/ci.yml`) runs them with `requirements.txt` only. Each test file stays independent.
- `/` serves the landing page (also at <http://localhost:8765/landing/>, which declares `/` canonical); its
  buttons open the demo at `/demo/`. `/robots.txt`, `/sitemap.xml`, `/llms.txt` and the 404 page live in
  `site/`. A plain static server shows the page, but the demo then has no API.

- Scans are cached in `api/cache/` (gitignored). Bump the data version when the scan output changes, so old
  cached scans run again.
- Google Maps: with `GOOGLE_MAPS_API_KEY` (`~/.config/radar-dengue/.env`, outside the repo, or `RADAR_ENV_FILE`; on Cloud Run the secret
  `google-maps-api-key`) the street map, place names, address search, addresses and search as you type come from
  Google, each falling back to OpenStreetMap. The key is in project `radar-dengue-515913`, restricted to Map Tiles,
  Geocoding and Places. Listed places, health units and the walking route stay on Overpass and OSRM
  (`docs/decisions.md`, 30 Nov 2026).
- The exact spot a person shares never leaves the browser; the server sees a rounded point and logs no
  coordinates. Rules and endpoints: `api/README.md`.
- `demo/shared/` holds the bundled example, rebuilt by `api/build_example.py`. Its aerial image and crops are
  Esri pixels; they are committed so a fresh clone shows the example (owner, 23 Nov 2026). The film's map tiles in
  `video/assets/esri18/` are the second exception and the README's `docs/img/radar.gif`, the demo's start screen
  rendered in a loop, is the third (owner, 29 Nov 2026). No other Esri pixels go in git.
- The detector weights are not in git. `scanner/detector/get_weights.sh` downloads them from the GitHub release
  `detector-weights-v1`; without them a scan falls back to the colour pipeline.

**Esri World Imagery.**
- Do not bulk-download it; the terms forbid it. A single small scan that fetches a few tiles is fine.
- Tiles are cached in `scanner/cache/` (gitignored, never committed or published). The exceptions are the
  bundled example's aerial image and crops in `demo/shared/`, the film's 150 tiles in `video/assets/esri18/` and
  `docs/img/radar.gif`.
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

- UI copy is written in Brazilian Portuguese (owner, 19 Nov 2026). `README.md` is short and written for the jury
  (owner, 29 Nov 2026), in English since 14 Dec 2026 (owner). Code, comments, docs and findings are in English;
  run details go here. The film in `video/` stays in Portuguese.
- The landing page and the demo open in English, with a PT · EN switch (owner, 14 Dec 2026). Portuguese stays
  the source in the markup and scripts: `demo/lang.js` swaps markup by exact match against `landing/en.js` and `demo/en.js`, and scripts use
  `T('pt', 'en')` or `tr()`. Editing Portuguese markup means editing its key in `en.js` too, or that text stays in
  Portuguese (`RadarLang.missing()` in the console lists it). The Health Ministry quotes stay in Portuguese.
- A detected object is "a place to check", never "a focus". Most breeding sites are invisible from above: never
  claim that no visible sites means no risk, but the demo UI carries no caveat notes (owner, 17 Nov 2026). The
  exceptions, all full-screen notices: when a spot has no zoom-19 imagery (owner, 27 Nov 2026); on a phone after the
  page crashed, instead of resuming the scan (owner, 30 Nov 2026); and when the browser refuses the location,
  saying where to turn it on (owner, 30 Nov 2026; `docs/decisions.md`). The phone notice before the demo that
  recommended a computer was removed (owner, 12 Dec 2026).
- No risk percentages or forecasts: no validated model supports them (`research/satellite/`,
  `research/el-nino/what-if-2027/`).
- Health guidance is only the Health Ministry's text, quoted verbatim with a link (`docs/narrative.md`).
- Every number on a page names its source. Keep the El Niño caveat next to the El Niño numbers, except in
  `README.md`, which carries no caveat notes (owner, 29 Nov 2026), and on the landing page, whose El Niño card
  dropped it (owner, 30 Nov 2026).
- Colours carry meaning when used for data (heat orange, water teal; see `docs/narrative.md`).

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
- The GitHub repo is public since 30 Nov 2026 (owner), as the Hack Brasil rules require. It must stay public
  until at least 15 Dec 2026. Do not change its visibility.
- When several independent heavy units can run in parallel (cities, hypothesis sets), one subagent per unit is
  fine. Each writes only in its own folder; do the join step afterwards in one place.

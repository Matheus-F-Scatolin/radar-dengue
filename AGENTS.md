# AGENTS.md

Notes for coding agents working in this repository. Read these first, in order:
1. `README.md`: what Radar Dengue is and its status.
2. `docs/narrative.md`: the story, the why-now and its sources, and what the product may and may not claim.
3. `docs/decisions.md`: why things are the way they are (newest section last).

## What is here

Radar Dengue, an entry for Hack Brasil 2026 (track Saúde & bem-estar). A person shares a location; the product
scans 500 m around it for candidate *Aedes* breeding sites and reads area traits linked to dengue (surface heat,
low ground near streams).

| Part | Where | Stack |
|---|---|---|
| Scanner | `scanner/` | Python 3.13: OpenCV, rasterio, pyproj, pysheds |
| Evidence for the why-now | `research/el-nino/` | Python, matplotlib |
| Satellite research write-ups | `research/satellite/` | Markdown only |
| Landing page and app | not started | to be decided |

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

**Esri World Imagery.**
- Do not bulk-download it; the terms forbid it. A single small scan that fetches a few tiles is fine.
- Tiles are cached in `scanner/cache/` (gitignored, never committed or published).
- Never use Google tiles.
- A product needs a licensed imagery source; Esri is for the prototype.

**Imagery for other cities.** Use only openly licensed municipal orthophotos (GeoSampa, IPP Rio). Record the
licence, throttle requests, cap them at about 3,000 per city.

**Open rasters.** Landsat, Sentinel-2, Copernicus DEM and ESA WorldCover come from Planetary Computer STAC with
an anonymous SAS token (see `scanner/context.py`).

**Known pysheds quirks.** pysheds 0.5 calls the removed `numpy.in1d` (shimmed in `context.py`). Keep the
accumulation output as a `Raster` when passing it to `compute_hand`.

## Claims and copy

- UI copy is in English.
- A detected object is "a place to check", never "a focus". Most breeding sites are invisible from above: never
  claim that no visible sites means no risk, but the demo UI carries no caveat notes (owner, 17 Nov 2026).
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

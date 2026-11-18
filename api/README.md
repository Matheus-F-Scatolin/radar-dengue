# api: local backend for the demo

A small local server that lets the demo (`demo/`) scan any point in Brazil, not only the bundled
Venda Nova example. It imports `scanner/scan.py` and `scanner/context.py` and calls them as they are.

## Run

```bash
.venv/bin/python -I api/server.py            # --port 8765 by default
```

Open <http://localhost:8765/>. The server also serves `demo/`, so nothing else needs to run.
It loads the pool and water-tank detectors at start-up (about 5 s, log line "detector models loaded"),
so the first scan does not pay for it.
Opening `demo/index.html` from disk still works: the example plays from `demo/shared/`, and any other
point is sent to `http://127.0.0.1:8765` (CORS is open for that case).

A new point takes about 2 minutes the first time (Esri tiles, detectors, Sentinel-2, OSM and business
registers, about 10 Landsat scenes). Measured on 17 Nov 2026: a fresh point in São Paulo took 108 s; the
Venda Nova example, 109 s. The aerial image shows after about 13 s, the places only when the whole scan ends.
The same point again is instant: results are cached in `api/cache/` (gitignored).

## The bundled example

`demo/shared/` (data.js, aerial.jpg, heat.png, low.png, crops/) is built by

```bash
.venv/bin/python -I api/build_example.py
```

It runs the same `build_scan` as the server for the fixed public example (-19.8165, -43.9555, 500 m), so
the example and a live scan have the same shape. It replaces `demo/prep.py`, which still builds the old
v1 shape.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/scan?lat=&lon=&radius=500` | `202` with `{status, stage, elapsed_s}` while the scan runs; `200` with the demo JSON when done; `502` once if it failed (the next call retries). |
| POST | `/route` | Body `{"start": [lat, lon], "stops": [[lat, lon], ...]}`. Returns the visiting order and each leg's path along streets. |
| GET | `/geocode?q=` | Address search, Brazil only. The demo calls it on Enter, never while typing. |
| GET | `/place?lat=&lon=` | Neighbourhood, city and state for a point. |
| GET | `/scans/<key>/<file>` | `aerial.jpg`, `heat.png`, `low.png` or `crops/<id>.jpg` of a finished scan. |
| GET | `/health` | `{"ok": true}`. |

The demo JSON has the same shape as `window.DEMO` in `demo/shared/data.js`, plus `key`, `route` and
`context.error`. `overlays.heat` or `overlays.low` is `null` when that layer could not be built.

Fields added for scanner v2 (`v: 2`):

| Field | What it holds |
|---|---|
| `v` | Data version. A cached scan with another version is deleted and scanned again. |
| `groups` | Count per map layer: `pool`, `tank` (`water_tank` and the colour rule's `tank`), `pond`, `tarp`, `strategic`. |
| `strategic_by_source` | Count of listed places per register: `osm`, `pbh-atividade-economica`, `overture`. |
| `credits` | `meta.credits` from the scanner, shown under the results. |
| `finder`, `detector` | How pools and tanks were found: trained detectors, or the colour rule (zoom 18, or a detector error). |
| `image.date_label`, `image.source` | Date and provider of the aerial image, e.g. "25 Dec 2025", "Esri World Imagery (Vantor)". |
| `sources` | `sentinel2_error`, `osm_error`, `places_error` when a source failed. |
| site `group` | The layer the site belongs to. |
| site `how`, `src` | How it was found and from what, e.g. "Spotted by a detector on the aerial image." and the image date. Listed places say "…, not seen from above." and name their register. |
| site `crop_m` | Side of the close-up in metres: 24 for water tanks, 40 otherwise. |

Tarps are off in scanner v2, so the tarp stage and layer appear only when a scan has tarps.

## Choices

- **Standard library HTTP server** (`ThreadingHTTPServer`), not FastAPI: no new dependency, and the
  demo needs only a handful of routes. One scan runs at a time; others wait in line.
- **Scanner call.** `scan(..., use_context=False)` with the v2 defaults (detectors on, tarps off) finds
  the places. Pools, tanks and ponds come from `sites`; tyre shops, car repair and scrap yards come from
  `strategic` (OSM points also appear in `sites`, so those are dropped there). `context()` runs once on its own
  so the server gets the heat and low-ground arrays for the map overlays without a second Landsat fetch.
  The aerial image and the close-ups are cut from the same cached Esri tiles the scan just fetched.
- **Walking route: OSRM, foot profile, on the FOSSGIS public server**
  (`routing.openstreetmap.de/routed-foot`). The `trip` service picks the order (round trip from your
  start, last leg back dropped); leg paths come from the route steps. Over 100 stops, or if `trip`
  fails, the server orders the stops by nearest neighbour plus 2-opt and asks `route` for the paths.
  If OSRM does not answer at all, the demo keeps its own straight-line order and says
  "in a straight line". Requests are spaced 1 s apart. A product would need its own OSRM instance.
- **Place names and address search: Nominatim** (openstreetmap.org), 1 request per second, search
  on Enter only (its usage policy rules out autocomplete), results cached in memory.
- **Map picking.** The picker shows Esri World Imagery tiles in the browser, like any web map, with the
  attribution on the map. Nothing is pre-fetched; a scan fetches only the tiles of its own square.

## Privacy

- The exact spot a person shares stays in the browser. The page sends the scanner a point rounded to
  3 decimals (about 110 m), and the server rounds again on arrival.
- That rounded point is what gets scanned, cached (`api/cache/<lat>_<lon>_580m/`) and sent to Nominatim
  and OSRM.
- The page asks for 580 m around the rounded point, so the 500 m circle around the exact spot (at most
  ~78 m away) is always inside the scan. It draws the circle and sweep on the exact spot and keeps only the
  places within 500 m of it; a page-made route still starts at the rounded point.
- The request log prints the path only, never the query string. The job log prints no coordinates or
  cache keys (checked on 17 Nov 2026 after a live scan).
- The address someone types is sent to Nominatim to find it, and kept only in memory.

## Limits

- Esri World Imagery is for the prototype only (see `AGENTS.md`). Do not point this server at many
  areas in a row; it is one scan per request, on demand.
- Public OSRM and Nominatim servers are for light use. Do not load-test them.
- The heat and low-ground readings need a clear Landsat pass and the Copernicus DEM; when either is
  missing the demo hides that trait.

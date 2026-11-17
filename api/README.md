# api: local backend for the demo

A small local server that lets the demo (`demo/`) scan any point in Brazil, not only the bundled
Venda Nova example. It imports `scanner/scan.py` and `scanner/context.py` and calls them as they are.

## Run

```bash
.venv/bin/python -I api/server.py            # --port 8765 by default
```

Open <http://localhost:8765/>. The server also serves `demo/`, so nothing else needs to run.
Opening `demo/index.html` from disk still works: the example plays from `demo/shared/`, and any other
point is sent to `http://127.0.0.1:8765` (CORS is open for that case).

A new point takes 1 to 4 minutes the first time (Esri tiles, Sentinel-2, OSM, about 10 Landsat scenes).
The same point again is instant: results are cached in `api/cache/` (gitignored).

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/scan?lat=&lon=&radius=500` | `202` with `{status, stage, elapsed_s}` while the scan runs; `200` with the demo JSON when done; `502` once if it failed (the next call retries). |
| POST | `/route` | Body `{"start": [lat, lon], "stops": [[lat, lon], ...]}`. Returns the visiting order and each leg's path along streets. |
| GET | `/geocode?q=` | Address search, Brazil only. The demo calls it on Enter, never while typing. |
| GET | `/place?lat=&lon=` | Neighbourhood, city and state for a point. |
| GET | `/scans/<key>/<file>` | `aerial.jpg`, `heat.png`, `low.png` or `crops/<id>.jpg` of a finished scan. |
| GET | `/health` | `{"ok": true}`. |

The demo JSON has the same shape as `window.DEMO` in `demo/shared/data.js` (built by `demo/prep.py`),
plus `key`, `route`, `sources` (errors from Sentinel-2 or OSM, if any) and `context.error`.
`overlays.heat` or `overlays.low` is `null` when that layer could not be built.

## Choices

- **Standard library HTTP server** (`ThreadingHTTPServer`), not FastAPI: no new dependency, and the
  demo needs only a handful of routes. One scan runs at a time; others wait in line.
- **Scanner call.** `scan(..., use_context=False)` finds the places; `context()` runs once on its own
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
- That rounded point is what gets scanned, cached (`api/cache/<lat>_<lon>_500m/`) and sent to Nominatim
  and OSRM.
- The request log prints the path only, never the query string. The job log prints no coordinates or
  cache keys.
- The address someone types is sent to Nominatim to find it, and kept only in memory.

## Limits

- Esri World Imagery is for the prototype only (see `AGENTS.md`). Do not point this server at many
  areas in a row; it is one scan per request, on demand.
- Public OSRM and Nominatim servers are for light use. Do not load-test them.
- The heat and low-ground readings need a clear Landsat pass and the Copernicus DEM; when either is
  missing the demo hides that trait.

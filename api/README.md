# api: local backend for the demo

A small local server that lets the demo (`demo/`) scan any point in Brazil, not only the bundled
Venda Nova example. It imports `scanner/scan.py` and `scanner/context.py` and calls them as they are (`scan()` takes two
optional callbacks, `on_mosaic` and `on_sites`, that feed the live progress below).

## Run

```bash
.venv/bin/python -I api/server.py            # --port 8765 by default
```

Open <http://localhost:8765/>: it serves the landing page (also at <http://localhost:8765/landing/>; a
`<base href="/landing/">` keeps its relative URLs there), whose buttons open the demo on this server. The server
also serves `demo/` at `/demo/`, so nothing else needs to run. Old links to `/prototypes/7-tampa/` redirect to
`/landing/`. `/robots.txt`, `/sitemap.xml` and `/llms.txt` (for search engines and AI crawlers) come from `site/`,
and a missing page gets `site/404.html`, in Portuguese.
It loads the pool and water-tank detectors at start-up (about 5 s locally, about 30 s on a cold Cloud Run
instance; log line "detector models loaded"). A scan asked for meanwhile starts at once and waits for the
models only when its aerial image is ready for them.
Opening `demo/index.html` from disk still works: the example plays from `demo/shared/`, and any other
point is sent to `http://127.0.0.1:8765` (allowed only while the server listens on a loopback address, the default;
see "Abuse limits").

A new point takes under a minute the first time (Esri tiles, detectors, Sentinel-2, OSM and business
registers, about 10 Landsat scenes). These sources run at the same time, so the scan lasts about as long as
the slowest one, usually Overpass. Measured on 26 Nov 2026 with the scanner alone, Esri tiles already cached,
four points at 500 m: 36–55 s (the same points scanned one stage after another: 87–351 s, the slowest
waiting on an Overpass timeout). The aerial image shows as soon as the mosaic exists, and the places pop in as
each source finishes (see "Live progress").
The same point again is instant: results are cached in `api/cache/` (gitignored).

## The bundled example

`demo/shared/` (data.js, aerial.jpg, aerial-entry.jpg, heat.png, low.png, crops/; all committed) is built by

```bash
.venv/bin/python -I api/build_example.py
```

It runs the same `build_scan` as the server for the fixed public example (-19.8165, -43.9555, 500 m), so
the example and a live scan have the same shape. It replaced `demo/prep.py` (the old v1 shape), deleted on
12 Dec 2026.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/scan?lat=&lon=&radius=580[&fresh=1]` | `202` with the live progress below while the scan runs; `200` with the demo JSON when done; `502` once if it failed (the next call retries); `422` `{status: "refused", message}` for a point outside Brazil or at sea (checked with Nominatim before a new scan starts; if Nominatim does not answer, the scan runs). `radius` is 580 (what the page sends) or 500 (the default), else `400`. A new scan can get `429` `{status: "busy", message, retry_s}` with `Retry-After` (see "Abuse limits"). `fresh=1` ("Varrer de novo") scans a cached point again when a step of it failed or it is over an hour old; otherwise the cached answer comes back. |
| POST | `/route` | Body `{"start": [lat, lon], "stops": [[lat, lon], ...]}`. Returns the visiting order and each leg's path along streets. |
| GET | `/suggest?q=[&lat=&lon=&s=]` | Search as you type, Brazil only: streets, neighbourhoods, cities and named places (shops, malls, clinics). Up to 6 results `{lat, lon, main, sub, kind}` from Photon, or `{id, main, sub, kind}` from Google (no point until picked), `kind` one of `street`, `area`, `place`, `address`. `lat`/`lon` only rank nearby results first and are rounded to 1 decimal. `s` is the page's session token for Google. |
| GET | `/pick?id=[&s=]` | `{lat, lon}` of one Google result from `/suggest`, with the same session token. `404` without a Google key. |
| GET | `/geocode?q=` | Address search, Brazil only. The demo's fallback, on Enter only, when `/suggest` fails. |
| GET | `/place?lat=&lon=` | Neighbourhood, city and state for a point, plus `where`: `br` (a place in Brazil), `abroad` or `sea` (Nominatim names no town or district, as for open water). The demo warns and blocks the scan on the confirm screen for `abroad` and `sea`. |
| GET | `/scans/<key>/<file>` | `aerial.jpg` (4096 px), `aerial-2k.jpg` (2048 px, for phones), `heat.png`, `low.png` or `crops/<id>.jpg` of a finished scan. |
| GET | `/care?lat=&lon=` | Health units within 3 km of the point (rounded like a scan): hospitals, UPAs, emergency rooms and basic health units from OpenStreetMap, nearest first, up to 20: `{units: [{name, kind, lat, lon, public, emergency}], radius_m, source}`. `kind` is one of `upa`, `ps`, `ubs`, `hospital`. Cached in `api/cache/care/`. Private clinics and unnamed places are left out. When overpass-api.de fails or times out, the mirrors in `CARE_MIRRORS` are tried once each (2 min budget); `502` only when all fail. The lookup runs in a background thread: while it runs the answer is `202 {status: "pending"}` and the page asks again every 3 s, so no request waits on Overpass (Firebase Hosting, in front of the service, cuts requests at 60 s). A failure is reported once with `502`; the next request starts a fresh lookup. |
| GET | `/health` | `{ok: true, google, client, xff, commit, detector}`: `detector` says how pools and water tanks are found: `rf-detr` (models loaded here), `loading` (start-up warm-up), `not-loaded` (the first scan loads them), `colour-fallback` (weights missing or failed: the colour rule), `modal` (the GPU on Modal, this process as fallback). Also whether a Google key is set, which rule picked the client for the limits (`socket`, `direct`, `cdn`, `pinned`) and how many `X-Forwarded-For` entries the request had. Never an address. |

The demo JSON has the same shape as `window.DEMO` in `demo/shared/data.js`, plus `key`, `route` and
`context.error`. `overlays.heat` or `overlays.low` is `null` when that layer could not be built.

Fields added for scanner v2 (`v: 2`):

| Field | What it holds |
|---|---|
| `v` | Data version. A cached scan with another version is deleted and scanned again. |
| `groups` | Count per map layer: `pool`, `tank` (`water_tank` and the colour rule's `tank`), `pond`, `tarp`, `strategic`. |
| `strategic_by_source` | Count of listed places per register: `osm`, `pbh-atividade-economica`, `overture`. |
| `credits` | `meta.credits` from the scanner, shown under the results. |
| `finder`, `detector` | How pools and tanks were found: trained detectors, or the colour rule (zoom below 19, or a detector error). `detector.reason` says why the colour rule ran: "no detector at this zoom", "detector off", "detector not loaded"; empty when the detectors ran. |
| `image.date_label`, `image.source` | Date and provider of the aerial image, e.g. "25 dez 2025", "Esri World Imagery (Vantor)". |
| `sources` | `sentinel2_error`, `osm_error`, `places_error` when a source failed; `sentinel2_note` when Sentinel-2 answered but had no clear scene in its window (the demo says "Sem passagem limpa", not that none were found). |
| site `group` | The layer the site belongs to. |
| site `how`, `src` | How it was found and from what, e.g. "Visto por um detector na imagem aérea." and the image date. Listed places say where they are listed ("Mapeado no OpenStreetMap") and name their register. All copy the server sends is in Brazilian Portuguese (data version 5). |
| site `crop_m` | Side of the close-up in metres: 24 for water tanks, 40 otherwise. |

Tarps are off in scanner v2, also when the colour rule stands in for the detectors (data version 4), so the
tarp stage and layer appear only when a scan has tarps.

## Live progress

While a scan runs, `GET /scan` answers `202` with:

| Field | What it holds |
|---|---|
| `status`, `stage`, `elapsed_s`, `stage_s`, `key` | Job state (`queued` while another scan runs, then `running`), the current stage key (`image`, `pool`, `pond`, `osm`, `heat`, `low`, `build`), seconds since it started and since the stage started, the cache key. A stage moves on when the scanner finishes a batch (`image` → `pond`, `sentinel-2` → `osm`, `places` → `heat`), not on log text. |
| `ahead` | Only while `queued`: how many scans started or queued before this one. |
| `image` | `null` until the mosaic exists, then `{src: "aerial.jpg", side_m, px, zoom}`. `zoom` is the Esri zoom the scan got (19, or 18 to 16 where Esri's tilemap has nothing sharper); the demo warns at once below 19, since the detectors do not run there. `aerial.jpg` is already written and can be fetched from `/scans/<key>/aerial.jpg`; it is the same square the final JSON uses. |
| `sites` | Places found so far, each `{kind, group, priority, lat, lon, x, y, batch}`. `x`, `y` and `group` are computed as in the final JSON, so a pin sits at the same spot before and after. `batch` is the 1-based index into `batches`. Only places within the scan radius (the final list's filter). |
| `batches` | One `{source, n}` per finished piece, in the order they ended: `places` (register points; without the ones OSM has when OSM was back first), `osm`, `detector` (one per detector run: pools, then water tanks), `image` (what the detector batches did not carry: tarps if on, or the colour pipeline's pools without the detector), `sentinel-2` (ponds). Each is sent as soon as it ends, so the order varies: the registers are local and end first, Overpass can take a minute, the detectors take about two minutes on Cloud Run's CPU. Batches that end before the aerial mosaic are added when it arrives. A source that fails sends no batch. |

The final list can still differ a little: it is the same places, sorted and given ids, less any register point
that OSM also has within 40 m when Overpass answered after the registers. The demo matches
partial and final pins by kind, lat and lon (6 decimals), keeps the pins it already showed, and fades out
any the final list does not have. Partial sites are never logged.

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
- **Search as you type: Google Places Autocomplete (New) with a key, Photon without one.** Google's results
  carry a place id and no point; picking one asks `/pick` (Place Details, `location` field only). The page
  makes a random session token per search and sends it with every request and the pick, so Google bills the
  typing as one session and charges for the pick (Place Details Essentials) only. If Google fails, the
  server answers from Photon instead, whose results carry their point.
- **Photon** (komoot's public server, `photon.komoot.io`, OpenStreetMap data, free, no
  key). Built for autocomplete, unlike Nominatim, whose policy rules it out. The page waits 250 ms after the
  last key and cancels stale requests; the server spaces requests 0.25 s apart, caches them in memory, keeps
  Brazil only, drops bus stops and parking entrances, and merges the segments of one long avenue. It finds
  places by name only when they are on OpenStreetMap: malls, hospitals, clinics and markets yes, many small
  shops no. Ranking is national until a spot is chosen; then the last scanned area (1 decimal) goes first.
  Names come in the local language (`lang=default`). A product would run its own Photon (also free).
- **Place names and the fallback search: Nominatim** (openstreetmap.org), 1 request per second, results
  cached in memory. Requests ask for Portuguese names ("Centro", not "Centre").
- **Imagery.** A point inside São Paulo or Rio is scanned on the city's open orthophoto (GeoSampa 2020, IPP
  Mosaico 2024) instead of Esri; `RADAR_IMAGERY=esri` turns that off, and a scan falls back to Esri when the
  city's server does not answer. The scan asks the city for about 25 pictures and caches them in
  `scanner/cache/<source>19/`; the aerial image (4096 px), the close-ups (`crops/`, 720 px) and the detail tiles
  (`GET /tiles/<source>/20/<x>/<y>.jpg`, shown when the map is zoomed in) are all cut from those files.
  GeoSampa stops answering after a few hundred requests in a few minutes (seen 23 Nov 2026), so nothing asks
  it per place. It returns about 40 cm of detail whatever is asked; Rio returns 15 cm.
- **Street map.** The picker opens on the OpenStreetMap standard tiles, with a button for the aerial image;
  street names over the image are Esri's `Reference/World_Transportation` tiles. Both URLs are constants at
  the top of `demo/app.js`. The OSM tile servers are for light use: a product needs its own or a paid provider.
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
- With `RADAR_MODAL_APP` set, the detectors run on Modal: the scan sends the Esri tiles of the scan area, the
  rounded point and the radius. The container decodes the tiles in memory and writes nothing to disk. Modal
  holds a call's inputs and result on its side for a while after the call; how long was not checked.
- What someone types in the search box is sent to Google with a key, else Photon (or Nominatim on the
  fallback), to find it, and kept
  only in memory. Only queries of 3 or more characters are sent.

## Abuse limits

The service is public, has one instance and calls services that bill per request (the Google key) or are for
light use. The limits live in memory (`api/server.py`, "abuse limits"), are never written anywhere and log no
address.

- **Scans.** A new scan (not a poll of a running one, not a cached answer) is refused with `429` when 3 are
  already queued or running, after 10 new scans from one client in 10 minutes, or after 30 in all in 10 minutes
  (token buckets: a burst, then a steady refill). The page shows the message on the scan screen.
- **Search, places and map tiles.** `/suggest`, `/pick`, `/geocode`, `/place`, `/context` and `/address`: 120 at
  once then 2 a second per client, 600 a minute in all. `/gmap/`: 600 then 10 a second per client, 1,500 a minute
  in all. The page waits 250 ms after the last key before it asks `/suggest`, so typing stays far below. `q` is at
  most 200 characters (`400` above).
- **Health units and routes.** A new `/care` lookup (not a cached answer, not a poll of a running one) is refused
  with `429` when 8 are already running, after 20 from one client in a minute, or after 120 in all in a minute.
  `POST /route` counts only when the route is not cached yet: 30 a minute per client, 200 in all. Its start and
  stops must be finite `[lat, lon]` pairs in range (`400` otherwise).
- **Origins.** `Access-Control-Allow-Origin` echoes only the public site, its `firebaseapp.com` twin, the run.app
  address, `localhost:8765`, `127.0.0.1:8765`, a page on the request's own host, and the origins in
  `RADAR_ORIGINS` (comma-separated). The costly endpoints (the ones above, `/scan`, `/care`, `POST /route`) answer
  `403` to a browser request from another site (`Sec-Fetch-Site: cross-site` or an `Origin` not allowed). Requests
  with neither header (curl, scripts) pass and meet the per-client limits.
- **Who a client is.** Only the `X-Forwarded-For` entries the platform appends count: the rightmost on a direct
  request to run.app, the one left of Firebase Hosting's CDN hop through the public address (the CDN is recognised by
  Fastly's and Google's front-end ranges; only then may `Fastly-Client-IP` supply the value). The CDN branch is taken
  on the rightmost entry alone, so a direct caller who sends a forged `Fastly-Client-IP` or `X-Forwarded-For` is
  still keyed on its real hop; the limits in all are what no header changes. `RADAR_CLIENT_HOPS=k` pins the client to the entry
  k places left of the rightmost. IPv6 clients count per /64. People behind one address (an office, a venue's
  Wi-Fi) share its per-client limits.

## Limits

- Esri World Imagery is for the prototype only (see `AGENTS.md`). Do not point this server at many
  areas in a row; it is one scan per request, on demand.
- Public OSRM, Nominatim and Photon servers are for light use. Do not load-test them.
- The heat and low-ground readings need a clear Landsat pass and the Copernicus DEM; when either is
  missing the demo hides that trait.

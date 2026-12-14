# Decisions

Log of choices made while building. Newest section last.

## Starting point (16 Nov 2026)

- **The idea.** Radar Dengue is a tool: share your location and see the possible breeding sites and area risk
  traits within 500 m.
- **Name:** Radar Dengue (`radar-dengue`), chosen by the owner.
- **What it started from** (the owner's earlier work on dengue in Belo Horizonte):
  - `scanner/`: `scan.py` and `context.py` from `analyses/foci-scan/`, with paths and the User-Agent updated.
    The Esri tile cache was copied locally (gitignored), so BH scans reuse tiles instead of downloading again.
  - `research/el-nino/`: the El Niño and dengue analysis (old analyses A and E), plus a new `build.py` that
    makes the season table and chart. This is the evidence for the why-now.
  - `research/satellite/`: the write-ups of the satellite studies (detector, foci vs cases, hotspot
    hypotheses, trees and streams, other cities), without scripts or data.
  - `docs/narrative.md`: the why-now (El Niño, Health Ministry projection and sources), the Ministry's
    verbatim guidance, the principles, and what the scan can and cannot claim.
- **Not included:** the scripts and data of the satellite studies. A write-up that names a file that is not here
  refers to that earlier work.
- **Landing page:** starts from zero. Only principles and a palette idea are described in `docs/narrative.md`.
- **Repository:** private for now, by the owner's decision. The Hack Brasil 2026 rules ask for a new public
  GitHub repository, so it has to be made public before 30 Nov 2026, 23:59 Brasília. That is the owner's call.

## Demo screen directions (17 Nov 2026)

- **Three clickable prototypes** in `demo/`, all on the real Venda Nova scan, resident and health-agent modes:
  A Radar (map first, sweep reveal), B Triage (one card per place), C Block report (forecast-style report).
  Shared material is built by `demo/prep.py`; the Esri aerial and crops stay out of git.
- **Owner's preference:** the opening screen of A and the usability of B. C was not picked.
- **To fix in the real demo** (owner's notes):
  - Moving the pin in A snaps it back to the original point; the chosen spot must be kept.
  - Only Belo Horizonte can be chosen; any point must work (needs the backend scan).
  - The agent's route orders stops by straight-line distance; it must follow the streets.
- **UX drafts carry no caveat copy** (owner, 17 Nov 2026): no disclaimers or "what the satellite can't see"
  notes for now. The owner will decide the minimum later in a separate review.

Chosen (17 Nov 2026): one demo, in `demo/`. It keeps A's opening (dark radar screen with the resident or health-agent choice) and A's black fade outside the 500 m circle, and B's scan strip, result, card deck and agent worklist. Directions A, B and C were removed. The "Use my location" button on each landing prototype opens `demo/index.html?start=locate`, which starts on "Finding you…"; `?start=example` and `&as=agent` also work.

## Detector eval set and water tanks (17 Nov 2026)

- **Eval set** in `scanner/eval/`: 5 cities (BH on cached Esri tiles; SP, Rio, Recife, DF on open municipal
  orthophotos), 19 neighbourhoods, 704 detector candidates and 600 random tiles, labelled by Claude Opus 5.5
  (silver labels, not yet audited; `scanner/eval_review/` is the audit page). Findings in
  `scanner/eval/README.md`: the colour rule's precision is 90–96% in rich pool areas and 0–62% elsewhere,
  `POOL_B_R = 80` does not transfer between sources, and the detector finds no water tanks.
- **Crop classifier** in `scanner/classifier/`: RemoteCLIP embeddings + logistic regression, leave-one-city-out,
  beats the colour rule on 4 of 5 cities; does not transfer to Recife (2015, 0.5 m imagery).
- **UFMG BH-Pools / BH-WaterTanks: in our training and eval data, and allowed in the demo** (owner,
  17 Nov 2026; earlier the same day it was research only). Its pixels are Google Earth exports and the dataset
  states no licence; the owner accepts this for a non-profit hackathon entry. It lives in
  `scanner/eval/bh_ufmg/` with `source` = `ufmg-google-earth`, is reported apart from the cities, and every
  model or metric that uses it is also reported without it. Images and crops stay out of git (the repo goes
  public); credit "Imagery © Google Earth" and the UFMG dataset wherever its pixels or models trained on it
  are shown.
- **No "open tank" claim**: no tank lid could be judged in 600 tiles at ~0.28 m/px.

## Scanner v2 and demo copy (17 Nov 2026)

- **Pools and water tanks come from the trained RF-DETR detectors** (`scanner/detector/`); the colour rule is the
  fallback. Tarps are off by default (mostly noise). Strategic points come from `scanner/places.py` (PBH business
  register in BH, Overture Places elsewhere, OSM for land use).
- **No caveat notes in the demo UI** (owner, 17 Nov 2026): the notes "most breeding sites are invisible from
  above" and "the image cannot show whether a tank is open" were removed. Still not claimed: that no visible
  sites means no risk, or that a tank is open (the label is "Water tank"). Credits and the imagery date stay,
  since the licences (PBH CC-BY, Overture, Google Earth/UFMG) require attribution.

## Land-use points checked on imagery (17 Nov 2026)

Tests in `scanner/places/landuse_test/` (cemeteries, construction, dumps; BH, SP and Rio on municipal orthophotos
and cached Esri tiles). What changed in `scan.osm_points()` and `places.py`:

- **Cemeteries: OSM only.** OSM found 64 of 66 official cemeteries. Register points (PBH, Overture) are where a
  funeral company is registered: in BH 1 of 7 sat on a cemetery. `places.SKIP_KINDS` drops them. Cemetery
  elements whose boxes touch (within 20 m) become one point, the largest; adjacent cemeteries such as
  Consolação and Bosque da Esperança in BH become one point too.
- **Building sites: last OSM edit within 5 years, no past `opening_date`.** Only 9 of 45 tagged sites were still
  active, and age was the best predictor (<2 y 5/12, 2–5 y 3/13, >5 y 1/20). Sites marked abandoned or stalled
  are kept. The card reads "Possible building site (mapped <year>)", or "Stalled …". Brownfields are kept as
  they are (11 of 17 still vacant). A better source is Receita's CNO; not added.
- **Waste: relabelled.** Of 15 `landuse=landfill` only 2 were active landfills, so the label is "Mapped waste
  site", not "Dump or landfill". Ones whose tags or name say they are closed are dropped; OSM has no closed tag,
  so most closed mounds still show. Recycling centres and transfer stations are "Recycling or waste depot"
  (20 of 33 had material outdoors); Rio's cleaning-company garages cannot be told apart by tags and stay.
- **Irregular dumps are not covered.** OSM has 11 of São Paulo's 1,499 recurring dump points. The best open
  source is GeoSampa `ponto_revitalizado` (2021, attribution required, licence not stated); not added.

## Eval labels kept after the human audit (17 Nov 2026)

The owner audited 67 of 305 sampled candidates on `scanner/eval_review/`: 96% agreement with the silver labels
(55 of 57 scored, 95% CI 88–99%), pools 29/30, tarps 1/2. The owner kept the silver labels unchanged and stopped
the audit. Tiles (0 audited) and water tanks (2 audited) rest on the silver labels alone; say so when quoting
them. UFMG rows are left out of the audit: they carry UFMG's own human labels and no coordinates.

## Radar on your spot, live pins, area cards, shadow ponds (18 Nov 2026)

- **Radar centred on the exact spot.** The circle, sweep and fade mask sat on the rounded scan centre, up to
  ~78 m from the dot. The page now asks for 580 m around the rounded point, draws the 500 m circle on the exact
  spot and keeps the places within 500 m of it. The exact spot still never leaves the page (`api/README.md`).
- **Live pins.** `scan()` reports each source when it is final (image, Sentinel-2, OSM, places) and the
  aerial as soon as the mosaic exists; the 202 progress body carries them and the page pops each pin as it
  arrives. In a cold test the 148 partial sites matched the final 148 at 0 m.
- **Heat card only coloured when hotter.** The map layer shows only patches hotter than the built ground
  around, so a cooler area showed orange patches next to a "Cooler ground" card. Now cooler or average areas
  get a neutral card and no Heat layer. Low ground reads as the nearest plain fraction ("about 2 in 3"), not
  "1 in round(100/share)", which said "1 in 2" for 64%.
- **Low ground in São Paulo is real, not a surface-model artefact** (`research/satellite/low-ground-dsm/`). On
  FABDEM (buildings removed) the Vila Olímpia share rises from 72% to 84%. It looks high because SP and Rio are
  flatter than BH: SP distritos p50 34%, Rio p50 51%, BH p80 22%. Copernicus GLO-30 is kept (free licence;
  FABDEM is non-commercial). The card shows no high/low label, so nothing changed in the app.
- **Shadow ponds** (`scanner/ponds_test/`). The Sentinel-2 indices were taken on raw L2A numbers, which carry
  +1000 since baseline 04.00, so the index thresholds were too strict and dark lakes passed only through SCL 6,
  the class that also takes in building shadows. Now: indices on reflectance, SCL 6 out of the scene mask, and
  a pond must be dark in NIR (B08 < 0.15) and water in ≥25% of one-per-month clear scenes of the last year.
  End to end on 122 labelled candidates: 12 of 16 ponds kept, 0 of 62 shadows, 0 of 30 other. Thresholds were
  set on the same rows, by one labeller, with 7 lakes; 21 filters were tried per rule. Scans with a pond
  candidate take ~40 s longer.

## Search as you type, layers off when choosing a spot (19 Nov 2026)

- **Search as you type with Photon** (`api/README.md`). The owner asked for a search box like Google Maps:
  results while typing, and places found by name. Photon (komoot, OpenStreetMap data) is free, needs no key
  and is built for autocomplete; Nominatim's policy rules autocomplete out, so it stays as the Enter-only
  fallback. Not chosen: Google Places Autocomplete (best coverage of shops, but paid past a monthly free
  quota and its terms tie Places results to a Google map, while ours is Esri), Mapbox Search, and the
  Geoapify/LocationIQ/Stadia free tiers (the same OSM data behind a key). Limit: a place is found by name only
  if it is on OpenStreetMap. Place names now come in Portuguese ("Centro", not "Centre").
- **The last scan's heat and low-ground layers are switched off** on the entry, picker and confirm screens.
  They stayed on after going back, so "Tap on a map" showed the old scan's low ground over a new area.
- **The picker's pin sits on the ground, like a dropped pin on a web map.** It used to be fixed at the centre
  of the screen, so the spot was wherever the map stopped. Now dragging moves the map and the pin with it, a
  click drops the pin where you clicked without moving the map, and zoom keeps it on the same point. "Use this
  spot" takes the pin's position. The pin starts on the current spot.

## Fixes from the six-city usability test (19 Nov 2026)

Commits abfb699, e0c7893 and 1712dad. The demo was tried end to end in six cities, then in iOS Safari and on
desktop. What changed on purpose, beyond plain bugs:

- **Tarps stay off when the colour rule stands in for the detectors** (zoom 18, a missing model). Its tarp hits
  were noise here too (Recife: 0 of 13 real). They are counted in `meta.tarps`, listed only with `--tarps`.
  API data version 4, so older cached scans run again.
- **No fake states.** Nothing says "Sent" when it was not: sharing is a copy, the phone's share sheet or a
  wa.me link. The home checklist is replaced by the Health Ministry's text, verbatim with a link. With no
  places, the page reads "Nothing spotted from above" (not "no risk"). A source that failed is named
  ("OpenStreetMap did not answer"); Sentinel-2 with no clear scene says "No clear pass", not "None found".
- **Area numbers name their source**: Landsat, Copernicus DEM and ESA WorldCover, and "built-up area".
- **Card questions are put so that yes means act** ("Is the water green, or is it empty with rain in it?").
  The colour rule's `tank` is labelled "Tank or small pool", not "Open water tank": no lid can be judged from
  above (see the 17 Nov notes).
- **Points outside Brazil or at sea are refused.** `/place` returns `where` (`br`, `abroad`, `sea`); the confirm
  screen warns and blocks, and `/scan` answers `422` before starting. If Nominatim does not answer, the scan runs.
- **Waiting screen.** Elapsed time with "usually about 2 min", "Still working" past a stage's usual time, counts
  per finished stage, Cancel, and a queue position (`ahead`) when another scan is running. Progress moves on
  the scanner's batches, not on log text.
- **Phones.** On screens under 960 px the address field moves to the top while it has focus and the results
  open below it: a list opening upwards above the iOS keyboard could not be scrolled reliably. The entry radar
  shrinks to fit, pins have a 44 px touch area, buttons wrap at 320 px, and a sheet never focuses a text field
  (it would open the keyboard).

## App copy in Brazilian Portuguese (19 Nov 2026)

- **The demo app speaks Portuguese** (owner, 19 Nov 2026): `demo/` and every string the API sends (card label,
  question and action, how a place was found, stage names, refusals and errors). Code, comments, docs and
  findings stay in English. The landing page prototypes were not translated.
- **Terms.** A detection is "lugar para checar", never "foco"; "criadouro" for breeding site. Modes "Morador"
  and "Agente de saúde"; the agent's walk is the "roteiro". Kinds: Piscina, Caixa-d'água, Lagoa, Borracharia,
  Ferro-velho, Oficina mecânica, Terreno baldio, "Possível obra (mapeada em <ano>)". Dates "25 dez 2025",
  decimal comma.
- **Health Ministry text**: now only the verbatim Portuguese quote with its link; our English translation is gone.
- **Card reasons stand alone.** A listed place's card puts its register line before the reason, so a reason
  starting with a pronoun ("Eles juntam água") read as if the register held water. Each reason names its subject.
- API data version 5, so scans cached in English run again. The bundled example was rebuilt (same 106 places).

## Landing page prototype 6, "O mergulho" (19 Nov 2026)

`prototypes/6-mergulho/`, built from prototype 1's storyline and opened the way earth.nullschool.net opens (owner's
ask). The first prototype written in Portuguese.

- **Sea temperature: NOAA OISST v2.1 daily anomaly**, mean of the last 7 available days (10 to 16 Nov 2026),
  0.5° grid, from the PSL THREDDS OPeNDAP server, one request per day (longer responses get cut). The Niño 3.4
  figure on the page (+3.4 °C) is this weekly area-weighted mean, **not the ONI**; the card says so. The ONI is a
  3-month mean against a different base and runs lower.
- **Wind: NOAA GFS 1° analysis** (00 UTC, f000), U and V at 10 m, read by byte range from the NOAA Open Data
  bucket on AWS. NCEP reanalysis was considered and dropped: its files ended in March 2026. The particles are
  decoration with a real field under them; no claim is made from them.
- **`prototypes/prep_ocean.py`** rebuilds `ocean.js` (about 300 kB: SST as an 8-bit PNG data URI, wind as Int8
  base64), so the page still runs from `file://` with classic scripts. Both sources are US government works.
- **Globe**: a WebGL shader samples the SST per pixel (inverse orthographic); d3 draws coasts, the Niño box and
  the capitals on a canvas over it. The colour ramp keeps bright orange for anomalies above about +3 °C, so the
  Niño tongue is the one hot thing on screen.
- **The dive** ends on the bundled example block (Esri aerial, local only, not in git). During the fall a
  lock-on bracket marks the block, and the screen width is shown in the coordinate readout.
- **Phones**: long steps do not keep their card stuck on screen; the card scrolls past so the animation gets the
  whole screen (capitals and product: animation first, then the card; the turn: card first, then the fall).

## Landing page prototype 7, "A tampa" (19 Nov 2026)

The owner picked "A tampa" from five openings: a water tank with its lid pushed aside, a mosquito climbing out.
This is the first scene only (`prototypes/7-tampa/`).

- **Pipeline.** `build_scene.py` builds the tank, lid, slab and inlet pipe in Blender 5.2 from code (lathe
  profiles, joined primitives) and exports `tampa.glb` (about 200 kB). Run it with
  `Blender -b --factory-startup --python prototypes/7-tampa/build_scene.py`. three.js 0.170 (importmap, no build)
  loads the glb, lights it (warm low key, cool rim, ACES) and drives it from scroll. It needs an http server.
- **Choreography.** A time-based intro (the mosquito climbs out of the gap; scrolling completes it), then scroll:
  push-in to a macro on the rim (the 2024 record card), takeoff with the camera following, pull-back to a high
  view. A thin orange line traces her flight; it sets up the later 500 m scene.
- **Scale.** The mosquito is about 5 cm against a 1.6 m tank, ten times life size. At life size she was 3 px in
  the opening shot and the concept did not read.
- **Testing note.** The hidden Browser pane pauses `requestAnimationFrame`, and its screenshots lag one capture.
  Testing used a temporary hook that steps frames by hand; it is removed.
- **Next scenes**, per `docs/storyline.md`: rooftops to the horizon, the Pacific reflected in the tank water
  (El Niño, with its caveat), the 500 m ring, places to check, the CTA.
- **The mosquito is a micro-CT scan, not a hand model** (owner, 19 Nov 2026: the procedural one looked
  cartoonish, and its side-to-side turning had to go). Source: "Aedes aegypti - Adult female - CT Scan" by
  etainproject (ETAIN) on Sketchfab, CC BY 4.0; the credit is on the page. `build_mosquito.py` turns it into
  `mosquito.glb` (434 kB):
  - splits the one scan mesh into body, two wings and two hind legs (thin-membrane test for the wings, flood
    from the knee for the legs), so the wings can beat and the hind legs can lift;
  - drops the scan's texture (a generic tiling grunge, not the insect's colours) and bakes `_mark` instead: a
    per-vertex signed distance to the white scale pattern of a female *Ae. aegypti* (lyre on the scutum, pleural
    patches, knee spots, tarsal bands, abdominal patches). Edges are refined by splitting the edges that cross
    the pattern, and the shader thresholds `_mark` per pixel, so the edges stay sharp in a close-up;
  - Draco compression (4.7 MB down to 434 kB); three.js decodes it with the DRACOLoader from the same CDN.
- **Pose and motion.** Perched along the rim, side-on to the macro camera; the body stays still. Only the hind
  legs move: *Aedes* rests with them raised, so they lift and lower slowly. The wings beat only in flight. The
  heading blends from the climb into the perch and from the perch into the takeoff, so nothing snaps.
- **Look.** Dark scales are matte with a sheen (velvet), not lacquered; white scales are a cool silver with some
  metalness. The scan surface carries the detail; there are no normal maps.

## "A tampa", the whole page (20 Nov 2026)

The owner asked for the rest of the page overnight, built and reviewed. `prototypes/7-tampa/` now runs the full
storyline from `docs/storyline.md` in one 3D scene.

- **Scroll model.** T is screens scrolled; each beat is one 100vh section and its card is centred at T = the
  section's index. `KEYS` in `app.js` hold the camera (position, target, fov factor, fog blend, sway) per T, and
  the section list in `index.html` must stay in step with them. Beats: mosquito and 2024 record (0 to 3), rise
  over the rooftops (2.25 to 3.7), back down and through the lid gap (4.3 to 5.05), the Pacific in the water with
  the NOAA, Ministry and capitals cards (5 to 7), the slogan and the drop (7.55), the larvae (8.55 to 8.95), out
  of the tank (9.25), the trail, the 500 m ring and the places (9.4 to 11.5), the ring that becomes the button
  (12).
- **Orbit segments.** Keys marked `orb` interpolate azimuth and elevation and log-lerp distance, so the 600 m
  climb is smooth. The target follows the distance, not the scroll fraction, or the camera stares at the roof
  floor halfway up. Near and far planes, fog and the shadow frustum are refitted every frame from the distance.
- **`city.js`** builds the neighbourhood from code (seeded): the hero roof at y = 0 around the tank, streets,
  lots, roofs with tanks, pools, tarps, ponds and listed places (a scrapyard, tyre shops), about 1M
  triangles in 31 draw calls (0.38M on phones and small machines). It returns 32 sites and the flight path.
- **`water.js`** replaces the tank water: the NOAA OISST anomaly (same data as prototype 6, through `prep.py`)
  as a reflection with the Niño 3.4 box, a drop that falls when the scroll crosses the slogan, rings that spread
  from it, and 14 larvae, most of them in the sunlit patch. The reflection fades once the drop settles.
- **The ring is a ground overlay, not geometry.** `patchMaterial` adds a shader chunk to every ground and roof
  material: the 500 m ring, a grid, a radar sweep and a dim outside the ring, on up-facing surfaces only, so it
  drapes over roofs and streets. Places are glow points with short beams; one label per kind.
- **The button is the ring.** At T 12 the camera is top-down at a distance that makes the ring a set size on
  screen; `placeRingButton` projects the ring each frame and sizes the HTML link to it, so the 3D ring becomes
  the CTA. After T 12 it scrolls up with its section.
- **Fallbacks.** No WebGL: the `nogl` class shows the cards and a flat round button. If `city.js` or `water.js`
  fail to load, the page goes on without them (`noring` puts the button in the CTA section).
- **Copy.** Each number on the page names its source in the card; the El Niño caveat sits under the capitals
  chart; the Ministry's 20 to 40% is attributed as said to the press without the data. The city is a made-up
  neighbourhood and the card says so ("Cena ilustrativa").
- **Testing.** `?dev` exposes `window.__dev.go(T, time, dropAge)` to jump to a beat, and a headless Chrome
  script (not in the repo) took the screenshots at 1440x900 and 375x812.
- **Gotcha.** three.js r170 allocates a texture's storage once: a 300x150 placeholder canvas later redrawn at
  1536 px stayed 300x150 and the globe came out black on phones. Create the placeholder at its final size.
- **Fixes from the independent review.**
  - T is scroll over a measured section height, not `innerHeight`. On phones 100vh is the large viewport, so the
    beats drifted while the URL bar showed. The hero is 100vh too, not 100svh.
  - A reload mid-page starts at the restored scroll position instead of flying in from the top.
  - The ring button is sized from 48 projected points. Four points on the world axes made it 15% too small,
    because the camera azimuth is off-axis.
  - Past T 12 the 3D view scrolls with the page, so the button stays on its ring.
  - The button is see-through but focusable before its beat. Tabbing to it scrolls to the CTA.
  - Copy fixes:
    - The capitals card names the three seasons and "das 27".
    - The places card says the 500 m "podem ter" these places.
    - The NOAA dates carry the year, and the Nota its date (5 Jul).
    - The Rio study links its DOI and says "fêmeas recapturadas".
  - Listed places are labelled "borracharia" or "ferro-velho".
  - The globe bake is 1024 px on phones.
- **Left as is.**
  - The globe is still drawn on the main thread at load, about half a second on a laptop.
  - The 4096 shadow map re-renders every frame on desktop.
  - Real phones, Safari and Firefox are untested. The screenshots came from headless Chrome with software GL.

## El Niño globe, rebuilt (20 Nov 2026)

The owner found the El Niño globe unreadable: a smeared Earth seen in the tank water, the tank edges all around
it, and a large specular highlight over it. It is now a plain Earth in the dark, then the water's reflection.

- **Sequence (`E` in `app.js`).** Past the lid the screen fades to black (T 4.6 to 4.8) and the scene stops
  drawing. A small ball appears (4.8), grows into the Earth facing Brazil, turns west to the equatorial Pacific
  (5.35 to 5.85), the sea anomaly fades in (5.6 to 5.9) and the Niño 3.4 box draws itself round (5.72 to 5.96)
  with a "Niño 3.4" label. The view drifts a little to 140°W while the three cards pass. From 8.12 the globe
  glides onto its reflection in the water while the black lifts (8.24 to 8.46), so the drop, ripples and larvae
  read as before.
- **Layout.** Desktop: right of the cards. Phones: in the upper part above the cards, smaller and higher under
  the tall capitals card.
- **One spacer section** was added before the NOAA card, so every later T moved by +1 (drop 8.55, city cards
  11 and 12, CTA 13). Five stages did not fit in a quarter screen.
- **Drawing.** `makeEarth` in `water.js` draws an analytic orthographic globe on a fullscreen quad into a
  half-float render target with mips, only when the view, tint or box changes. The same texture is shown on
  screen by an overlay quad (affine-mapped, so it can move onto the water) and mirrored by the water shader, so
  the hand-off is seamless. The old CPU canvas bake (about half a second) and the stars and box in the water
  shader are gone. Lighting is soft and diffuse, with a thin atmosphere rim and no specular.
- **Tint.** NOAA OISST v2.1 weekly anomaly, as before: a restrained red over water at least about 1 °C warmer,
  stronger above 2 °C, and a faint blue over cool water. No number changed.
- **Texture.** `prototypes/7-tampa/earth-bluemarble-2004-12.jpg`, 4096x2048, 694 KB: NASA Earth Observatory
  Blue Marble Next Generation, topography and bathymetry, December 2004
  (<https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/>), resized by NASA's image
  service from `world.topo.bathy.200412.3x5400x2700.jpg`. NASA imagery is public domain; credited in the footer.
  Since 12 Dec 2026 the file is 3072x1536 (JPEG q80, 473 KB) and phones and slow machines (`QUALITY` "low") get
  `earth-bluemarble-2004-12-2k.jpg`, 2048x1024 (q85, 311 KB), both resized from the 4096 px file with Lanczos. The
  globe is drawn into a 1536 px target (1024 for "low"), about 10.7 px per degree at its centre, so the 4096 px
  texture (11.4 px/degree) was barely used beyond that. Headless screenshots at 1920x1080 and 1440x900 (2x) and
  on an iPhone 13 showed no visible difference with 3072 px at 1:1 and even zoomed 3x; 2048 px was a little softer
  on the Andes coast at 3x zoom on desktop, so it is kept for the smaller target only.
- **Copy.** "o retângulo no reflexo" became "o retângulo no globo".
- **Untested.** Real phones, Safari and Firefox; the headless screenshots use software GL.

## The flight over the rooftops (20 Nov 2026)

The owner found the zoom after the 2024 card aimless: the camera rose to about 900 m (T 3.7) and dove straight
back into the tank. Now it stops rising at the 2024 card (T 3), about 90 m off, standing behind the tank and
looking the way she flies. She leaves the tank as a glowing dot (`bugDot`) and flies on along the first 120 m of
the city flight path (T 2.6 to 3.8), drawing its line into the neighbourhood while the camera eases after her.
Then the line fades and the camera dives back to the tank. The 500 m beat draws the rest of the same path,
starting where this stretch ended. Orbit dives now turn to look at where they land sooner, so the dive does
not stare at a parapet on the way in. The red over the Pacific was also toned down after review (a lighter mix,
a darker red), so the ocean still reads under it.

## Flight, hand-off and touching the water (20 Nov 2026)

Owner review of the rooftop flight and the El Niño hand-off, plus a request for something to do in the larvae
beat.

- **Take-off.** She left the rim too fast (an ease-out). The close flight is now a smoothstep over the same
  scroll (T 1.12 to 2.6): a slow lift-off and a slow arrival.
- **No body wobble.** The small positional jitter in flight made the line look detached from her; it is gone.
  The wings still beat. The 0.6 m bob of the glowing dot over the city is gone too.
- **Line and dot stay joined.** Both lines draw whole arc-length segments up to her and then one extra vertex
  exactly on her (the close `Line`) or on the dot (the city `Line2`, whose last segment end is moved), so the
  line never lags or leads. The dot no longer swells while it fades in.
- **The city line starts on the rim.** The city path starts where the close flight ended, 1.2 m above the
  tank, so from the 500 m beat's low camera the line seemed to start off the roof shed. It now begins with
  60 segments of her close flight, from the rim.
- **Globe onto the water.** The overlay was affine-mapped, the reflection is in perspective, so during the
  cross-fade the near half showed a second rim. The overlay quad now takes clip-space corners (the water
  corners projected with w, scaled to w = 1 at the centre) and lies exactly on the reflection. The Earth also
  lands fully in the dark first (8.0 to 8.3) and the dark lifts after (8.3 to 8.6); the drop starts at 8.62.
- **Touching the water** (`pacific.touch`, from T just after the drop to 10.15). A mouse over the water leaves
  faint ripples; a click or tap drops a small bead that hits the water, a smaller bead hops back out, and a
  stronger ripple spreads. Larvae within reach of a ripple (when it arrives, at 0.15 m/s) lash and dive, as
  *Aedes* larvae do when the water is disturbed. Ripples use the impact formula from the drop (a GLSL
  `ripple()`), up to 8 at once.
- **Superseded the same day** (next section): the dark now holds through the drop, and phones are fixed.

## The drop falls in the dark (20 Nov 2026)

Owner review: on phones the Earth landed hidden behind the capitals card, and the drop should fall while the
screen is only black with the Earth on the water; the tank's blue rim must not show until after the drop.

- **The dark holds through the drop.** The Earth lands on the water (T 8.0 to 8.3) and hands over to the
  water's reflection (8.3 to 8.42) in the dark. The dark lifts only when both the scroll is past T 8.87 and the
  drop has hit: 1.7 to 3.3 s after it starts (it hits at 1.3 s). Scrolling back brings the dark back. The
  reflection fades exactly as the dark lifts, so the tank shows round a fading Earth.
- **The water and the drop are drawn alone over the dark.** They sit on layer 1 (with the three lights), and a
  second scene pass draws only that layer after the dark quad: no background, shadows not redrawn. In that pass
  the water shader (`uIso`) outputs only its Earth term with alpha 0, so with premultiplied blending it adds
  onto the black like the overlay did, and outside the Earth the water draws nothing. The pass is scaled by
  the dark, so the main-scene reflection plus the isolated one stay one image while the dark lifts.
- **The view is panned to put the Earth on the water at a set height** from its landing to just after the
  drop: the centre's projected height with no pan sets the view offset. On phones the target is
  (9.32 − T) screens from the top, clamped to 0.3 to 0.72: it scrolls up with the page in the free band
  between the capitals card leaving and the slogan coming. On wide screens it sits at 0.62 and a little
  further right, clear of the slogan. On phones the landing Earth still passes behind the card for about
  0.15 screens (T 8.1 to 8.25); it cannot reach the free band without crossing it.
- Untested on real phones.

## A fresh clone runs the full demo (23 Nov 2026)

Owner, 23 Nov 2026: a colleague should be able to clone the repo and run the landing page and the demo as they
run here. A fresh clone had the example's map black (no `aerial.jpg`) and no crop thumbnails, and live scans
fell back to the colour pipeline (no detector weights).

- **The bundled example's Esri pixels are committed**: `demo/shared/aerial.jpg` and `demo/shared/crops/`
  (about 4 MB). The owner checked with the team and decided they may be committed. This reverses "stay out of
  git" for these files only; tile caches and every other Esri pixel stay out.
- **The detector weights are a GitHub release, not git**: release `detector-weights-v1` holds
  `checkpoint_best_total.pth` and `detector_meta.json` of `pools028` and `tanks028` (two 127 MB files; git on
  GitHub refuses files over 100 MB), plus `SHA256SUMS`. `scanner/detector/get_weights.sh` downloads and checks
  them. The training checkpoints (`*.ckpt`, EMA copies) stay local. This relaxes the UFMG condition that
  weights stay out of the repo (`scanner/detector/README.md`): release files of a private repo are visible to
  collaborators only, but they become public with the repo. Whether to keep them then is the owner's call.

## Platform page, "Radar: infrastructure for El Niño" (23 Nov 2026)

A second landing page, `prototypes/8-el-nino/`, asked for on 23 Nov 2026: the project told as infrastructure on
which several products can be built, with Radar Dengue as the first. It does not replace "A tampa", which stays
the landing page of the dengue product; the footer links to it as "A história".

- **Design.** Follows <https://www.astrolab.space/> as asked: Chakra Petch 700 for titles and JetBrains Mono for
  everything else (both from Google Fonts, OFL), all capitals, white and graphite with one orange (`#ff6914`),
  hairlines, no radii. Same page order: fixed white header, black hero with three slides and an outlined word
  drifting behind, label-and-headline block, a 2x2 grid of product tiles, a row of four links, dark footer.
  Nothing of theirs is copied: no logo, image or text.
- **Name.** The platform is called "Radar" on the page, so "Radar Dengue" reads as one of its products. This is a
  working name chosen while building, not an owner decision.
- **Products shown.** Dengue and Agente are marked "No ar" and open the demo (`?start=locate`, and
  `?start=example&as=agent`). Calor and Água are marked "Em estudo": the layers exist in the scanner (surface
  heat, low ground near streams) but no product does. Nothing is claimed about floods.
- **No new data and no new pixels.** The page loads `../7-tampa/data.js` (sea anomaly, 17 seasons) and
  `../../demo/shared/data.js`, `aerial.jpg`, `heat.png` and `low.png` (the bundled example). The four tiles and
  the hero disc show that one place, Venda Nova, read four ways. Pins and the route are the example scan's own.
- **Hero map.** The NOAA OISST weekly anomaly drawn as a dot matrix on a canvas: land grey, water at least about
  0.6 °C warmer in orange, growing to full size near 3.5 °C. The slow wave only changes dot size.
- **Glow, grain and arcs (owner, 23 Nov 2026, from a reference screenshot).** Behind the dots the same warm
  water is drawn on a canvas a sixth of the size and blurred in CSS, so the glow is still the data: no light where
  the sea is not warm. The dots sit over it at half strength. A film grain covers the hero, three thin circles
  (two dashed) cross the map, and the 500 m disc has a soft glow and a dashed outer ring; these are decoration.
- **Claims.** Same numbers and sources as "A tampa" (NOAA > 79%, Niño 3.4 week, 23 of 27), each with its source
  and the three-events caveat beside the chart. The seven-layer table lists only what the scanner and API do.
- **Colour.** Orange is El Niño and heat; hatched orange is a weak or moderate El Niño; teal appears only on the
  low-ground tile, for water.
- `?slide=1|2|3` opens the hero on that slide and stops the rotation, for review.
- **Checked** in headless Chrome at 1440 px and at 390 px (in an iframe). **Untested:** real phones, Safari,
  Firefox. The tiles use container query units.

## Sharper imagery, a street map, zoom everywhere (23 Nov 2026)

Review of the demo on a point in Higienópolis, São Paulo: the map blurred when zoomed, a water tank's close-up
was a smear, and the picker showed no streets.

- **What Esri has there.** The metadata layer gives the source as WorldView-2, 0.5 m, resampled to 0.3 m
  (zoom 19 is the deepest level). A 1-2 m water tank is 2 to 4 real pixels: no resampling fixes that.
- **Municipal orthophotos where they exist.** A point inside São Paulo or Rio is scanned on GeoSampa
  `ORTO_RGB_2020` (CC BY-SA 4.0) or IPP `Mosaico_2024` (15 cm, CC BY 4.0), both already in the detector eval
  set. They are true orthophotos, so a roof sits where it is; Esri's off-nadir image shifts roofs of tall
  buildings by 10 m and more, which is why a close-up cannot be taken from one source for a detection made on
  the other. The detectors still read a zoom-19 mosaic (0.27 m). On the same Higienópolis point the scan went
  from 26 places (Esri, 2025) to 294 within the scan radius (GeoSampa, 2020); a look at 30 random close-ups
  found the pools real and most tanks plausible. Not measured beyond that. Cost: the São Paulo image is from
  2020, five years older than Esri's. `RADAR_IMAGERY=esri` keeps Esri.
- **One set of requests per scan.** The scan asks the city's server for about 25 pictures (4 zoom-19 tiles a
  side, at twice the pixels) and the aerial image, the close-ups and the zoom-20 detail tiles are cut from
  them. A first version asked for one close-up per place (294 requests, 4 at a time) and GeoSampa stopped
  answering for about an hour.
- **What each service really returns** (measured on its pictures, 23 Nov 2026). Rio: 15 cm, sharp. GeoSampa:
  about 40 cm whatever pixel size is asked (tried down to 5 cm; `ORTO_RGB_2020` and
  `MOSAICO_ORTO_RGB_10CM_20CM` return the same picture; the 2017 layer is coarser). The survey is 10 cm but
  its WMS does not serve it. So in São Paulo the gain over Esri is a true orthophoto with clean edges and many
  more detections, not finer pixels: a water tank is still 3 to 5 pixels. A request per opened card for a
  "full-resolution" close-up was built and removed: it returned nothing the cached pictures lack.
- **Close-ups.** Cut at the cached pictures' pixel size, a 0.6 px blur to hide the services' nearest-neighbour
  stair-steps, enlarged to 720 px (cubic), then a mild unsharp mask.
- **Everything else.** `aerial.jpg` is 4096 px (was 2048, half of what the mosaic had), close-ups 720 px (360).
- **The blur when zoomed was the page.** `.world` had `will-change: transform`; Chrome then keeps the layer at
  its first scale and stretches it. Removed. If the scan sweep drops frames again, promote only the sweep.
- **Street map.** The picker opens on OpenStreetMap's standard tiles, with a button for the aerial image. Over
  the image, street names come from Esri's transportation reference tiles, with a "Ruas" chip on the result.
  CARTO's free basemaps were tried first and now answer "API key required". Every map screen but the entry
  pans and zooms (drag, wheel, pinch, buttons).
- **Not done.** The bundled Venda Nova example was not rebuilt (it would replace the committed Esri pixels).
  Paid imagery was not needed for São Paulo and Rio; for the rest of Brazil the options are in the hand-off
  note to the owner, not here, because none was tested.
- **Cleaner version (23 Nov 2026).** The small explanations were removed on request: hero captions, tile
  descriptors, the line under the tiles, the platform intro and note, the chart's method note. Kept, because of
  the claims rules: one short source under each number, one caveat line by the chart, and the footer paragraph,
  which now carries the imagery credit, the OISST note and the definition of a bad year.
- **Copy pass (23 Nov 2026).** The page's phrases were rewritten with the remove-slop rules: no punchline pairs
  ("Uma leitura do território. Vários produtos."), no dashes (seasons read 2023/24, "de janeiro a março"), no
  "is X, not Y" landings. The caveat now reads "Com só três eventos, isto é um padrão e ainda não prova nada."
  Proper names keep their hyphens (Sentinel-2, BH-Pools, CC-BY).

## Navigation between the pages and the app (23 Nov 2026)

Asked for on 23 Nov 2026: the app must lead back to the landing page, and every move between screens should be
thought through. There are three pages: the platform page (`prototypes/8-el-nino/`), the story
(`prototypes/7-tampa/`) and the app (`demo/`).

| From | To | How |
|---|---|---|
| Platform | App, asking for a location | Header button, hero slide 02, the Dengue tile, footer (`?start=locate`) |
| Platform | App, example as a health agent | The Agente tile, footer (`?start=example&as=agent`) |
| Platform | Story | Footer, "A história" |
| Story | App | The ring button and "Ver um exemplo", now with `&from=historia` |
| Story | Platform | New line in the footer |
| App | The page the person came from | The brand in the top bar is a link on every screen; the last screen has a text link too |

- **Which page is "home" for the app.** The platform page, unless the person arrived with `from=historia`; then it
  is the story at `#cta`, so they land on the button they pressed and not at the top of a long scroll. The value
  is kept in `sessionStorage` (`rd-from`), because the app drops its query string at boot.
- **Inside the app nothing changed.** The back arrow and the phone's Back button still walk entry, confirm, scan,
  result, cards, end. The first screen has no back arrow; there the browser's Back already returns to the page
  the person came from, and the brand link does the same.
- **Transitions.** The three stylesheets opt in to cross-document view transitions (`@view-transition`), so the
  pages cross-fade in Chrome and Safari 18.2 or later; other browsers load as before. Off with reduced motion.
- **Not done.** Leaving the app half way through the cards loses the decisions made (nothing is stored), and
  there is no warning. **Untested:** the cross-fade itself (headless screenshots cannot show it), real phones.

## Google Maps for the map, names and addresses (23 Nov 2026)

A collaborator asked to move from OpenStreetMap to Google Maps and put a key in `.env` (now gitignored;
`GOOGLE_MAPS_API_KEY`). The key has the Map Tiles API and the Geocoding API. With a key the server uses Google;
without one everything falls back to what was there.

- **Moved to Google:** the picker's street map and the street names over the aerial image (Map Tiles API,
  passed through `GET /gmap/<roadmap|labels>/z/x/y` so the key stays on the server; kept-alive connections,
  because a handshake per tile made a view take 6 s); the neighbourhood name and the sea/abroad check
  (`/place`); the address search on Enter (`/geocode`); and an approximate street address per stop
  (`GET /address?key=&id=`, asked when a card or sheet is first shown, kept in the scan's `addresses.json`).
- **Not moved, and why.** Search as you type stays on Photon and the listed places on Overpass: both need the
  Places API, which the key does not have. The walking route stays on OSRM: the key has no Routes API, and
  Google optimises at most 25 stops where a scan has 200. The aerial imagery stays as it is: `AGENTS.md`
  forbids Google tiles and Google's terms do not allow running detection on them (to be confirmed).
- **Each stop also carries the nearest street from the router** (`streets` in the `/route` answer), shown when
  there is no key or Google has no address.
- **Open.** Google's attribution rules ask for its logo on the map; the page shows the copyright text only.
  Whether Geocoding results may be shown beside non-Google imagery and kept in a cache needs checking before
  this is public.

## One pool badge and one water tank badge on every landing page (23 Nov 2026)

Asked for on 23 Nov 2026. The landing prototypes drew pools and tanks each in its own way (teal circles and
squares, orange squares on the platform page). They now all use the app's map badges: a teal disc with two waves
for a pool, a dark rounded square with a lidded cylinder for a water tank.

- The badges are two files, `prototypes/shared/icon-pool.svg` and `icon-tank.svg`, drawn from the glyphs and
  colours of the app's pins (`GLYPH` in `demo/app.js`, `.pin.g-pool` and `.pin.g-tank` in `demo/style.css`). The
  app still draws its own; if the pins change there, change these two files too.
- Used in: 1 (markers, legend), 3 (start tank, markers, legend), 5 (markers, legend), 6 (start tank, scan pins),
  7 (beside the "piscina" and "caixa-d'água aberta" labels; the glowing points stay), 8 (hero disc and Dengue
  tile; places from registers stay as outlined squares).
- Tarps, ponds and listed places keep their old marks.
- **Checked** on the platform page only. The other five show their markers part way down a scroll-driven scene and
  were not looked at after the change.

## Pins that overlap fold into one badge (23 Nov 2026)

Asked for on 23 Nov 2026 with a screenshot of water tank pins piled on each other: impossible to click one.

- **Rule.** On every camera move the app groups the pins that are less than 30 px apart on screen (`packPins` in
  `demo/app.js`). A group of two or more shows as one badge with its count; its pins are hidden. Zooming in moves
  them apart, so the badge unfolds into its pins; zooming out folds them back. Nothing is stored.
- **Badge.** Teal disc if all are pools, dark rounded square if all are tanks, black disc if mixed.
- **Click.** A list of cards for those places: close-up, label, distance, street, decision if any. Nearest first
  for a resident, route order for a health agent. A card opens the usual place sheet with a way back to the
  list. Hovering a card shows its pin on the map. On a wide screen the list opens on the left, as asked, so the
  cards panel on the right stays as it is; on a phone it is the usual bottom sheet.
- **Everywhere.** All groups (pools, tanks, ponds, tarps, listed places), both personas, the result, cards and
  end screens. During a scan the live pins fold too, but those badges cannot be opened. The current card's pin
  and the pins of a group switched off are never folded.
- **Checked** at 1440 px on the bundled example (26 badges for 104 places at the starting zoom). **Untested:**
  phones, the health agent's view, a live scan.

## Health units on the map (23 Nov 2026)

Asked for on 23 Nov 2026: show SUS units, emergency rooms and UPAs nearby, for someone with dengue symptoms.

- **Data.** New endpoint `GET /care` (`api/server.py`): OpenStreetMap through Overpass, within 3 km of the scan's
  rounded centre, cached in `api/cache/care/`. Kept: hospitals, and places whose name says UPA, pronto
  atendimento, pronto-socorro, UBS, centro or posto de saúde. Other clinics are dropped, so nobody is sent to a
  dentist. The first request for a point took 47 s on 23 Nov 2026; after that it is instant.
- **In the app.** After a scan: a "Onde procurar atendimento" list on the result screen (four nearest), green
  cross pins on the map with a short label (UPA, UBS, PS, H), a "Saúde" chip to hide them. A unit's sheet has the
  distance in a straight line from the person's spot (worked out in the browser), "Ver no mapa" and "Abrir rota".
- **Advice.** Only the Health Ministry's "when to seek care" text, verbatim, with its link, as everywhere else.
- **What it cannot say.** OSM does not tell reliably whether a unit takes SUS patients or is open now; the list
  and the sheet say so in one line. For the example, OSM returned four units, one of them a private day hospital.
  A national SUS register (CNES) would answer the SUS question; not done.
- **"Abrir rota"** opens Google Maps directions with the unit as the destination only. The person's spot is not
  in the link.
- **Not done.** The bundled example opened from disk has no list (it needs the server). The pins of health units
  do not fold with the place pins.

## Radar Enchentes, a second product (23 Nov 2026)

Asked for on 23 Nov 2026: a flood product under "Água" on the platform page, built on the same layers.

- **What a flood needs, from first principles.** Rain arriving faster than the ground drains it. The rain changes
  by the hour and someone else already forecasts it; the relief does not change and we already read it. So the
  app answers three questions for one spot: how much rain is forecast, how low this ground is, which way is up.
- **Rain.** Open-Meteo, asked from the browser with the spot rounded to two decimals. `precipitation` at time T
  is the total of the hour ending at T. For the example the answer came from ECMWF IFS (9 km cell). Open-Meteo is
  free without a key for non-commercial use only; a product needs its paid plan or another source. The lines at
  20, 30 and 60 mm/h are INMET's heavy-rain warning bands (yellow and orange read in INMET's own feed on 23 Nov
  2026; red only through press quoting INMET).
- **Terrain.** HAND from Copernicus DEM GLO-30, as in the dengue scan (`scanner/context.py`). On the example the
  DEM drainage line sits a median 11 m (at most 34 m) from the streams mapped in OpenStreetMap, which are in
  culverts under the avenues. GLO-30 is a surface model: roofs and tree tops are in it.
- **The way out is computed in the browser.** The server (`GET /flood`, `api/flood.py`) returns terrain,
  waterways and streets for the point rounded to 3 decimals. The page builds the street graph and runs Dijkstra
  from the exact spot, so that spot never leaves the browser, and the route can refuse streets, which the public
  OSRM cannot. Rules: stop at the first street point 10 m above the drainage line (our choice, not a safety
  threshold); never use a street that crosses a mapped waterway, a DEM drainage line with no mapped waterway
  within 60 m, or a tunnel; a metre on low ground costs three. If no such walk exists the app says so and shows
  the shortest one that crosses.
- **No imagery.** The map is drawn from the terrain and OpenStreetMap, so this product has no Esri dependency.
- **Claims.** No flood forecast, no depth, no risk score. One "Limite" line stays in the app because a walking
  route on a flood map can be taken as a promise. Official channels: 199, 193 and the gov.br text for SMS 40199,
  quoted with its link.
- **Studies.** `prototypes/10-enchentes/` holds three earlier single-question pages (forecast, terrain, way out)
  on the platform page's type system; one accuracy pass by subagents fed the rules above. Its `prep.py` was
  edited after `data.js` was last built, so rebuild before trusting that folder.
- **First version checked** on 23 Nov 2026 on the example and central Porto Alegre only. The owner then tried
  Madureira and found it broken; the next section records what changed.

## Proposals round and the Esri terms (23 to 24 Nov 2026)

A collaborator asked for a round of improvement ideas: 70 drafted, checked by seven research agents against
quick web research, cut over ten passes, five built in the demo. The page with the full ledger and sources is
a private Claude artifact (ask the collaborator for the link); nothing here is committed.

- **Built in `demo/` and `api/server.py`:** a resident's round is the 10 nearest places, 10 more on request;
  the agent's route is grouped into properties (stops within 30 m on the same street) and days of 25
  properties (Diretrizes Nacionais, 2009: 20 to 25 a day; the April 2025 edition was not read); a step whose
  source did not answer shows a warning and "Varrer de novo" (`/scan?...&fresh=1`, run to the end once: 138 s);
  the city's InfoDengue level and reported cases and 14 days of Open-Meteo rain (`GET /context`), shown as
  published with no reading added; the agent's end screen counts places confirmed on the ground by type and
  downloads the round as CSV or GeoJSON; a per-city line on where to send a report (four cities, from search
  results, unchecked); a Google Maps walking link per stop; water tanks navy everywhere.
- **Built and removed:** a notice that the image is from 2020. It is a caveat note, and the demo carries none
  (owner, 17 Nov 2026).
- **Esri World Imagery: the scanner's use conflicts with Esri's terms.** Read on 24 Nov 2026 from the terms
  themselves. ArcGIS Online documentation ("Display copyrights"): users "may not use robots, automated fetching
  software, batch code, or any unattended methods". Master Agreement E204 (rev. 14 Aug 2026), 3.2.c: "Customer
  may not otherwise scrape, download, or store Data", except through Esri Content Packages in Esri software.
  Terms summary (21 Apr 2025), under "You may not": "Systematically harvest basemap tiles" and "Download,
  redistribute or self-host any content hosted by Esri". An Esri staff forum reply (17 Dec 2024) says the
  keyless tile URL "is not free". Automated extraction is allowed only inside ArcGIS from a tile package of
  the "World Imagery (for Export)" layer. This reaches every scan outside São Paulo and Rio, `scanner/cache/`,
  and the example's aerial image and crops committed in `demo/shared/`. The GeoSampa and IPP orthophotos are
  openly licensed and not affected. Not acted on: it is the owner's decision, and it matters before the
  repository goes public on 30 Nov. Not read: Esri's blog on AI extraction (403), the third-party data terms,
  the Location Platform agreement.
- **The detector eval in `scanner/eval/` measures the colour detector,** not the trained detectors now in
  use, so a "precision by city" page needs a new run first.

## Radar Enchentes after three refinement passes (24 Nov 2026)

The owner tried the first version on Madureira (Rio) and called it horrible: the 500 m circle was an ellipse,
the terrain stopped mid-circle, and it was drawn as blocks. Three passes followed, one subagent each, in
sequence because it is one app.

- **Pass 1, engine.** The canvas is sized from its real box before every frame. The data square is 2,200 m with
  25 m cells (`V = 2`); a tap that leaves under 750 m of data on any side fetches the new rounded point while
  the old map stays up. DEM and HAND are cached per 0.02 degree cell in `api/cache/flood/terrain/`, Overpass
  answers for 14 days.
- **High ground, redefined.** A patch of 5 ha or more where the lowest reading within 50 m is 10 m above the
  drainage line and 10 m above the spot's own line. The first rule (any street point at HAND 10 m) accepted
  single roofs: Madureira's first 512 m goal was a building. With no such patch in the data the app says the
  relief around is flat (Recife) and draws no walk.
- **x marks** only where a street crosses a mapped waterway or standing water. In Madureira 30% of the DEM-only
  drainage segments ran along a railway and 49% along a main road, so those lines are drawn dotted and get no
  mark. Exactly flat DEM patches are treated as water (the Guaiba, the sea) and HAND is measured to them.
- **Pass 2, design.** The map is a radar scope: a round tube with a tick bezel and N/L/S/O, rings at 250 and
  500 m, terrain as teal dots that grow as the ground gets lower, an amber beam that uncovers the ground once,
  the walk drawn in amber. Amber is wayfinding, not data; teal stays water. The panel opens with the verdict
  and two numbers. `?still=1` or reduced motion gives the settled frame.
- **Pass 3, review.** Places that are mostly low draw their low bands smaller and darker (same thresholds), so
  Madureira, Recife and Jardim Pantanal stay legible. Labels sit on plates inside the tube; a goal beyond the
  tube is an arrow on the bezel. Arrow keys move the spot 25 m (Shift 100 m) and the verdict is announced.
  Fixed: a late geolocation answer pulling the person out of the example, Enter picking a stale address, a
  ridge reading as flat, 9.96 m printed as 10,0 m, streets shown on the entry screen without attribution.
- **Checked.** Eight places through the live server (the example, Madureira, Porto Alegre, Petropolis, Recife,
  Jardim Pantanal, Copacabana, Blumenau) at 1999, 1440 and 500 px. Panel numbers recomputed from the JSON for the
  example and Madureira match (walk, height at the spot, low share, climb, altitude).
- **Known wrong.** Tower districts read as high ground: in Copacabana the goal lands on a block of towers, with
  windows of 50, 75 and 100 m alike, because GLO-30 is a surface model. The app says so under "Limite". A fix
  needs a bare-earth model. The beach there reads as water. Rivers under about 180 m wide exist only as
  OpenStreetMap lines.
- **Untested.** A real phone, real geolocation, a screen reader, a failed refetch on a slow network. At 360 px
  the legend takes five rows and the address list opens over the main button.

## "A tampa" is the default landing page; the platform page is an unofficial second option (24 Nov 2026)

Owner, 24 Nov 2026: the story, `prototypes/7-tampa/`, is the default landing page, and the platform page,
`prototypes/8-el-nino/`, stays as a second, unofficial option. This changes the navigation section above.

- **`/` redirects to the landing page** (302 to `/prototypes/7-tampa/`, in `api/server.py`). Until now `/` served
  the app; the app is at `/demo/`, where every landing page already linked. A query string on `/` is dropped.
- **The app's "home" is the landing page.** The brand in the top bar and the link on the last screen go to
  `7-tampa/`, labelled "Voltar à página inicial"; with `from=historia` they go to its `#cta`, as before. Only a
  person who arrived from the platform page (`from=plataforma`, now on every link from it into the app) is sent
  back there, labelled "Voltar à plataforma".
- **The platform page stays reachable** from the landing page's footer line and from `prototypes/index.html`,
  where it is marked as an unofficial alternative. Its own content is unchanged.

## The scroll plays the drop (24 Nov 2026)

Owner: the drop in the Earth-to-tank scene felt like a separate clip, and it glitched at times. It ran on its own
clock: crossing T 8.62 started it, and it then played for 3.3 s whatever the scroll did. Scrolling fast skipped it,
pausing let it run on, and the dark's lift waited on both the scroll and that clock.

- **The drop's age is a function of the scroll.** `dropAge(T)` in `app.js` maps T to seconds into water.js's
  timeline (forms 0.6 s, falls 0.7 s, hits at 1.3 s); app.js passes `dropAt = time - age`, so water.js is
  unchanged and the ripples follow the scroll too. Scrubbing back puts the drop back in the air.
- **The in-frame part of the fall gets the most scroll.** On wide screens the drop forms above the frame, so
  forming takes 0.06 screens and the first half of the fall 0.08; the last 0.35 s of the fall, in frame, takes
  0.2 screens (T 8.76 to 8.96). After the hit, 4 s of splash and ripples per screen.
- **The dark lifts from the scroll alone**, over the T where the drop is 1.7 to 3.3 s old (T 9.06 to 9.46).
- If the visitor stops scrolling mid-fall, the drop stops in the air, like every other beat. Reduced motion
  still shows no drop.

## Deploy on Cloud Run (26 Nov 2026)

Owner: deploy the landing pages and the scan engine on the new Google Cloud project `radar-dengue-515913`.
Details and commands in `deploy/README.md`.

- **One Cloud Run service** (`radar-dengue`, São Paulo) runs `api/server.py` as it runs locally: pages, app and
  API on one origin, so no front-end change. The server now reads `PORT` and `RADAR_CACHE` from the environment.
- **One instance at most, CPU always on.** Scan jobs and their progress live in memory, one scan runs at a time,
  and a scan runs in a background thread between the page's polls.
- **Scan cache in a private Cloud Storage bucket** mounted at `RADAR_CACHE`, so finished scans survive restarts.
  Esri tiles stay on the instance's own disk and never reach the bucket, the image or git.
- **Detector weights and place-register extracts are baked into the image** (not into git): `.dockerignore` and
  `.gcloudignore` let exactly those through.
- **CPU only, 8 vCPU.** Measured live: the Venda Nova example took 381 s, 120 s in the detectors; the rest is
  imagery and open-data downloads. Cloud Run has no GPU in São Paulo.
- **Min instances 0** by default (cold start on the first visit after idle); one warm instance around judging.

## Scans run their sources at the same time; the detector runs in float16 (26 Nov 2026)

Owner: scans take too long; measure them and make them faster (`scanner/speed/RESULTS.md` has the study). A
500 m scan took about 105 s in the API, and almost none of it was the image: Overpass about 41 s, the heat and
low-ground context about 33 s, Sentinel-2 about 18 s, the two detectors about 7 s. The stages ran one after
another although none needs another's result.

- **The sources run concurrently.** `scan()` starts Sentinel-2, OSM, the business registers and the context
  in threads as soon as it is called; the mosaic and the detectors run on the calling thread meanwhile.
  Results are joined in the old order, so log lines and `on_sites` batches arrive in the same order as before
  and the API's live stages are unchanged. The context's log lines are held and logged after the scan's own.
  The API now asks `scan()` for the context (`use_context=True`) instead of calling `context()` after it.
- **Inside the context and Sentinel-2, reads overlap.** Low ground (DEM) runs beside heat; Landsat scenes and
  Sentinel-2 bands are read a few at a time (`context.read_ahead`), stopping at the same scene a one-by-one
  loop would. The Sentinel-2 year of water history reads its months together.
- **The detectors run in float16 on MPS** and skip tiles wholly outside the circle plus 5 m. On saved mosaics
  of six places at two sizes (12 runs): pools identical (448 of 448), water tanks 247 of 248 kept plus 4 new,
  3.5x faster (detectors 7.4 s to 2.1 s at 500 m). bfloat16 lost tanks and is not used. `DATA_V` is 6, so
  scans cached by the float32 detector run again. On CPU (the Cloud Run service) the models stay in float32:
  there only the circle skip (about 15% fewer tiles) and the concurrent sources apply.
- **Overpass: one instance, and no long retries.** `overpass.private.coffee` never answered in the tests, and
  three 60 s tries per instance could cost minutes. Now overpass-api.de gets one try of up to 90 s, retried once
  after 3 s only if it failed fast. A failure still lands in `meta.osm.error` and the scan completes.
- **Planetary Computer tokens are renewed before they expire.** The cached SAS token was kept for the process's
  life; it now goes 5 minutes before its `msft:expiry`. A long-running API server would otherwise fail reads
  once the first token ran out.
- **Measured end to end** (scanner alone, Esri tiles cached, four points at 500 m, old and new run alternately):
  36–55 s against 87–351 s. Sites, strategic points, Sentinel-2 and the context came out the same; the
  detectors' water tanks differed by one at two points. The slowest old run waited on an Overpass timeout
  and its fallback, so the new run there also found OSM, which the old one lost. Overpass is now the stage
  that sets the time.
- **Found while testing: the API could hang on a new scan.** `scan_status` called `job.progress()` while
  holding `JOBS_LOCK`, and `progress()` takes it again while the job is still queued; with a plain `Lock` the
  request and every later new scan waited forever. `JOBS_LOCK` is now an `RLock`. It dated from the
  usability-test fixes and showed only when the job thread had not started yet.
- Through the API, a fresh point took 43 s (it was about 110 s). The live stages `heat` and `low` now pass in a
  moment at the end, since the context has run beside Overpass all along.
- Not adopted: a smaller tank overlap (loses a third of the tanks), Core ML and ONNX (no gain over fp16 on
  MPS, or slow to load), larger windows (lose tanks).

## Live pins arrive as each source ends (26 Nov 2026)

Owner, on the deployed service: a fresh scan showed no pin for about 2 minutes, then all of them at once. On
Cloud Run's CPU the two detectors take about 2 minutes, and `scan()` still handed out its `on_sites` batches in
the old order (image first), so the registers, OSM and Sentinel-2, done long before, waited behind the
detectors and then came out together.

- **Each batch goes when its source ends.** OSM and the registers send from their own threads (a done-callback),
  each detector run sends its hits as source `detector` (pools, then water tanks: about half the detector time
  sooner on CPU), and the `image` batch carries only what those did not (tarps if on, the colour pipeline's
  pools). Sentinel-2 still waits for the image: its ponds drop any within 25 m of a pool. Log lines and the
  API's live stages keep the old order.
- **The registers do not wait for Overpass.** They are local and end in a moment; Overpass can take a minute.
  When OSM is back first, register points it has are left out as before; when it is not, they all go, and the
  final list may drop one that OSM has within 40 m. The app already fades out live pins the final list lacks.
- **The API keeps batches that end before the mosaic** and adds them when the mosaic arrives (a pin's x, y need
  its square). Before, a batch that came early would have been dropped.
- Locally (Mac, Esri tiles cached), a fresh BH point: register pins with the aerial image at 4 s, pools at 6 s,
  water tanks at 7 s; Overpass answered at 53 s, and before this the register pins would have waited for it.
  Not checked on Cloud Run yet.

## The wait after the detectors, and a cold instance's terrain (27 Nov 2026)

Owner, after a scan on the deployed service: "Mapeando terreno baixo" stayed lit a long time. The terrain was
not the cause. On Cloud Run the app mapped the API's last stage, `build`, onto the last row, so that row stayed
lit while the API wrote the result: about 110 crops on the GCS-fuse cache mount (about 80 ms per file, one after
another), the overlays, and an OSRM route. That tail took about 11 s. The real wait is the two detectors on CPU,
about 85 s, under "Procurando piscinas". On a cold instance the context also took about 76 s, most of it numba
compiling pysheds.

- **The API writes the crops in parallel** (16 threads, waited on before `demo.json`), so the result still
  never points at a missing file.
- **A live scan no longer asks OSRM for a route.** At 500 m the route for a live scan failed the length check
  anyway, and the app asks `POST /route` when `demo.json` has none. `api/build_example.py` still bakes the route
  into the bundled example (`build_scan(..., route=True)`, the default).
- **`scan()` takes `write_files=False`.** The API serves none of the CLI's files (sites.json, csv, kml, map.jpg,
  galleries, context.png), so it no longer writes them. The API also reuses the mosaic `on_mosaic` already handed
  it instead of building it a second time, and drops it once used: finished jobs stay in `JOBS`, and each mosaic
  is about 50 MB at 500 m.
- **The app shows the tail as its own row**, "Preparando o mapa e as fotos". `STAGE_EXP.pool` was 10 s, so the
  pool row said "Ainda trabalhando…" for most of every cloud scan; it is now 90 s.
- **The Docker image carries the numba cache.** The build imports `pysheds.grid` with `NUMBA_CPU_NAME=generic`
  (numba keys its cache on the CPU name, and the build machine's CPU is not Cloud Run's), and the server imports
  it at start-up beside the detector models. Locally the first import with the generic target took 23 s and the
  next 2.3 s.
- **Measured locally** (Mac, Esri tiles cached, the bundled example's point, old code and new run one after the
  other): from the `build` stage to done, 1.9 s against 0.1 s. Every crop, the aerial image and both overlays came
  out byte-identical; `demo.json` differed only in `route` (none now) and in `sources.osm_error` (Overpass gave a
  502 in the old run only). Two live scans through the app at 375 px wide showed the seven rows, all ending
  done. The gains on Cloud Run (the 11 s tail, the cold 76 s context) were estimated from its logs and a local
  emulation of 80 ms per file write; not measured there yet.
- Not adopted: CPU detector tweaks (thread count, ONNX, a model snapshot) were within noise or slower, and int8
  is too risky for water tanks. A GPU would bring a scan to about 20 to 35 s, but Cloud Run has no GPU in São
  Paulo (the nearest L4s are in us-east4 and us-central1) and an L4 instance costs about twice the current one
  per hour.
- **A scan no longer waits for the start-up warm-up.** The warm-up held `SCAN_LOCK` while it loaded the
  detector models, so on a cold Cloud Run instance a scan asked for at +14 s logged "scan started" only at +32 s,
  when the models were in (`import torch` about 14 s, `import rfdetr` about 12 s). The warm-up now loads pysheds
  and the models in two threads without the scan lock, and `scan.detector_model()` has its own lock: a scan
  starts at once (mosaic, OSM, registers, area context) and blocks only in `run_detector` if the models are still
  loading. Measured locally (Mac): on a cold first start the scan started 20 s before "detector models loaded",
  reached the detector after 8 s, waited 12 s for it, and found pools and water tanks with the detectors; the
  models were built once. With a 25 s delay added to the model load to stand in for Cloud Run's imports, the
  same point (tiles cached) took 47 s from the request with the old code and 41 s with the new. Cached tiles
  make the mosaic take under 1 s, so locally only the context overlaps the load; on Cloud Run the mosaic took
  about 12 s and should overlap too. One cost: the model build took about 16 s beside a running scan against
  about 6 s alone (the scan's context work competes for the CPU), which eats part of the gain. A warm server
  scans as before (the detector waited 0 s).
- **On Cloud Run (revision 00007, one cold scan, 27 Nov 2026)** the scan was asked for 10 s after the process
  came up and started 1 s later (before: 18 s idle; revision 00004 at 13:51, also asked for at +10 s, started at
  +28 s). The aerial image and the first 24 pins showed 11 s after the request. But the models took 40 s to load
  beside the scan, against 28 to 31 s alone, so the scan reached the detector at +22 s and waited 18 s there; the
  detectors started at about the same moment the old flow would have started them (+40 s against about +41 s).
  The scan ended 114 s after the request (112 s from start, 72 pools and 52 water tanks from the detectors); the
  old cold scan at 13:51 took 127 s, but that revision also lacked the tail speed-ups above. So the change shows
  results about 20 s sooner and barely moves the end of a cold scan. One run only.

## A notice when a spot has no sharp imagery (owner, 27 Nov 2026)

- Esri has only zoom 18 (about 0.55 m/px) in many places, and the detectors were trained at 0.28 m/px, so a
  scan there falls back to the colour rule: pools by colour, almost no water tanks. Before, the page said so only
  in the stage list while the scan ran ("Regra de cor (sem detector neste zoom)") and in each card's source line;
  after the scan, nothing showed it. On 27 Nov 2026 a production scan of central Uberlândia (zoom 18) listed 12
  pools and no water tanks in 35 s; Ribeirão Preto and Goiânia (zoom 19) took about 90 s with the detectors.
- The owner asked for a notice over the whole screen: as soon as the live progress carries `image.zoom` below
  19 (the mosaic, a few seconds in), the page says the demo has no high-resolution imagery for this region and
  offers "Seguir mesmo assim" or "Ver o exemplo" (Venda Nova, BH). The scan keeps running underneath; a cached
  zoom-18 scan waits for the answer before its result shows. Once per scan; a point already scanned in the
  same visit plays back without it.
- This is the one exception to "no caveat notes in the demo UI" (17 Nov 2026). It names a limit of the demo's
  imagery, not a risk claim.

## The detectors on a Modal GPU (27 Nov 2026)

Cloud Run has no GPU in São Paulo and the L4 quota in us-east4 was denied (above), so the detectors still take
60 to 120 s of a scan on the CPU. Owner: try Modal, measuring how long a container takes to come up, to run and
to go away, so latency and cost can be judged. `deploy/modal_detector.py` is a Modal app (`radar-detector`) with
both RF-DETR runs on a GPU; `scan.run_detector` calls it when `RADAR_MODAL_APP` is set and runs the detectors
here otherwise or when the call fails.

- **Bench** (Venda Nova, 500 m, the 4096 px z19 mosaic; each run its own app so billing shows each one; float32):

  | GPU | Runs | Cold, asked → ready | Of which waiting for a GPU | Both detectors | Cost per scan |
  |---|---|---|---|---|---|
  | L4 | 4 | 21 to 102 s | 5 to 86 s | 1.5 s | about US$0.009 |
  | A10G | 3 | 16 to 17 s | | 1.3 s | about US$0.011 |
  | T4 | 3 | 21 to 33 s | | 4.1 to 4.7 s | about US$0.006 |

  With the list `["A10G", "L4", "T4"]` (Modal takes the first one free), three runs all got an A10G: a GPU in
  1.3 to 2.9 s, then 12.8 to 15.3 s to the result, of which 11.1 to 12.6 s was the container's start (imports,
  model load, a first CUDA call). The container was gone 13 to 26 s after the result; US$0.010 to 0.012 a run.
  Model loading, not the GPU, is most of a cold start; the L4's long tail was the wait for a free GPU.
- **Tiles, not the mosaic.** A q95 JPEG of the mosaic (8 MB) found 100 of the 106 hits the raw mosaic gives. The
  scan now sends the Esri tile JPEGs the mosaic was built from (4.7 MB for 500 m) and the container rebuilds the
  same pixels with the same opencv: 106 of 106 hits, positions within 0.3 m, scores within 0.002.
- **Warm-up and stop.** The scan sends a `ping` when it starts, so the container boots while the mosaic and the
  other sources download; `scaledown_window=45` keeps it up until the detect call. The call then asks the
  container to stop at once (`stop_fetching_inputs`), so no idle GPU time is billed after it. With
  `max_containers=1` the next scan's warm-up waited about 15 s for the last container to finish stopping; with 2,
  back-to-back scans got the detectors in 5.1 and 6.4 s.
- **Measured locally** (Mac, `api/server.py` with `RADAR_MODAL_APP=radar-detector`): the detector step took 5.0 to
  6.4 s, of which 1.2 s on the GPU and the rest the tile upload; two scans ended in 19 to 20 s and 32 to 34 s.
  The fallback was tried with a wrong app name, a 2 s timeout and no token: each scan ran the detectors here
  and gave the same hits. Not measured on Cloud Run yet (the upload from São Paulo to Modal's region is the
  unknown).
- The Modal workspace is paid with no free credit; the whole bench cost about US$0.20. The local CPU models still
  load at start-up, so the fallback is ready.

## Rio film: the mosquito's flight rendered in Blender (27 Nov 2026)

The owner asked for a new version of the mosquito visualisation in the style of a reference video (a 3D Miami built
by agents in Blender and rendered in Unreal: each shot opens on a grey clay viewport with coloured labels and cuts
to a golden-hour render, low FPV camera), "high fidelity, but using Rio de Janeiro". It lives in
`prototypes/11-rio/` and does not replace `7-tampa`.

- **A film, not a live scene.** 35.5 s, 1920x1080, 24 fps, seven shots, the mosquito in frame in each: the roof
  and the tank, the chase over Botafogo, the cove (the camera ahead of her, Corcovado and the sun behind), up the
  Sugarloaf cable car, down Copacabana's sand, round the back of the statue, and the 500 m ring. `index.html`
  plays `rio.mp4` and puts the copy on top in HTML, timed from `film.json`, so each number keeps its link.
- **She flies across the whole city** (owner, 27 Nov 2026: "see the mosquito flying for the most beautiful
  parts of Rio"). That is some 8 km, against a study the page quotes in which 90% of recaptured females had
  flown 500 m or less. The last card says it in one new line of copy, "No filme, ela cruza o Rio. Na vida real,
  fica por perto.", above the study. The line is ours and the owner has not read it yet.
- **Built to iterate** (owner, same day: "a good architecture and modular"). `sequence.py` holds the shots in
  order with their lengths; a shot is `shots/<name>.py` with one `animate(rig)`; the rig gives a flight through
  waypoints that lifts itself clear of whatever is below (ray casts) and a camera placed relative to her. The
  world is one module per part in `scene/`. Frames are kept per shot with a stamp of their inputs, so only what
  changed is rendered again.
- **Real:** the relief and coastline (Copernicus DEM GLO-30, one grid of 33 by 25 km so the horizon has Niteroi
  and the Tijuca massif), 36,409 building footprints, the streets, green areas, beaches and the Sugarloaf cable
  car line (OpenStreetMap, four Overpass queries, cached in `source/`), the sun's bearing (250 degrees).
- **Made up:** which wall and roof texture each building gets, lit windows, heights for the 14,914 footprints with no usable levels or height tag (the
  surface model's height over the lowered ground, floored by a guess from the footprint area), trees, cars,
  street lamps, rooftop tanks on small buildings, the statue's shape, the sky. The page's footer says so.
- **No imagery.** No satellite or aerial pixels are downloaded or shown, so the Esri and Google rules do not
  come into it.
- **Surfaces are photographed textures** (owner, 27 Nov 2026: "not forget of textures, beautiful ones"): 16
  Poly Haven sets, all CC0, fetched by `get_textures.py` into `source/textures/` (gitignored, 55 MB). Brick and
  plaster on the walls laid out in metres along each wall, concrete, clay tile and fibre-cement roofs, asphalt,
  pavement, sand, grass, and one rock set greyed towards granite. Only colour and roughness maps are used;
  relief comes from the colour map through a bump node.
- **The sun stands at 11 degrees, not on the horizon.** Lower than that the Corcovado ridge shades all of
  Botafogo, which is what happens there. The hillside roof is still in that shade, so two lamps on the roof
  stand in for the glow of the western sky. The clay pass turns them off.
- **Beaches as relations.** Copacabana and Botafogo are multipolygon relations in OpenStreetMap; the first
  query asked for ways only, so the sand was missing and, being under 0.5 m in GLO-30, was drawn as sea. One more
  small query fetches them, and mapped sand is raised to 1.6 m.
- **The roof is a real footprint** picked by rule (55 to 150 m2, 55 to 125 m up, ground falling away to the
  east, 30 or more neighbours within 60 m), on the hillside west of Botafogo. The film and the page do not name
  the community.
- **Scale and speed are a lens choice.** The mosquito is drawn about 20 times life size (13 cm) so the camera
  can read her, and the chase covers about 440 m in 6 s.
- **Renderer.** EEVEE, about 5 s a frame on an M4, 24 samples. Cycles was not tried. Distance haze is in the
  materials (camera distance), not a volume. Trees are instanced blobs: detailed within 420 m of the chase,
  light ones beyond.
- **Known wrong.** Heights without a tag are a guess. GLO-30 is a surface model, lowered under dense flat
  footprints only. Trees near the camera read as stylised. The statue is lofted forms with no face, shown from behind. Wings are three
  fixed fans, not motion blur. Not checked on a phone.

## "A tampa" as a film (28 Nov 2026)

The owner asked for the landing page as a running video, very close to it, with one change: the cards must not
scroll past, since nobody can read a moving card in a video. They hold still; the next one rises from below and
pushes the last one out, quickly, so each card is still for almost all of its time on screen.

- **Same scene, a clock instead of the scroll.** `prototypes/7-tampa/filme.html` loads the page's own `app.js`;
  `filme.js` sets `window.TAMPA_FILM` first, and `app.js` then reads T (screens scrolled) from a timeline in seconds
  (`KEYS`, monotone cubic, so the camera never stops dead at a key) and skips its scroll smoothing. Without
  `TAMPA_FILM` the page behaves as before. The film always uses the high-quality city and ignores reduced motion.
- **Cards.** The copy is index.html's, without the scroll hint and the CTA's two links, sized for a 1920x1080 frame
  (`filme.css`, one design pixel = `--u`). `CARDS` gives each card's in and out in seconds; when one card's in is
  the last one's out, it pushes it: both move together by half of each height plus a gap, in 0.7 s (cubic in-out).
  A card on its own slides 70 px and fades. Each card holds 4 to 9 s, about the time to read it.
- **The drop plays at its own speed.** Around it the timeline follows `DROP_KEYS` and `DROP_K`, so the drop forms,
  falls and splashes in real time.
- **96 s at 30 fps.** `record.cjs` serves the repo, opens the film in headless Chromium, holds the clock at each
  frame and draws exactly one frame per screenshot (`TAMPA_FILM.manual`), then ffmpeg makes `filme.mp4` (H.264,
  CRF 18). Frames go to `frames/` (gitignored) and a stopped run resumes. In a cloud container with no GPU it took
  about 1 s a frame with three browsers.
- **Credits.** The mosquito model is CC BY 4.0, so the last seconds carry a short credit line under the CTA.

## The path-traced film (`video/`) is computed by code, and stays out of git (28 Nov 2026)

`video/` holds a 50 s film made the way "Cat Garden" and robovac-pov were: a path tracer, a simulation and
synthesised sound written for this film, with the CT-scan mosquito as the only asset (credited on the end card).
No AI image, video or audio models and no photos or recordings, so the film is ours to show. The renders (about
160 MB a cut) and the intermediate frames are gitignored; `video/render.sh` rebuilds them in about 3 to 4 hours
on an Apple M5. The delivered cut sits in `video/out/` of the main checkout. Method, checks and known flaws are
in `video/README.md`.

## The submission video goes in a GitHub release; the film's map tiles go in git (29 Nov 2026)

The final cut is part 1 of the film (77.9 s, ending on "Agora você pode!"), a 1.2 s dissolve and the whole demo
recording: 179 s, 1080p30, about 300 MB. That is over GitHub's 100 MB file limit, so the video stays out of git and
is an asset of the release `film-v1`, with its 720p copy and the demo recording that `video/tools/join.sh` needs.
The code that builds it is in `video/`. The 150 Esri zoom-18 tiles around the example's square (3.5 MB) are
committed in `video/assets/esri18/` so `tools/map.py` runs from a clone (owner, 29 Nov 2026); that is the second
exception to "no Esri pixels in git", after `demo/shared/`. The demo recording's own scripts are not in git yet.

## The repository keeps only the final product, for the jury (29 Nov 2026)

Owner, 29 Nov 2026: delete everything but the final code and the final pages, keep the research but organise it.
Removed from git (all of it stays in the history; the last commit with everything is `ab09525`): the older landing
openings (`prototypes/1-pacific`, `3-flight`, `5-headlines`, `6-mergulho`, `9-radar`), the platform page
(`prototypes/8-el-nino`), Radar Enchentes (`enchentes/`, `api/flood.py`, `prototypes/10-enchentes`), the Blender
film (`prototypes/11-rio`), the landing page as a film (`7-tampa/filme.*`, `record.cjs`), and the scanner's
experiments (`scanner/speed`, `eval` apart from what detector training reads, `eval_review`, `ponds_test`,
`places/landuse_test`, `examples`, the classifier's training scripts). `prototypes/7-tampa/prep.py` now builds the
landing page's data straight from `research/el-nino/capitals/seasons.csv` and NOAA OISST; the output is
byte-identical. The landing page stays at `prototypes/7-tampa/` so the server and the deploy did not change.
Entries above that name removed files describe the repo as it was.

## The landing page moves to `landing/` (29 Nov 2026)

Owner, 29 Nov 2026, after testing the final version: the landing page should not live in a folder called
prototypes. `prototypes/7-tampa/` is now `landing/` and is served at `/landing/`; `/` redirects there. Old links to
`/prototypes/7-tampa/...` (shared or deployed before the move) get a 302 to the same file under `/landing/`. The
`/prototypes/` mount is gone. Entries above that name `prototypes/7-tampa/` mean `landing/`.

## Scan screen: thumbs with their image, a reload resumes, `/care` tries mirrors (29 Nov 2026)

- **Thumbs.** The strip under the scan map showed some close-ups as empty white frames (iPhone, the example and live
  scans): a thumb went in with its CSS background before the crop had loaded. A thumb now goes in only once its
  image has loaded; a crop that fails is left out.
- **Reload mid-scan.** The confirm and scan screens keep the chosen spot in `sessionStorage` (`rd-scan-pending`,
  this tab only, never sent). A load whose hash still names that screen and rounded point (a reload, or iOS Safari
  reloading a dropped tab) goes back to it; the scan screen polls `/scan` for the same rounded point, so the
  server's running job answers and no second scan starts. A page restored from Safari's back/forward cache asks
  `/scan` again at once (a poll frozen mid-flight may never answer).
- **`/care`.** overpass-api.de failed twice before answering. Now it is tried as the scanner does, then
  `maps.mail.ru` and `overpass.kumi.systems` once each (2 min budget); requests for the same point share one
  lookup, and the page tries once more after 4 s before leaving the section out. The scanner's own OSM lookup
  still uses one instance.

## Phones get a 2048 px aerial; a scan survives Safari dropping the tab (30 Nov 2026)

Owner, 30 Nov 2026, on an iPhone: tapping to scan turned the page black (a reload then showed the scan running),
and after leaving Safari during a scan the page came back on the start screen with the scan lost.

- **Black page.** Since 28 Nov a live scan's `aerial.jpg` is 4096 px, 64 MB once decoded, four times the bundled
  example's; the scan screen fades it in from a blur inside the masked, scaled map. On an iPhone that is enough
  for Safari to kill the page. The 29 Nov resume then brought the reloaded page straight back to the same image.
  The server now writes `aerial-2k.jpg` (2048 px) next to `aerial.jpg`, and makes it on request for scans cached
  before it existed. Phones and tablets (coarse pointer or under 960 px wide) load it; a laptop keeps 4096 px.
  The blur stays: the example has run it at 2048 px on iPhones without trouble. Not verified on the device.
- **Scan lost after leaving Safari.** The spot on its way to a scan moves from `sessionStorage` to
  `localStorage` (`rd-scan-pending`, still on the device only, still matched against the address's screen and
  rounded point, 30 min at most): a tab iOS rebuilt after dropping it may come back without its
  `sessionStorage`. A scan that lands while the page is hidden finishes at once instead of waiting for animation
  frames that a hidden tab never gets, and a finished scan is saved as soon as it finishes and whenever the page
  is hidden (`pagehide` does not fire when iOS drops a background tab).

## Area traits say "commonly associated", with the evidence one tap away; cards drag down and survive a lost pointer (30 Nov 2026)

- **Copy.** The heat and low-ground cards on the result screen said where the link held ("in BH, São Paulo, Rio
  and Recife", "in three cities"). They now say the trait "está comumente associado a mais dengue" (owner). Each
  card has a "Ver de onde vem" link that opens a sheet with the per-city partial ρ from
  `research/satellite/05-other-cities.md`, the cities where it did not hold drawn in grey, and for heat the
  seasons with the same sign. The link sits over the card, not inside it: the card is the map-layer button.
- **Landing.** The El Niño card dropped "Três eventos são um padrão, não uma prova" (owner).
- **Cards.** A drag never reached "down", so the agent's "Tratado" and the resident's "Pular" could only be
  pressed. A drag down now decides them. On a laptop a card sometimes stopped following once the cursor went over
  the map, or stuck to the cursor after a release outside the window. Moves and lifts are now read on `window`; a
  move with no button down, a lost pointer capture or the window losing focus ends the drag as a release, and a
  card dragged to the window's edge in its direction is decided there.

## The map loses its fade to black: the masked map layer crashed the iPhone (30 Nov 2026)

After the 2048 px aerial shipped, the owner's iPhone (iPhone18,1, iOS 27.2.1) still showed the black page, now
when a scan landed. No crash or Jetsam report was written for it. The iOS simulator did not crash and showed the
tab at about 130 MB, with or without the ~131 crops: it draws layers with the Mac's GPU and does not count them.
Safari's Web Inspector on the iPhone itself (Layers tab, our scan of 131 places on the result screen) showed 255
layers and 306 MB, of which `div#world` alone took 264 MB; the pins were 0 B each.

`.world` carried a radial `mask-image`, the fade to black around the 500 m circle. The masked, scaled layer seems
to be drawn at the world's own size (1000 px plus the tiles around it, at 3x), not at the 19% it is shown at
(an inference from the numbers, not read from WebKit). On the iPhone, from this Mac's server, the same scan
crashed as it was, held with `.world { overflow: hidden }`, and held with no mask; the owner found the version
without the mask the better looking. The mask is gone on every screen and width (a laptop already dropped it when
zoomed out): the city around the circle shows under the circle's dimmed outside (`.vec .dim`). Heat and low
ground keep their own circular mask; they are small and only on when asked for.

## Phones: a notice before the demo, a crash notice instead of a crash loop, a lighter scan screen (30 Nov 2026)

An iPhone with less memory than the owner's showed Safari's "A problem repeatedly occurred" on the scan screen.
The service logs show the page crashed about a second after the scan screen opened, before any scan data
arrived, and three times in ten seconds: each reload resumed the pending scan (29 Nov) and crashed again. Safari
gives a page no memory figure and no warning before it kills it, so the crash cannot be foreseen; it can be seen
on the next load.

- **Before the demo.** On a phone (coarse pointer, screen's short side under 600 px), the first visit in a tab
  opens "Melhor no computador": the scan's aerial image can be too heavy for a phone's browser. "Continuar
  mesmo assim" goes on; "Ver o exemplo" opens the example.
- **After a crash.** While a phone's page is visible it keeps `rd-open` in `localStorage`; `pagehide` and the
  page being hidden clear it. A load that still finds it follows a crash: the page drops the pending and the
  saved scan (either would crash it again) and shows "O celular não deu conta" instead of resuming, with "Voltar
  ao início" and "Ver o exemplo". A normal reload, a closed tab or a switch to another app clears the marker
  first. On the simulator, with the page's process killed by hand mid-scan, the old page resumed and ended on
  Safari's error after the second kill; the new one showed the notice after the first.
- **Scan screen.** On a phone the radar sweep is hidden (its `will-change` and conic gradient keep layers of
  their own) and the aerial is hidden instead of blurred until its image is ready.

The simulator does not count layer memory (see the entry above), so whether the lighter scan screen alone keeps
that iPhone from crashing is not verified on the device.

## The scanner reads Esri's tilemap: no grey "Map data not yet available" square (30 Nov 2026)

On the owner's phone a scan in a town in the Northeast showed a grey square with a grey circle where the aerial
image should be, and found no pools or water tanks. The scanner picked the zoom from Esri's metadata layer
(`MaxMapLevel`) and fetched the tiles without checking them; where Esri has no picture at a zoom, its tile service
answers with a flat light-grey tile that says "Map data not yet available", and the mosaic, the aerial image and the
detectors got that. The demo's map had the same problem and was fixed on 29 Nov by reading Esri's tilemap (`esriHas`
in `demo/app.js`); the scanner never was.

- **The metadata is wrong both ways.** Probing 39 points (one tilemap request per level each, 30 Nov 2026): Picos
  and Floriano (PI) and most other points probed in Piauí, Ceará and Bahia return no metadata feature, so the
  scanner assumed zoom 18, and the tilemap has neither 19 nor 18 there, only 17: the whole square was grey
  (reproduced at Picos). North of Teresina, points with no metadata do have zoom 19, and central Fortaleza says 18
  and has 19; both lost the detectors for nothing.
- **Now.** `esri_zoom` asks the tilemap for the scan's tile range, from 19 down to 16, and takes the first level
  that has a picture for at least half of the tiles (the metadata level only when the tilemap does not answer). In
  `mosaic`, a tile that is Esri's blank (flat, neutral, about 205 grey) is cut from the nearest of the three levels
  above and enlarged, or left black. The Modal detector, which gets the cached tiles, gets that filled block instead
  of the blank (not run here: no Modal call in these tests). Below zoom 19 the full-screen low-resolution notice (27
  Nov) shows, as before.
- **Checked.** Picos: zoom 17, real imagery, notice shown, through the local server and page. A point north of
  Teresina where the tilemap has 19 for 53% of the square: zoom 19, the rest filled from 18 (blurrier, with a
  visible seam, no grey). Venda Nova (the example) unchanged: zoom 19, 100% of the tiles.
- **Data version 8** (`DATA_V`, and `SCAN_V` in `demo/app.js`): cached scans, which may hold grey squares, run
  again, and a grey scan saved on a device is not reopened.
- **Open.** At zoom 17 (1.2 m/px) only the colour rule runs, and in Picos it marked 4 places that may be roofs; it
  was tuned at 18 and 19. Central Fortaleza now scans at 19 with the detectors, a change from before, on imagery of
  the same source resolution (0.46 m) as Teresina, which already did.

## Phones: the found strip loads only the close-ups it keeps; the landing lets go of its 3D on leaving (30 Nov 2026)

Measured on the owner's iPhone with Safari's Web Inspector, Memory timeline only (with Screenshots on, the
recording crashed). On iOS that chart shows JavaScript and Page for the web process; layers and WebGL textures are
not in it. After the mask came off (entry above), layers were 35 to 55 MB on every screen.

- **Found strip.** When a live scan landed, `landScan` called `addFound` for every place (about 120), and each
  one loaded its 720 px close-up (about 2 MB decoded), though the strip keeps only the last 14. Opened directly,
  the production demo went from about 123 MB to about 280 MB as the scan landed. On a phone only the close-ups
  the strip ends up keeping now load: 14 requests instead of 119 in Chromium's phone emulation. On the iPhone, a
  local scan of 75 places peaked at 186 MB with no spike as it landed (a different spot, so not an exact
  comparison). A laptop takes the same path as before.
- **Landing.** The landing opens the demo in the same tab, and Safari keeps it for "back": entering the demo from
  it started at 178 MB (JS 63.7 MB) against about 123 MB (JS 12 MB) for the demo opened directly. That is the
  likely reason the smaller iPhone crashed a second into the scan screen (entry above). On `pagehide` the landing
  now stops its loop, disposes geometries, materials, textures and the renderer, forces the WebGL context lost,
  stops the Draco workers and drops its references to the city, the Earth and the models; a `pageshow` from that
  cache reloads it. Releasing only the GPU side changed nothing in the chart (172.6 MB, JS 61.7 MB); with the
  references dropped as well, entering the demo from the landing measured 104 MB (JS 33.9 MB, Page 70.1 MB). In
  headless Chrome at phone size, with garbage collection forced, the landing's array buffers went from 18 MB to
  2 MB. This applies on every device: nothing changes on screen, and coming back reloads the landing.

The remaining ideas, not done: small thumbnails made by the server for the strip and lists; the share card using
the full aerial (`BASE + D.image.src`) instead of `aerialUrl`; the entry radar canvas repainting every frame.

## Phones: the landing ends on its last card; the footer opens as a sheet (30 Nov 2026)

On a phone the footer (the Hack Brasil line and the credits) took about 330 px below the last card. A flick's
momentum on the iPhone carried the page to the very end, where the card had slid up over the ring button and the
ring had left the top of the screen, so "Usar minha localização" was hard to reach (owner). Up to 820 px wide the
footer is now a sheet fixed at the bottom, hidden until "Hack Brasil 2026 · Créditos" at the foot of the last card
opens it; × , a tap outside or Esc closes it. The page now ends on the last card, with the ring and the card whole.
Its script is a small classic one in `index.html`, so the sheet works when WebGL fails and `app.js` stops. A laptop
keeps the footer where it was. The owner checked it on the iPhone.

## Search as you type on Google, and the Google key on Cloud Run (30 Nov 2026)

The owner asked to use Google Maps where it makes sense, with a new key from a collaborator, and for search as you
type on Google.

- **Search as you type.** `/suggest` now asks Google Places Autocomplete (New) when the server has a key, and
  Photon when it has none or Google fails. Google's predictions carry no point, so a pick asks the new `/pick`
  (Place Details, `location` only). The page sends a random session token with the typing and the pick: Google
  then bills the session as one Place Details Essentials call (10,000 free a month, then US$5 per 1,000) instead
  of one Autocomplete call per pause in typing.
- **Deploy.** `deploy.sh` passes the Secret Manager secret `google-maps-api-key` as `GOOGLE_MAPS_API_KEY` when it
  exists, which turns on what the 23 Nov section moved to Google. Until now the service ran without a key, so the
  live site was all OpenStreetMap.
- **Not moved.** The listed places and the health units stay on Overpass, and the walking route on OSRM. Google
  has no type for scrap yards or tyre shops, its terms forbid showing its places over non-Google imagery, Nearby
  Search costs US$32 per 1,000 after 5,000 free, and its route optimisation takes 25 stops where a scan has 200.
- **The key.** The collaborator's key was in another Google Cloud project, without the Places API. The live key is
  now one in `radar-dengue-515913` ("Radar Dengue Maps (server)"), restricted to the Map Tiles, Geocoding and
  Places APIs and billed to that project; version 2 of the secret. Checked live on 30 Nov 2026: search as you type,
  the pick, street tiles and place names all from Google.
- **Open.** Google's logo on the map and "powered by Google" under the search results; the owner chose to add
  them later.

## Location refused: a notice that says where to turn it on (30 Nov 2026)

The owner, and one other person, could never use "Usar minha localização" on an iPhone: the demo only ever showed
the toast "A localização está bloqueada". The iPhone had Location Services › Safari Websites set to Never. Then
Safari answers `PERMISSION_DENIED` at once and shows no prompt; with it on, Safari asked and found the owner.

- **A page cannot make the browser ask again.** With location off for sites, or a site refused before, the answer
  is "denied" with no prompt, on iOS and on Android alike. The page can only tell the person where the switch is.
- **Now.** On `PERMISSION_DENIED` the demo opens a full-screen notice (`#locNote`, `locSteps` in `demo/app.js`)
  with the steps for this kind of device, read from the user agent: Safari on iOS (Safari Websites, then the
  site's own setting), another browser on iOS (its entry in Location Services), an in-app browser (open the link
  in Safari or Chrome), Chrome on Android (the site's permission, then the phone's location switch), and a
  computer. Buttons: type an address, or try again; inside another app's browser only typing an address, since
  the location never works there. A timeout or an unavailable position keeps the short toast.
- **Checked.** In the browser pane with a stubbed refusal and spoofed user agents (Safari and Chrome on iOS,
  Instagram on iOS, Chrome and a WebView on Android, a desktop): the right steps show, both buttons work. Not
  checked on a real phone; the iOS and Android setting names were written from memory and the owner's phone is in
  English, so the Portuguese labels may differ slightly.

## Landing: the opening waits for the 3D scene (30 Nov 2026)

- **Before.** A small "carregando a cena…" label sat in the middle while the hero text was already scrollable, so a
  person on a slow connection scrolled through the story over a black screen.
- **Now.** `index.html` adds `html.is-loading`: scroll is locked and the hero's hint shows "Carregando a cena · n de 5"
  with a thin line. The five parts are real (the engine, i.e. three.js and its addons, counted once `app.js` runs;
  the tank and the mosquito models, which also fill their part with their bytes; `city.js`; `water.js`). After the
  first frame has drawn, and at least 0.4 s after navigation so a cached load does not flash, `app.js` removes the
  class: the canvas fades in, "Role para ver ↓" appears, scroll unlocks. After 8 s the "Abrir a demo" button pulses
  and a line under the hint offers the demo. No WebGL, a failed load, or a module graph that never arrives (the
  script's `onerror`) call `sceneFail()`, which unlocks the page and shows the story without the scene.
- **Preload.** The whole module graph, both models and the Draco decoder are preloaded from the HTML, so they start
  in the first milliseconds instead of one import after another; keep the list in sync with the imports. Checked
  that each file is fetched once.
- **Scroll restoration is off.** The story starts from the top on every load, including coming back from the demo
  (which reloads the page); otherwise a restored scroll could leave the page locked mid-story with no loader on
  screen.
- **Checked** in the browser pane on desktop and at phone width, with a local server throttled to about 20 KB/s and
  without throttling (revealed at about 0.65 s). Not checked on a real phone.

## Demo: no strip of close-ups during the scan (30 Nov 2026)

The owner asked to remove the row of close-ups that filled the bottom-left corner of the map while a scan ran
(`#foundStrip`, `addFound` in `demo/app.js`). The count at the top left and the pins popping on the map stay.
The scan screen no longer loads any close-up, so the phone memory fix for that strip (14 crops instead of about
120) is moot. Checked with the bundled example in the browser pane: the scan runs to the result with no errors.
A live scan was not run (no local API).

## Aerial square inside the mosaic (12 Dec 2026)

The demo's aerial square was r + 60 m each side of the centre (`api/server.py` `aerial_square`), but the scanner's
mosaic covered only r + 40 m, rounded out to whole tiles (`scanner/scan.py` `tile_range`). In a scan at
-23.561, -46.656 with r = 500 the square ran 69 px past the mosaic on the east and 63 px on the south;
`write_aerial` resized the shorter crop to 4096 x 4096, stretching `aerial.jpg` by up to about 1.7%, so pins near
those edges sat up to about 19 m off.

- **The mosaic grows, not the square.** Both now read `scan.MOSAIC_MARGIN_M` (60 m). Shrinking the square instead
  would make the demo's frame jump: during a live scan the page frames 2 x (r + 60) m before demo.json arrives
  (`demo/app.js`). The cost is at most one more row and column of tiles (289 tiles instead of 256 at that point).
- **No resize of a non-square crop.** `aerial_crop` always returns 2 x half pixels a side, black where the mosaic
  does not reach (a pixel of rounding at most), so both axes scale alike and `image.side_m` and the pins' x, y hold.
- **Checked** by `api/test_aerial.py` (fake mosaics at three latitudes, zoom 18 and 19, r 300 and 500; dots drawn at
  places near the circle's edge are found in aerial.jpg within 1 px of their pins), which fails on the old
  geometry; and on a real Esri mosaic at the point above (191 px spare on the east, 196 px on the south).
  DATA_V is 9, so cached scans run again.

## Server hardening: static allow-list, bounded caches, security headers, SRI, 502 vs 500, commit (12 Dec 2026)

- **Static files.** `api/server.py` serves from `demo/` and `landing/` only the extensions in `STATIC_EXT` (html, css,
  js, svg, png, jpg, jpeg, webp, ico, glb, woff2: what the two pages load). Anything else is the 404 page, e.g.
  `/landing/prep.py` and the scene build scripts, which were downloadable before. The crawler files in `site/` are
  served by name, so `.txt` and `.xml` stay out of the list.
- **Caches.** Every in-memory cache is an `LRU` (an `OrderedDict` behind a lock): places 2048, address search 1024,
  suggestions 2048, Google picks 2048, routes 64 (a route of 400 stops can be a few MB), city context 512, health
  units 512, gzipped files 256. Before, `_sug_cache` and `_pick_cache` were cleared whole at 2000 and the others grew
  without a limit. Reads use `get()`, not `in` then `[]`, which another thread could break.
- **Headers on every response** (pages, files, JSON, 202, 304, 404, errors): `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: SAMEORIGIN`, and an enforced
  `Content-Security-Policy`. Scripts: this origin, `cdn.jsdelivr.net/npm/three@0.170.0/` only (not all of jsDelivr),
  `'wasm-unsafe-eval'` for the Draco decoder (a `blob:` worker that compiles WebAssembly), and the sha256 of each
  inline script; no `'unsafe-inline'` for scripts. The hashes are read from the HTML files themselves when one
  changes (`csp_header`), so editing an inline script needs no server change. The landing's `onerror` on its module
  script is allowed by its hash with `'unsafe-hashes'`. Styles keep `'unsafe-inline'`: the demo writes `style`
  attributes in its HTML strings. Images: this origin, `data:`, `blob:` (the models' textures), Esri, OpenStreetMap;
  Google's tiles come through `/gmap/`. `frame-ancestors 'self'`, `object-src 'none'`, `base-uri 'self'`.
  `RADAR_CSP_REPORT_ONLY=1` sends it as report-only, if a browser ever breaks on it.
- **Checked** with Playwright (Chromium headless shell, desktop and iPhone 13) on `/`, `/landing/`, `/demo/` (map
  picker opened, base map switched), `/demo/?start=example` and the 404 page: no CSP violation, no console error, the
  3D scene came up. An inline script injected into the demo and an image from another host were refused. Safari
  and Firefox were not run; Safari before 16 lacks `'wasm-unsafe-eval'`, where the Draco models would fail and the
  landing shows its story without the scene (`sceneFail`).
- **Subresource Integrity.** The ten three.js modules carry sha384 hashes on their `modulepreload` tags and in the
  import map's `"integrity"` map, which covers modules reached by relative imports too. Hashes computed from the
  exact jsDelivr URLs. A module changed by one byte stops the scene (checked: the page falls back to `nogl`). The
  Draco decoder (`draco_wasm_wrapper.js`, `draco_decoder.wasm`) has none: `DRACOLoader` fetches it from script,
  and an `integrity` on its `preload` alone would not match that fetch.
- **502 against 500.** Another service failing (Google, Overpass, OSRM, Nominatim, Photon, a map session or tile) is
  an `UpstreamError` or a network error, answered 502 with `{"status": "error", "message": "O serviço de mapas não
  respondeu. Tente de novo em instantes."}` (routes: "O serviço de rotas..."). A bad parameter is `BadParam`, 400.
  Anything else is a bug: 500, logged with its exception type and line, never its message (it may hold a query or a
  point). Before, every exception in a GET was 502, and a `KeyError` from a service's odd answer was 400.
- **Commit in `/health`.** `deploy/deploy.sh` writes a Cloud Build config to a temp file outside the repo (what
  `builds submit --tag` runs, plus `--build-arg RADAR_COMMIT=<short sha>[-dirty]`; `--tag` cannot pass one) and the
  Dockerfile's last stage turns it into `ENV RADAR_COMMIT`. Local runs ask git once at start-up, before the model
  threads: on macOS a fork after torch has loaded killed `git` with SIGSEGV. Otherwise "unknown". A dirty tree
  deploys as before, tagged `-dirty`. `deploy/quick.sh` builds no Docker image; `deploy/push_app.py` sets
  `RADAR_COMMIT` in the image's environment instead.

## Landing: product facts below the story, and no scene on a software renderer (12 Dec 2026)

The scoring harness (run `cgJpWJbx0Fe9`, live link 7.3/10) reads only `/`. The facts it missed (what the product
is, that it is free, how it works, the bundled example, the detector evaluation, the FAQ) were on `/demo/` only.

- **Below the story, in plain page flow** (`.more`, opaque, z-index above the fixed scene): a preview of the bundled
  example, three steps, the FAQ, then the footer. The scroll-driven sections and their beats are unchanged, so the
  camera keys in `app.js` did not move.
- **The example preview** is `demo/shared/aerial-entry.jpg` (already committed, the allowed Esri exception) with
  the example's 104 places within 500 m drawn as an SVG over it (`<use>` per place, x and y in thousandths of the
  image, from `demo/shared/data.js`). No new image with Esri pixels went into git. `tests/test_landing_page.py`
  checks the pins and every count against `data.js`.
- **FAQ.** `<h3>` questions with short answers, mirrored in a FAQPage JSON-LD. The first four are the demo's,
  word for word (the test compares the two JSON-LD blocks); the landing adds "Minha localização fica salva?"
  (`api/README.md`: a point rounded to 3 decimals, about 110 m, no coordinates in the logs) and "Quanto custa?".
  The repo has no licence file, so the answer says the code is public, not open source.
- **Opening.** The hero line now starts with the definition ("O Radar Dengue é um app web gratuito...") and says why
  from above (walls hide backyard pools and water tanks) and what the health agent gets (a walking route). The H1
  stays. A proof line under the buttons gives the example's count. The last card gives the example and detector
  numbers on wide screens; on phones that paragraph is hidden, because the card would cover the ring button again,
  and its link leads to the same numbers in the preview just below.
- **Footer.** Credits and data sources are visible text in the page flow on every screen. The phone sheet behind a
  "Créditos" button (30 Nov 2026) is gone: with the new sections the page no longer ends on the last card. The
  Ministry's dengue page moved from the last card's button row to a text link in the footer.
- **Extracted text.** The scene's DOM (`.stage`, with the floating labels) moved to the end of `<body>`; it is
  fixed and painted at z-index 0, so nothing changes on screen. The chart's SVG labels get a space text node
  between them, and the ring button hidden separators plus an `aria-label`.
- **Software WebGL.** Firecrawl's desktop scrape timed out (408). Reproduced with Playwright's headless Chromium at
  1920×1080: WebGL there is SwiftShader, a frame of the scene took about 2 s, and the endless frame loop kept the
  main thread busy (10 frames in about 20 s; `networkidle` only after 130 s). `app.js` now asks a throwaway context
  off the page for the renderer name before making its own; on a software renderer (SwiftShader, llvmpipe,
  softpipe, "Basic Render") at 820 px or wider it calls `sceneFail("")` and stops without an error, so the story
  shows as text (`nogl`, the empty spacer screens collapsed). Measured after: `networkidle` in about 1 s, no
  console message. Phone-sized windows keep the scene: about 0.6 s a frame there, and the judges' phone scrape
  finished with it. `?dev` keeps the scene everywhere, for the headless screenshots.

## No phone notice before the demo (12 Dec 2026)

The owner removed "Melhor no computador", the notice a phone saw once per tab before the demo (30 Nov 2026,
"Before the demo" above). Nobody uses the app for real yet, and the three link judges of the scoring run on
`/demo/` (8nxDQvnkYn81) read the notice, and its text in the page's HTML, as the product admitting it does not
work on a phone. The phone now starts like a computer. The notice after a crash stays: without it a reload
resumes the scan that crashed the page, in a loop. The real fix, a smaller aerial image on a phone, is not done.

## Second judge round: abuse limits, client key, escaping, the example's date (12 Dec 2026)

Acting on scoring runs mRWzFLn5qw5R (repository) and 8nxDQvnkYn81 (the live `/demo/`).

- **Limits on every endpoint that reaches a third party.** A new `/care` lookup and a `POST /route` cache miss
  now take token buckets (20 and 30 a minute per client, 120 and 200 in all), and at most 8 care lookups run at
  once. Cached answers and polls never count, so the page's own polling is unaffected. Route points must be finite
  and in range.
- **The client key.** `client_of` took the CDN branch when the rightmost `X-Forwarded-For` entry was a known proxy
  *or* when the request carried `Fastly-Client-IP`. A direct caller to the run.app address could send that header
  with a forged `X-Forwarded-For` and pick its own key (the judge confirmed it live). The branch now triggers on
  the rightmost entry alone; `Fastly-Client-IP` is only a value inside it. The first deploy of this showed
  `client: direct` through the public address: Firebase Hosting now reaches Cloud Run from Google's own service
  ranges (66.102.0.0/20 in the request log), not Fastly's, so every visitor shared one key until those ranges
  joined `PROXY_NETS` (the front-end and fetcher blocks of goog.json that are not in cloud.json; not the whole
  difference, which also lists ISP blocks of real users). `/health` shows `client` and `xff` to check it after a
  deploy, and `RADAR_CLIENT_HOPS` pins the entry if the egress moves again.
- **Ingress stays open, on purpose.** The judge suggested restricting Cloud Run ingress so only Firebase Hosting
  reaches the service. Firebase Hosting's rewrite to Cloud Run needs the service public
  (`--allow-unauthenticated`, ingress `all`), and Hosting cannot add a secret request header the server could
  check. So the run.app address stays reachable, and the limits rely on the unforgeable key above plus the
  limits in all. Jobs and limits also stay in memory, with one instance: no Firestore or Memorystore.
- **The 302 on `..%2f` paths.** `/demo/..%2f..%2fapi/server.py` answered 302 to the run.app host. That redirect
  comes from Google's front end before the request reaches the service (no trace header): Hosting decodes `%2f`,
  and the front end resolves `..` with a redirect. It cannot be changed from the app; the redirect's target
  answers the site's 404. Inside the app, any path with a `..` segment now answers the 404 page, and every
  redirect the server sends is a same-host path, never an absolute URL built from `Host`.
- **The example's date.** The bundled example is a stored scan, but after the confirm screen it looked live and
  the end report said "Roteiro · <today>". `data.js` now carries `built` (written by `api/build_example.py`;
  2026-11-19 was added by hand, the day it was last built, since a rebuild needs the cached Esri tiles), and the
  result, deck and end screens and the supervisor text say "Exemplo salvo em 19 nov 2026" while it is open. A
  label, not a caveat note. Live scans keep today's date.
- **Escaping.** Every template in `demo/app.js` that shows scan or API data goes through one tagged helper,
  `h```, which escapes each interpolation; URLs pass `safeUrl()`.
- **CI.** pip-audit now fails the build on a finding (it was report only). Both lock files are clean today.
- **Smoke check.** `deploy/smoke.sh` runs at the end of `quick.sh` and `deploy.sh`: `/health` must report HEAD's
  commit, and the example and one cached scan must load. It never starts a scan (GeoSampa and Esri stay untouched).
- **Contract.** `docs/scan.schema.json` describes the scan payload; a stdlib checker in
  `tests/test_scan_schema.py` validates the bundled example against it, without adding jsonschema.
- **Legacy colour pipeline.** Moved from `scanner/scan.py` to `scanner/legacy.py` behind `colour_sites()`, with
  identical outputs; `scan.py` imports it lazily because the Modal image copies `scan.py` alone.
- **Not done, on purpose:** the judge's suggested note "detecção completa só no exemplo, SP e RJ" on `/demo/`. It
  is false: the detectors run wherever zoom-19 imagery exists; São Paulo and Rio only switch to the municipal
  orthophotos. Splitting `api/server.py` and `demo/app.js` into modules, installing from hashed lock files, a
  Makefile and a stricter CSP wait for the owner.

## Third judge round: headings with text, one persona text per element, the example's two dates, field notes on the landing (12 Dec 2026)

Kept in step with the slide deck as updated on 12 Dec 2026.

- **No empty heading in the served HTML.** `#h-result` and `#h-deck` reached crawlers empty, filled only by
  `app.js`. They now carry the resident's text for the bundled example ("104 lugares para checar", "1 de 10"),
  which `app.js` overwrites as before. `#endPad` holds a placeholder `#h-end` ("Seu plano") so the end section's
  `aria-labelledby` points at a real heading until `renderEnd` replaces it.
- **One text per element, the agent's in an attribute.** The pairs `<span data-for="resident">` / `<span
  data-for="agent" hidden>` inside headings, buttons and list items made extractors read both texts glued ("É
  este o seu ponto? É este o seu ponto de partida?"). The HTML now holds the resident's words only (the default
  persona) and the agent's in `data-agent`; `syncPersonaText` keeps the resident's words on the element and swaps
  `textContent` both ways. No hidden duplicate is left, so there is nothing to hide from screen readers.
  `data-for` stays only for elements of one persona (`#listBtn`, agent only, `hidden` and `aria-hidden`).
- **The example's two dates, named.** "Exemplo salvo em 19 nov 2026" next to an aerial image of 25 dez 2025 read
  as inconsistent. The label now says what each date is: "Exemplo de Venda Nova, BH · varredura de 19 nov 2026 ·
  imagem de 25 dez 2025"; plans, the end report and the supervisor text use "exemplo · varredura de … · imagem de
  …", and the supervisor sheet says "O roteiro do exemplo". The example was not rebuilt: its numbers match the
  deck (104 places within 500 m: 24 pools, 39 water tanks, 41 listed; 13,2 km route; 4 days of one agent),
  checked in `data.js` and in the running demo. `data.js` holds 106 sites and a 106-stop route; the page keeps
  the 104 within 500 m of the centre and routes those.
- **Field notes on the landing.** A section "Onde estamos" (`#onde-estamos`, before the FAQ) carries the deck's
  two sentences word for word: the walking routes tested by the team, agents using them from January to March as
  the next milestone, and the conversations with endemic-disease specialists, people linked to the Health
  Ministry and health agents, who asked not to be named. No names, no usage metrics, no field results beyond
  that. The section's eyebrow, heading and card titles are ours.

## English, behind a PT · EN switch (14 Dec 2026)

- **Letters, not flags.** A flag names a country, not a language, and Brazilian Portuguese is not Portugal's.
  The switch reads "PT · EN" in the style of each page: at the right of the landing page's top button (under it on
  a phone) and in the demo's top bar (on a phone, the start screen only, where the bar has room).
- **Which language.** `?lang=pt|en` in the address, else the last choice (localStorage, shared by the two pages),
  else English, the default (owner, 14 Dec 2026). Switching reloads the page, so no script re-renders text in
  place.
- **Portuguese stays the source.** The markup is not duplicated: `demo/lang.js` swaps an element's innerHTML,
  a text node or an attribute when it matches a key in `landing/en.js` or `demo/en.js`. Scripts pick text with
  `T('pt', 'en')`; text from the API and the bundled example goes through `tr()`, the same table. Translations are
  written by hand, not machine translation at load.
- **The Health Ministry's guidance is not translated.** It is quoted verbatim, so in English it stays in
  Portuguese, marked `lang="pt-BR"`, under one line saying it is the official guidance quoted in Portuguese.

- **Docs and code in English too** (owner, 14 Dec 2026). `README.md` and `site/llms.txt` are now English; the
  README's El Niño chart is `three-measures.png`, and `chart.py` still draws the Portuguese one. The scanner's
  Portuguese names went: `KINDS` uses `label`/`check` with English text (also the CSV columns and the KML), the
  context block is `meta["context"]` with an English `summary` and level words, and `MESES` is `MONTHS_PT`, whose
  values the page still translates. `DATA_V` is 10, so older cached scans run again. Left in Portuguese: the film,
  quotes from Portuguese sources, the Ministry's guidance and the meta tags that crawlers read before any script.

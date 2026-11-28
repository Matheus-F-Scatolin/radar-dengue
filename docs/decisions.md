# Decisions

Log of choices made while building. Newest section last.

## Split from Dengue Alert (16 Nov 2026)

- **Why a new repo.** The idea changed. Dengue Alert was a data story about Belo Horizonte's 2024 season with a
  frozen demo. Radar Dengue is a tool: share your location and see the possible breeding sites and area risk
  traits within 500 m. Keeping both in one repo mixed two products.
- **Name:** Radar Dengue (`radar-dengue`), chosen by the owner.
- **What came over:**
  - `scanner/`: `scan.py` and `context.py` from `analyses/foci-scan/`, with paths and the User-Agent updated.
    The Esri tile cache was copied locally (gitignored), so BH scans reuse tiles instead of downloading again.
  - `research/el-nino/`: the El Niño and dengue analysis (old analyses A and E), plus a new `build.py` that
    makes the season table and chart. This is the evidence for the why-now.
  - `research/satellite/`: the write-ups of the satellite studies (detector, foci vs cases, hotspot
    hypotheses, trees and streams, other cities), without scripts or data.
  - `docs/narrative.md`: the why-now (El Niño, Health Ministry projection and sources), the Ministry's
    verbatim guidance, the principles, and what the scan can and cannot claim.
- **What stayed behind** in dengue-alert (github.com/Matheus-F-Scatolin/dengue-alert, private): the website and
  demo frozen on BH week 9 of 2024, designs B and C, the snapshot data and number checker, and the BH analyses
  (season replay, where it starts, six epidemics, 2019 vs 2024, forecast backtest), plus all scripts and data of
  the satellite studies. Look there when a write-up mentions a file that is not here.
- **Landing page:** starts from zero. Nothing of the old site's code was copied; the old palette and principles
  are described in `docs/narrative.md` as an option.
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

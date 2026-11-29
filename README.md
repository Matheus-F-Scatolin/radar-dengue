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
| Landing page (`prototypes/7-tampa/`) | "A tampa", in three.js (20 Nov 2026). |
| Deploy | Cloud Run, one service for the pages and the API (`deploy/`, 26 Nov). Esri imagery and the public OSRM, Nominatim and Photon servers are for the prototype only. |

## Repository

| Path | What |
|---|---|
| [`scanner/`](scanner/README.md) | `scan.py LAT LON --radius 500`: candidate breeding sites plus area context (heat, low ground). Outputs JSON, CSV, KML, a map, a gallery and a context figure. Also the detectors (`detector/`, with their training code), the crop classifier (`classifier/`) and the places lookup (`places.py`). |
| [`api/`](api/README.md) | Local server for the demo: `/scan` with live progress, `/route`, `/suggest` (search as you type), `/place`. Also serves `demo/`. Privacy rules for the shared location are in its README. |
| `demo/` | The app: share a location (GPS, address or map), watch the radar scan, browse the places, or get the agent's worklist and route. |
| `prototypes/7-tampa/` | The landing page, "A tampa" (three.js), and the scripts that build its scene and data. |
| [`research/`](research/README.md) | Index of the studies behind the claims: what each asked, what it found, the script that rebuilds it. |
| [`research/el-nino/`](research/el-nino/README.md) | El Niño and dengue: Belo Horizonte over 17 seasons and the 27 capitals (`capitals/`), the evidence for the why-now. |
| [`research/satellite/`](research/satellite/README.md) | What satellite imagery can and cannot say about dengue, tested in BH, São Paulo, Rio, Recife and Campinas. |
| [`video/`](video/README.md) | The submission film: a path tracer, simulation and synthesised sound written for it (macOS, Metal), joined to the demo recording. The videos are not in git; the submission video is in the GitHub release [`film-v1`](https://github.com/Matheus-F-Scatolin/radar-dengue/releases/tag/film-v1). |
| [`docs/narrative.md`](docs/narrative.md) | The story, the why-now sources, the Health Ministry guidance (verbatim), what the scan may claim. |
| [`docs/decisions.md`](docs/decisions.md) | Why things are the way they are, newest last. |

This repo was split from **dengue-alert** (private), which keeps the original BH data-story website and the
full analysis code. See `docs/decisions.md`.

## How it is built

Five parts, each with its own tools. Every number below names where it was measured; the full records are in
[docs/decisions.md](docs/decisions.md).

### The whole system

```mermaid
flowchart TB
  subgraph Browser["Browser"]
    direction LR
    L["Landing page<br/>prototypes/7-tampa<br/>three.js"] -- "Ver os meus 500 m" --> D["App<br/>demo/<br/>plain HTML, CSS, JS"]
  end
  subgraph CR["Google Cloud Run, São Paulo"]
    direction LR
    API["api/server.py<br/>Python standard library"] --> SC["scanner/scan.py<br/>OpenCV, rasterio, pysheds"]
    API <--> GCS[("Scan cache<br/>Cloud Storage")]
    SC -. "if Modal fails or is off" .-> CPU["RF-DETR detectors<br/>PyTorch on the CPU"]
  end
  subgraph MO["Modal"]
    GPU["RF-DETR detectors<br/>PyTorch on a GPU<br/>A10G, L4 or T4"]
  end
  subgraph OPEN["Open data and map services"]
    ESRI["Esri World Imagery"]
    PC["Planetary Computer<br/>Sentinel-2, Landsat,<br/>Copernicus DEM, WorldCover"]
    OSM["OpenStreetMap<br/>Overpass, Photon, OSRM"]
    REG["Business registers<br/>PBH, Overture"]
    GM["Google Maps<br/>street map, geocoding"]
  end
  D -- "rounded point only" --> API
  SC -- "tiles of the scan area" --> GPU
  CR --> OPEN
```

The exact spot a person shares never leaves the browser: the server sees a rounded point and logs no coordinates
([api/README.md](api/README.md)).

### One scan

A scan reads several sources. None needs another's result, so they run at the same time in threads; the
aerial mosaic and the detectors run on the main thread meanwhile. Places stream to the app as each source ends.

```mermaid
flowchart TB
  P(["A point and a 500 m radius"]) --> M
  P --> S2 & OV & PL & CX
  subgraph Main["Main thread"]
    M["Aerial mosaic, zoom 19<br/>Esri, or GeoSampa / IPP Rio orthophotos"] --> DET["Two RF-DETR Small detectors<br/>pools, water tanks"]
  end
  subgraph Threads["Threads, at the same time"]
    S2["Ponds<br/>Sentinel-2 water index"]
    OV["Tyre shops, scrap yards,<br/>building sites<br/>OpenStreetMap"]
    PL["Business registers<br/>PBH, Overture"]
    CX["Area context<br/>Landsat surface heat<br/>DEM low ground near streams (pysheds)"]
  end
  DET & S2 & OV & PL & CX --> J["Places to check + area traits"]
  J --> R["Walking route for the health agent<br/>OSRM"]
```

Without the detector weights, the scan falls back to a colour pipeline with a RemoteCLIP crop classifier
([scanner/classifier](scanner/classifier/README.md)). Running the sources together took a fresh scan through the API from about 110 s to 43 s (Mac, 26 Nov 2026).
Overpass (OpenStreetMap) is now the stage that sets the time.

### The detectors: training, and making inference fast

```mermaid
flowchart LR
  subgraph Train["Training (once, on a Mac)"]
    U["UFMG BH-Pools and<br/>BH-WaterTanks<br/>512 px tiles, 0.28 m/px"] --> T["RF-DETR Small<br/>PyTorch Lightning on Apple MPS<br/>one model per class"]
  end
  T --> W[("Weights<br/>GitHub release<br/>detector-weights-v1")]
  W --> MAC & MOD & RUN
  subgraph Where["Where a scan runs them"]
    MAC["Mac, Apple GPU (MPS)<br/>float16 inference snapshot<br/>2.1 s"]
    MOD["Modal GPU (A10G first)<br/>float32<br/>1.3 s + about 15 s cold start"]
    RUN["Cloud Run CPU, 8 vCPU<br/>float32<br/>60 to 120 s"]
  end
```

Times are for both detectors on a 500 m scan. Pools: AP50 0.94 on our UFMG test split; water tanks: 0.68
([scanner/detector/README.md](scanner/detector/README.md)).

What we did to make inference faster, and what it bought:

| Technique | Where | Effect | Measured |
|---|---|---|---|
| **float16 inference snapshot** (rfdetr's `inference(dtype=float16)`) | Apple GPU | 3.5x faster (7.4 s to 2.1 s); pools identical (448 of 448), water tanks 247 of 248 kept plus 4 new | 12 runs, 6 places × 2 sizes, 26 Nov 2026 |
| **Skip windows outside the scan circle** | everywhere | about 13 to 15% fewer 512 px windows, same hits | same bench |
| **Batches of 8 windows** | everywhere | 16 and 32 moved a pool and a tank in float16, so 8 stays | same bench |
| **The detectors on a Modal GPU** (`deploy/modal_detector.py`) | Cloud Run → Modal | 1.3 s of inference on an A10G against 60 to 120 s on Cloud Run's CPU; about US$0.01 per scan | 3 to 4 runs per GPU type, 27 Nov 2026 |
| **Warm-up at scan start** | Modal | the scan pings the container when it starts, so the about 15 s cold start overlaps the downloads | local API with Modal: detector step 5.0 to 6.4 s |
| **Send the tiles, not the mosaic** | Modal | 4.7 MB of original Esri JPEGs; the container rebuilds the same pixels: 106 of 106 hits (a re-encoded mosaic lost 6) | 27 Nov 2026 |
| **First CUDA call at load, stop right after the call** | Modal | the kernel set-up is not paid inside a scan; no idle GPU time is billed after it | 27 Nov 2026 |
| **CPU fallback** | Cloud Run | no token, no free GPU within 60 s, or any error: the same models run on the CPU with the same hits | tested with a wrong app name, a 2 s timeout and no token |

Tried and not adopted: bfloat16 (lost water tanks), Core ML and ONNX (no gain over float16 on the Apple GPU, or slow
to load), larger windows and a smaller overlap (both lost tanks). A Cloud Run GPU was not possible: none in São
Paulo, and the L4 quota request in us-east4 was denied (27 Nov 2026).

### The landing page

```mermaid
flowchart LR
  subgraph Assets["3D assets (Blender, headless Python)"]
    B1["build_scene.py<br/>water tank, lid, slab"] --> G1[("tampa.glb")]
    B2["build_mosquito.py<br/>micro-CT scan of a female<br/>Aedes aegypti (CC BY 4.0)"] --> G2[("mosquito.glb")]
  end
  subgraph Data["Numbers"]
    R["research/el-nino/capitals<br/>InfoDengue + NOAA ONI"] --> PR["prep.py"] --> DJ[("data.js")]
    SST["NOAA OISST<br/>sea surface temperature"] --> PR
  end
  G1 & G2 & DJ --> APP["app.js<br/>three.js 0.170 from a CDN<br/>city.js: the neighbourhood, procedural<br/>water.js: the Earth and the water"]
  APP --> PAGE["prototypes/7-tampa/<br/>the scroll plays the story"]
```

No build step and no framework: plain HTML, CSS and an ES module, served by the same Python server.

### The film

```mermaid
flowchart LR
  subgraph Engine["Engine written for the film (macOS)"]
    W["world.h<br/>the yard, the house, the hospital,<br/>built in code"] --> SIM["sim.h<br/>simulation at 480 Hz<br/>cat, mosquito flight, camera"]
    SIM --> PT["render.metal<br/>path tracer, hardware ray tracing<br/>on the Apple GPU"]
    PT --> HOST["main.mm (Objective-C++)<br/>denoiser, camera effects"]
  end
  CARDS["cards.py<br/>title cards as HTML,<br/>shot with Playwright"] --> FF
  MAP["map.py<br/>real Esri aerial image,<br/>the 500 m ring and pins"] --> FF
  SIM -- "timeline of events" --> AUD["audio.py<br/>all sound synthesised<br/>numpy, scipy"]
  HOST --> FF["ffmpeg"]
  AUD --> FF
  DEMO["Demo screen recording<br/>Playwright + Chromium,<br/>narration by ElevenLabs<br/>text-to-speech"] --> JOIN["join.sh"]
  FF --> JOIN
  JOIN --> REL[("Submission video<br/>GitHub release film-v1")]
```

The film's picture and sound use no AI image, video or audio models and no footage; the narration of the demo
recording is the one AI voice. The only outside pixels are the mosquito scan and the Esri aerial image
([video/README.md](video/README.md)).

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

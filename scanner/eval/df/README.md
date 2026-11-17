# Distrito Federal: detector eval slice

Part of the detector eval set (`../SPEC.md`). Silver labels by `claude-opus-5-5` from contact sheets; a
human has not audited them yet.

## Source

- **Imagery:** GDF aerial orthophoto mosaic, flight **2015** (Geoportal DF / IDE-DF, SEDUH; produced for
  Codeplan/Terracap). ArcGIS ImageServer
  `https://www.geoservicos.ide.df.gov.br/arcgis/rest/services/Imagens/FOTO_2015/ImageServer`
  (service description: "Serviço de imagem do mosaico de fotos aérea do vôo de 2015", copyright text "FOTO 2015").
  Portal: https://www.geoportal.seduh.df.gov.br/
- **Native resolution:** 0.24 m, RGB, SIRGAS 2000 / UTM 23S (EPSG:31983).
- **How it is fetched:** `exportImage` with `bboxSR=imageSR=3857`, bilinear resampling, PNG, on the zoom-19
  window grid (`common.window`, 0.287 m/px at this latitude), 1024 px chunks, cached in `images/cache/`,
  through `common.Budget` (0.5 s throttle).
- **Licence:** Codeplan's Ouvidoria answered an e-SIC request (filed 8 Jan 2018) that the GDF orthorectified
  aerial photos of 2009, 2013, 2014 and 2015 "são de domínio público e podem ser utilizadas tanto para
  derivação de novos mapas quanto para base de mapeamentos locais" (are public domain and may be used both
  to derive new maps and as a base for local mapping). Recorded at
  https://wiki.openstreetmap.org/wiki/Pt:GeoPortalDFBrasilia (OSM uses it as an approved imagery source).
  The Geoportal itself shows no separate licence page that I found. Attribution used here: "Ortofoto 2015,
  GDF / Codeplan / SEDUH (Geoportal DF)".
- **Why 2015 and not newer:** the server also has `FOTO_2016` (0.10 m, full DF), `FOTO_AEREA_2023` and
  `FOTO_AEREA_2024` (0.08 m). The 2023/2024 services cover only some sectors (none of the four windows;
  2023 returned a server error), and the public-domain statement above names 2015 but not 2016, so 2015 is
  the one with a recorded licence. 2016 at 0.10 m would be the next thing to try if the licence is confirmed.
- **Capture year:** 2015 (dry season by the look of the grass). Objects may have changed since.
- **Requests:** 64 counted by `common.Budget` (probes of the 2015/2016/2023/2024 services and of candidate
  centres, 16 for the first overview pass, 8 for the final windows), plus about 21 metadata/catalogue calls
  made with curl while finding the service. About 85 in all, far below the 3,000 cap. A rerun of `build.py`
  with the cache present makes 0 requests.

## Neighbourhoods (250 m half-side windows)

| id | centre (lat, lon) | form | why |
|---|---|---|---|
| `solnascente` | -15.8225, -48.1340 | informal settlement, dense periphery | Sol Nascente, one of the largest informal areas in Brazil; dense self-built houses, bare-earth lanes |
| `ceilandia` | -15.8000, -48.1120 | low-rise, low/middle income | Ceilândia Norte, planned lots fully built over, little vegetation |
| `lagosul` | -15.8600, -47.8650 | high-income houses with pools | Lago Sul; a pool in most backyards |
| `asasul` | -15.8115, -47.8985 | vertical, modernist | Asa Sul superquadra (SQS 300s): slab blocks on pilotis in green space |

Each window was checked on a downscaled overview before labelling (the first Ceilândia centre fell on the
commercial centre and the first Lago Sul centre on the lake; both were moved).

## Counts

### Candidates (every detector hit; Lago Sul had 123 hits, a seeded random 60 kept)

| neighbourhood | hits | labelled | pass filter | pool | water_tank | tarp | roof | solar_panel | vehicle | other | unsure |
|---|---|---|---|---|---|---|---|---|---|---|---|
| solnascente | 9 | 9 | 9 | 1 | 0 | 4 | 0 | 0 | 2 | 0 | 2 |
| ceilandia | 16 | 16 | 7 | 1 | 1 | 5 | 5 | 0 | 0 | 0 | 4 |
| lagosul | 123 | 60 | 55 | 55 | 0 | 0 | 0 | 1 | 0 | 2 | 2 |
| asasul | 9 | 9 | 3 | 0 | 3 | 1 | 2 | 1 | 0 | 2 | 0 |
| **total** | 157 | **94** | **74** | **57** | **4** | **10** | **7** | **2** | **2** | **4** | **8** |

No `sports_court`, `other_water` or `shadow` labels. Confidence: 61 high, 14 medium, 19 low.

**Candidates that pass the scanner's filter (74):** 55 pool, 2 water_tank, 9 tarp, 2 vehicle, 1 solar_panel,
1 other, 4 unsure. So 57 of 74 (77 %) are real pools/tanks, but that is driven by Lago Sul (53 of 55 passing
hits there are pools). Outside Lago Sul only 4 of 19 passing hits are a pool or tank (an above-ground pool in
Sol Nascente, a backyard pool and a roof tank in Ceilândia, a roof tank in Asa Sul). The rest are blue tarps,
blue vehicles, blue roof patches and unsure small blue objects.

**Filtered out (20):** 7 roof, 4 unsure, 3 other (2 are asphalt road), 2 pool, 2 water_tank, 1 tarp,
1 solar_panel. The filter drops 2 real pools in Lago Sul (one is the dark-blue L-shaped pool c029, whose duplicate c030 passed).

**Duplicates:** `common.candidates` dedupes pools and tarps separately, so one object can appear twice, once
from the cyan mask and once from the blue mask. Seen 6 times: lagosul c026/c027, c029/c030, c037/c038,
c049/c050, c058/c059 and ceilandia c001/c002. Counting unique objects, 53 real pools/tanks pass, not 57.

### Tiles (30 random 30 m tiles per neighbourhood, 120 in all; all `image_ok` = yes, `other_water` = no)

| neighbourhood | pools | tiles with a pool | water tanks | open tanks | tarps |
|---|---|---|---|---|---|
| solnascente | 0 | 0 | 19 (all low confidence) | 0 | 0 |
| ceilandia | 0 | 0 | 15 | 0 | 1 |
| lagosul | 12 | 9 | 1 | 0 | 0 |
| asasul | 0 | 0 | 0 | 0 | 0 |

## What was hard

- **Water tanks at 0.24 m native / 0.29 m on the grid.** A 500-1,000 L caixa d'água is about 1.2 m across,
  4 pixels. In Sol Nascente and Ceilândia many small dark or blue round blobs on roofs are probably tanks,
  but they could also be dishes, bins or roof debris. Tile tank counts there are low confidence and should
  be read as "round blobs consistent with a tank". Whether a tank is open cannot be seen at this resolution;
  `tank_open` is `unsure` for every tank candidate and no open tank was counted in tiles.
- **Blue tarp vs blue roof vs blue box.** In the periphery most detector hits are small blue rectangles on
  roofs or in yards. A folded or wrinkled texture was read as `tarp`; flat uniform strips as `roof`; the
  rest went to `unsure`.
- **Pools are easy in Lago Sul.** Even pools under tree shade or with dark water were clear. One greenish
  pool (c051) and one dark strip next to a house (c060) were less certain.
- **Superquadras:** the tiles are almost all canopy, lawns, roads and slab roofs; the only hits are rooftop
  tanks, a painted logo and roof equipment. Tanks on roofs of the slab blocks are mostly hidden or too
  small, so the tile counts there (0) probably miss some.
- **Image edges:** a few crops at the window edge are partly black (padding), e.g. lagosul c004, ceilandia
  c001/c002/c006.

## Files

- `build.py`: fetch, candidates, crops, tiles, contact sheets. Writes empty label columns and keeps labels
  already in the CSVs (matched by id), so it can be rerun safely.
- `candidates.csv`, `tiles.csv`: columns as in `common.py`, labeller `claude-opus-5-5`.
- `images/` (gitignored): `cache/` (server chunks), `mosaic_*.jpg`, `overview_*.jpg`, per-object crops,
  `sheet_*_cNN.jpg` (3x3 candidates) and `sheet_*_tNN.jpg` (2x2 tiles).

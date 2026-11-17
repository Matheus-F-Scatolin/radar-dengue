# São Paulo: detector eval slice

Follows `../SPEC.md`. Labels are silver labels made by `claude-opus-5-5` looking at contact sheets. A human
should audit a sample before any number here is quoted.

## Imagery

| | |
|---|---|
| Source | Prefeitura de São Paulo, GeoSampa, layer `ORTO_RGB_2020` ("Ortofoto 2020 – PMSP RGB") |
| Service | GeoServer WMS 1.3.0, `https://raster.geosampa.prefeitura.sp.gov.br/geoserver/geoportal/wms` |
| CRS | Layer advertises only EPSG:31983, but GeoServer reprojects on request; asked directly in EPSG:3857 on the zoom-19 window grid (`common.wms_mosaic`), no local reprojection |
| Capture | Aerial survey flown June to August 2020 (Secretaria da Fazenda with SMUL) |
| Native resolution | 10 cm per the survey's technical certificate; served here at zoom 19, about 0.274 m/px |
| Licence | Creative Commons Attribution-ShareAlike 4.0 (CC BY-SA 4.0) |
| Licence URL | https://prefeitura.sp.gov.br/web/licenciamento/w/licen%C3%A7a-para-uso-de-dados-do-geosampa |
| Attribution | "Prefeitura de São Paulo / GeoSampa, Ortofoto 2020" |
| Requests used | 25 in all: 20 GetMap chunks by `build.py` (4 per window, 1024 px chunks; 4 more for a moved Jardim Europa window), plus 5 by hand to find the layer (2 GetCapabilities, 2 test GetMaps, 1 TLS check). Throttled 0.5 s, cap 3,000 (`common.Budget`) |

Licence text, from the page above: the GeoSampa data are released under CC BY-SA 4.0, which allows "livre
utilização e reprodução das informações" with credit to the source, and derived results shared under the same
terms. The WMS capabilities also state `Fees: NONE`, `AccessConstraints: NONE`. Sources for the capture dates:
https://gestaourbana.prefeitura.sp.gov.br/?p=41086 and the 2020 survey's technical certificate on GeoSampa's
metadata catalogue (GeoNetwork record `892c862e-f564-4b1c-a3d0-9d28052e5d58`).

The layer `MOSAICO_ORTO_RGB_10CM_20CM` on the same server returned an identical test image, so it is probably the
same 2020 survey where it exists. Not used.

TLS: Python's default CA store here lacks the server's chain (Sectigo Public Server Authentication Root R46),
so `build.py` verifies against `certifi` instead. Verification stays on.

## Neighbourhoods

Window: 250 m half-side, about 1,827 × 1,827 px. Each centre was checked on a downscaled overview.

| Code | Name | Centre (lat, lon) | Why |
|---|---|---|---|
| `paraisopolis` | Paraisópolis | -23.6145, -46.7275 | Informal settlement: dense self-built favela, south-west zone |
| `itaimpaulista` | Itaim Paulista | -23.5005, -46.3995 | Low-rise self-built periphery, east zone, ceramic and fibre-cement roofs |
| `jdeuropa` | Jardim Europa | -23.5790, -46.6775 | High-income detached houses with pools. South-east corner reaches the Itaim Bibi towers |
| `republica` | República | -23.5440, -46.6420 | Vertical centre: towers, Praça da República, deep building shadows |

The first Jardim Europa centre (-23.5785, -46.6845) landed on Av. Faria Lima with many towers. It was moved
about 700 m east before labelling.

## Counts

Detector hits per window: 21, 23, 34 and 9. All are below 60, so every hit is a candidate (87). Tiles: 30 per
window (120).

### Candidates, label by neighbourhood

| label | paraisopolis | itaimpaulista | jdeuropa | republica | total |
|---|---|---|---|---|---|
| pool | 6 | 2 | 27 | 1 | 36 |
| water_tank | 2 | 1 | 0 | 0 | 3 |
| tarp | 2 | 0 | 1 | 3 | 6 |
| roof | 5 | 13 | 4 | 1 | 23 |
| vehicle | 0 | 2 | 0 | 0 | 2 |
| shadow | 0 | 1 | 1 | 0 | 2 |
| other | 0 | 1 | 0 | 0 | 1 |
| unsure | 6 | 3 | 1 | 4 | 14 |
| **total** | 21 | 23 | 34 | 9 | 87 |

Confidence: 29 high, 22 medium, 36 low. `tank_open`: 2 `no`, 1 `unsure`.

### Against the scanner's filter

57 of 87 candidates pass the filter (`passes_filter`). Of those 57, 25 are a pool or water tank (22 pools,
3 tanks): 4 of 11 in Paraisópolis, 3 of 19 in Itaim Paulista, 18 of 20 in Jardim Europa, 0 of 7 in República.

| det_kind | passes | labels of the ones that pass | labels of the ones dropped |
|---|---|---|---|
| pool (≥ 6 m²) | 20 of 37 | pool 18, roof 2 | pool 10, roof 4, unsure 3 |
| tank (< 6 m²) | 1 of 13 | roof 1 | pool 4, roof 4, unsure 2, tarp 1, shadow 1 |
| tarp | 36 of 37 | roof 12, unsure 8, tarp 5, pool 4, water_tank 3, vehicle 2, shadow 1, other 1 | unsure 1 |

Points to note:
- The cyan pool test is precise here (18 of 20 kept hits are pools), but the `b_r ≥ 80` filter drops 10 real
  pools, mostly dark or shaded water in Jardim Europa.
- The tarp branch keeps almost everything (36 of 37) and only 5 of those are tarps. Most are blue roofs: blue
  metal roofs, translucent panels and two painted helipads. The 3 water tanks it catches are blue fibreglass
  tanks; 4 are dark-water pools.
- The `tank` kind found no water tank. Its hits are pool fragments and roof bits.

### Tiles (30 m, random)

| | paraisopolis | itaimpaulista | jdeuropa | republica | total |
|---|---|---|---|---|---|
| tiles | 30 | 30 | 30 | 30 | 120 |
| pools | 0 | 1 | 6 | 2 | 9 |
| water tanks | 67 | 28 | 2 | 1 | 98 |
| open tanks | 0 | 0 | 0 | 0 | 0 |
| tarps | 1 | 0 | 0 | 3 | 4 |
| other_water = yes | 0 | 0 | 0 | 0 | 0 |
| image_ok = no | 0 | 0 | 0 | 4 | 4 |

Tile confidence: 5 high, 37 medium, 78 low. The 4 `image_ok = no` tiles in República are mostly deep shadow
from towers.

## What was hard

- **Water tanks at 0.27 m/px.** A 1,000 L tank is about 1.4 m across, so about 5 px. In Paraisópolis and Itaim
  Paulista roofs are covered in small round objects. Blue fibreglass tanks are fairly clear, but grey, white or
  dark round tops could be tanks, AC units, drums or clutter. The tank counts (98) are rough, and 29 of 30
  Paraisópolis tiles are low confidence. No tank could be called open at this resolution, so `n_open_tanks` is 0
  everywhere. That means "not seen", not "none".
- **Blue things on roofs.** Small blue patches could be a tarp, a blue tank, a painted roof or a blue metal
  roof. 14 candidates are `unsure`, most of them this case.
- **Shade.** In Jardim Europa many pools sit under trees or in building shadow. In República towers cast long,
  deep shadows. Oblique towers (lean) hide what is behind them.
- **Window edges.** A few candidates sit at the edge of the window, so their crops are half black padding.
- **Street stalls.** A blue line of covers along a República street (c007, tile t021) is probably vendor stalls
  or umbrellas; it is labelled `tarp` with low confidence.

## Files

- `build.py`: fetches imagery, runs `common.candidates`, writes crops, tiles and sheets into `images/`, and writes
  `candidates.csv` / `tiles.csv`. A re-run keeps the label columns already in the CSVs (merged by id).
  Run: `.venv/bin/python -I scanner/eval/sp/build.py`.
- `candidates.csv`, `tiles.csv`: the labelled rows (`labeler = claude-opus-5-5`).
- `images/` (gitignored): WMS chunk cache, mosaics, overviews, crops, contact sheets, `build_meta.json`.

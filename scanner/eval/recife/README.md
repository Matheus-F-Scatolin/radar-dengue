# Recife: detector eval slice

Follows `../SPEC.md`. Labels are silver labels made by `claude-opus-5-5` looking at contact sheets. A human
should audit a sample before any number here is quoted.

## Imagery

| | |
|---|---|
| Source | PE3D (Pernambuco Tridimensional), Governo do Estado de Pernambuco, 2015 orthophoto, served by the Prefeitura do Recife's ESIG |
| Service | ArcGIS ImageServer `exportImage`, `https://esigportal2.recife.pe.gov.br/image/rest/services/Planejamento/MDORTOFOTO2015_PE3D/ImageServer` |
| CRS | Native EPSG:31985. Asked directly in EPSG:3857 (`bboxSR=imageSR=3857`) for the zoom-19 window's exact bbox and pixel size, bilinear resampling by the server, one request per window |
| Capture | 2015 (per the service name; PE3D flew the state in 2014 to 2016 at 1:5,000) |
| Native resolution | 0.5 m (service pixel size); served here at zoom 19, about 0.296 m/px, so upsampled |
| Licence | PE3D terms of use (free use with attribution; no named open licence) |
| Licence URL | https://www.pe3d.pe.gov.br/ |
| Attribution | "Governo do Estado de Pernambuco, Secretaria de Desenvolvimento Econômico, Programa Pernambuco Tridimensional (PE3D), ortofoto 2015" |
| Requests used | 11 in all: 4 windows in the first `build.py` run (one was Várzea, black), 6 small 256 px probes to map the coverage gap, 1 for the Iputinga window. Throttled, cap 3,000 (`common.Budget`) |
| Download | about 2.8 MB of JPEG (`images/cache/`, gitignored) |

Licence text, from the PE3D site (Portuguese, verbatim): "Os dados do Pernambuco Tridimensional poderão ser
utilizados por estudantes, profissionais de empresas públicas ou privadas. Não será cobrado nenhum valor por
qualquer produto disponibilizado. Ao utilizar os dados do Pernambuco Tridimensional em qualquer trabalho, deve
ser feita referência ao Governo do Estado de Pernambuco e à Secretaria de Desenvolvimento Econômico." In short:
anyone may use it, free of charge, with credit to the State Government and the Secretariat.

Not used:
- Recife's own 2019/2020 drone orthomosaic on the same ESIG portal is sharper, but its item states no licence
  (only a copyright line naming Prefeitura do Recife/SEMOC/SELCA/UIG).
- dados.recife.pe.gov.br has no orthophoto dataset (its other datasets are ODbL).

## Neighbourhoods

Window: 250 m half-side, about 1,691 × 1,692 px. Each centre was checked on a downscaled overview
(`images/overview_*.jpg`).

| Code | Name | Centre (lat, lon) | Why |
|---|---|---|---|
| `brasiliateimosa` | Brasília Teimosa | -8.0866, -34.8818 | Dense low-income, self-built fishing community on the reef, small fibre-cement and ceramic roofs |
| `iputinga` | Iputinga | -8.0380, -34.9330 | Low-rise middle/lower-middle income houses, west |
| `casaforte` | Casa Forte | -8.0345, -34.9170 | High-income detached houses with pools, north, near the Capibaribe |
| `boaviagem` | Boa Viagem | -8.1185, -34.8960 | Vertical: beachfront towers, condominium pools, deep tower shadows |

Várzea (first pick for the west) and Ibura (south-west periphery) came back all black: the PE3D 2015 service
has no data there (a gap roughly west of -34.94). Iputinga replaced Várzea. Stale files from that attempt
(`images/overview_varzea.jpg`, `images/mosaic_varzea.jpg`, one Várzea cache JPEG, `images/overview_all.jpg`)
are still in `images/`; they are gitignored and not used.

## Counts

Detector hits per window: 803, 337, 445 and 755. All are above 60, so each neighbourhood has a seeded random 60
(240 candidates). Tiles: 30 per window (120).

### Candidates, label by neighbourhood

| label | brasiliateimosa | iputinga | casaforte | boaviagem | total |
|---|---|---|---|---|---|
| pool | 0 | 2 | 6 | 2 | 10 |
| water_tank | 0 | 1 | 0 | 0 | 1 |
| tarp | 1 | 0 | 0 | 0 | 1 |
| sports_court | 0 | 0 | 4 | 0 | 4 |
| roof | 2 | 0 | 0 | 0 | 2 |
| vehicle | 0 | 0 | 2 | 11 | 13 |
| shadow | 37 | 44 | 20 | 39 | 140 |
| other | 14 | 12 | 23 | 5 | 54 |
| unsure | 6 | 1 | 5 | 3 | 15 |
| **total** | 60 | 60 | 60 | 60 | 240 |

Confidence: 48 high, 146 medium, 46 low. `tank_open`: 1 `unsure`.

### Against the scanner's filter

89 of 240 candidates pass the filter (`passes_filter`): 13 in Brasília Teimosa, 44 in Iputinga, 7 in Casa
Forte, 25 in Boa Viagem. All 89 are tarp-kind hits. Of those 89, 2 are a pool or water tank (Casa Forte c004,
a pool, high; Iputinga c020, a tank, low).

| det_kind | passes | labels of the ones that pass | labels of the ones dropped |
|---|---|---|---|
| pool (≥ 6 m²) | 0 of 45 | | other 21, shadow 12, pool 6, sports_court 4, vehicle 2 |
| tank (< 6 m²) | 0 of 79 | | shadow 40, other 24, vehicle 6, unsure 5, pool 3, roof 1 |
| tarp | 89 of 116 | shadow 65, unsure 10, other 5, vehicle 5, tarp 1, roof 1, water_tank 1, pool 1 | shadow 23, other 4 |

### Tiles (30 per neighbourhood, 30 m)

| | brasiliateimosa | iputinga | casaforte | boaviagem |
|---|---|---|---|---|
| n_pools | 0 | 4 | 2 | 3 |
| n_water_tanks | 21 | 13 | 7 | 0 |
| n_open_tanks | 0 | 0 | 0 | 0 |
| n_tarps | 1 | 0 | 0 | 0 |
| other_water = yes | 0 | 0 | 1 | 0 |
| image_ok = no | 0 | 0 | 0 | 0 |
| low confidence | 21 | 19 | 14 | 14 |

## What was hard

- At 0.5 m native, a 1,000 L tank is 2 to 3 pixels across. Tank counts in tiles are guesses from pale blobs on
  roofs (mostly low confidence). No tank could be judged open or closed.
- The image is hazy and low in contrast, with a blue cast in places (strong in Iputinga). Tower and tree
  shadows read as dark blue, so the tarp test fires on them: 65 of the 89 passers are shadows.
- No pool passes `b_r ≥ 80`. The real pools found (b_r 20 to 70) are dull, desaturated cyan in this survey. The
  filter thresholds were set on sharper imagery and do not transfer to this source.
- Boa Viagem towers cast long shadows that hide condominium pools; a dark rectangle can be a shaded pool or a
  dark roof (noted as such).
- This slice says more about the source than about Recife: a fair test of the detector here needs sharper
  imagery than PE3D 2015.

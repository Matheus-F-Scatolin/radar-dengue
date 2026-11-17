# Dumps, landfills and recycling points from OpenStreetMap: are they right?

17 Nov 2026. Code: `test.py` (stages `osm`, `sample`, `img`, `zoom`, `official`, `report`). Labels: `results.csv`.
Crops and contact sheets: `images/`, which is gitignored.

## Question

`scan.osm_points()` turns three OSM tag sets into strategic points:

- `landuse=landfill` becomes "landfill", shown as "Dump or landfill" (Lixão / aterro).
- `amenity=waste_transfer_station` becomes "recycling".
- `amenity=recycling` + `recycling_type=centre` also becomes "recycling".

Each point is the element's Overpass center. The test asks three things:

1. Are these points what the label says?
2. Does the point sit on the site?
3. Does OSM cover irregular dumps ("lixões", "pontos de descarte irregular", "pontos viciados") at all?

## Method

1. **OSM census.** One Overpass query per municipality (BH, São Paulo, Rio), with the area selected by IBGE code.
   - It gets every element with the three tag sets above, plus `amenity=waste_disposal` and any key containing
     `dump`. The extra tags are only a coverage check: the scanner ignores them.
   - The query uses `out center meta tags`. Overpass keeps the last verbosity word, so no user or edit
     metadata came back. The script drops `user`/`uid` anyway.
   - Calls were at least 2 s apart, run on 17 Nov 2026.
2. **Sample.**
   - Every landfill (n = 15).
   - A seeded sample (seed 0) of up to 15 recycling/transfer elements per city (n = 33).
   - Outlines come from one more Overpass call per city (`out geom`).
3. **Imagery.** One crop per element, with the outline in yellow and the Overpass center as a red cross.
   - Crops are at least 160 m across, or 1.3 times the outline's extent if that is larger.
   - SP and Rio elements under 250 m across also got a 70 m close-up at about 0.14 m/px.
   - I labelled every crop myself from the contact sheets.

| City | Imagery | Licence | Date |
|---|---|---|---|
| BH | Esri World Imagery tiles via `scan.ESRI`, cached in `scanner/cache/` (12 new tiles, cap 100) | Esri terms (prototype only) | 2025-09-30 at the landfill (Vantor, 0.5 m; `scan.esri_metadata`) |
| São Paulo | GeoSampa WMS `ORTO_RGB_2020` | CC BY-SA | Jun–Aug 2020 |
| Rio | IPP `Mosaico_2024` ImageServer `exportImage` | CC BY 4.0 | 2024 |

About 90 municipal image requests and 8 WFS/REST requests in all.

**Labels:**

- `active_landfill`
- `closed_landfill`
- `transfer_station`
- `recycling_depot`: any yard or shed holding sorted material or scrap, including ecopontos (public drop-off
  points) and scrap yards.
- `irregular_dump`
- `other`
- `unclear`

**Two separate center checks:**

- `center_inside_outline`: computed by point-in-polygon. "no outline" for OSM nodes.
- `center_on_site`: my judgement on the image of whether the point lands on the real facility. A wrong outline
  can contain its own center and still be off the site.

## Results

### Census (whole municipality)

| | BH | São Paulo | Rio |
|---|---|---|---|
| `landuse=landfill` | 1 | 8 | 6 |
| `amenity=waste_transfer_station` | 0 | 0 | 9 |
| `amenity=recycling` + `recycling_type=centre` | 3 | 54 | 9 |
| `amenity=waste_disposal` (not used by the scanner) | 3 | 24 | 28 |
| any key with "dump", or `informal`/`illegal` dumping tags | 0 | 0 (1 fast-food place with `sanitary_dump_station=no`) | 0 |

These are tiny numbers for cities of 2.3, 11.5 and 6.2 million people.

`waste_disposal` in OSM means a bin or container, and most of these are municipal containers. No element in
any of the three cities is tagged as an irregular or illegal dump.

### What the points are (n = 48, all labelled)

**"Dump or landfill" (`landuse=landfill`), n = 15.** None of the 15 is excluded.

| Label | BH | SP | Rio | Total |
|---|---|---|---|---|
| active landfill | 0 | 2 | 0 | 2 |
| closed or capped landfill | 1 | 2 | 1 | 4 |
| transfer station | 0 | 0 | 1 | 1 |
| recycling depot / ecoponto / scrap yard | 0 | 0 | 2 | 2 |
| irregular dump | 0 | 0 | 1 | 1 |
| other | 0 | 2 | 1 | 3 |
| unclear | 0 | 2 | 0 | 2 |

- 6 of the 15 are landfills, and 4 of those 6 are closed: wooded or grassed mounds (BH's old BR-040 landfill,
  Santo Amaro, Gericinó, one unnamed mound in SP).
- The 2 active ones are both outside residential blocks. One is a construction-waste landfill.
- 4 of the 15 are SP polygons named "Waste" / "Waste Depository", all by the same mapper (consecutive ids
  573339623–573691031). They look like an attempt to map irregular dumps in favelas. On 2020 imagery two of
  them are houses or scrub with the outline over roofs, and two show no waste.

**"Recycling" (`waste_transfer_station`, recycling centre), n = 33 sampled of 75.**

| Label | BH (3 of 3) | SP (15 of 54) | Rio recycling (8 of 9) | Rio transfer (7 of 9) | Total |
|---|---|---|---|---|---|
| recycling depot / ecoponto / scrap yard | 2 | 11 | 4 | 0 | 17 |
| transfer station | 0 | 0 | 0 | 2 | 2 |
| irregular dump | 0 | 0 | 0 | 1 | 1 |
| other | 1 | 1 | 2 | 3 | 7 |
| unclear | 0 | 3 | 2 | 1 | 6 |

- 20 of 33 (61%) are a place where material or waste sits outdoors.
- In Rio, `waste_transfer_station` is mostly used for the city cleaning company's garages and offices: 3 of 7
  are "other" (a truck garage, a yard, an outline over apartment towers). Only 2 of 7 look like transfer points.
- The 6 "unclear" are mostly roofs, or an ecoponto hidden under a viaduct.

**Does the point sit on the site? (n = 48)**

| | yes | edge (within about 20 m, on street or car park) | no |
|---|---|---|---|
| landfill (15) | 12 | 1 | 2 |
| recycling/transfer (33) | 26 | 4 | 3 |

- Where the element is a polygon (37 of 48), its center is inside it in 34 cases by point-in-polygon. Two
  fell outside: the 2.5 km SP landfill outline and one "Waste" polygon. One relation could not be computed.
  The other 11 elements are nodes.
- The misses come from wrong outlines (two SP "Waste" strips, the Rio office over apartment towers) and from
  nodes dropped on a roof or the street next to the yard. Location error is small next to label error.

### Irregular dumps: OSM against official data

Open official layers were fetched in full, keeping coordinates only. "OSM nearby" counts official points with
any element from the scanner's three tag sets within that distance (center to center).

| Layer (publisher) | n | OSM ≤ 50 m | ≤ 100 m | ≤ 250 m |
|---|---|---|---|---|
| SP `geoportal:ponto_revitalizado`: irregular dump points cleaned up by the city, 1st four-month period of 2021 (1,329 revitalised, 164 eliminated, 6 reactivated) | 1,499 | 3 | 11 | 40 |
| SP `geoportal:ecoponto` | 128 | 23 | 24 | 24 |
| SP `geoportal:central_triagem_cooperativa` (cooperative sorting centres) | 24 | 1 | 1 | 1 |
| SP `geoportal:aterro_sanitario` (9 landfills, some outside the municipality) | 9 | 0 | 0 | 1 |
| SP `geoportal:aterro_rcc` (construction-waste landfills) | 3 | 0 | 0 | 0 |
| SP `geoportal:estacao_transbordo` (transfer stations) | 3 | 0 | 0 | 0 |
| Rio ecopontos (`Hosted/2025_Ecopontos_Inaugurados_DLU_Visualizacao`) | 127 | 2 | 2 | 2 |
| BH `ide_bhgeo:URPV` (SLU small-volume drop-off sites) | 35 | 0 | 0 | 0 |

- **Irregular dumps.** OSM is within 100 m of 0.7% of São Paulo's 1,499 official ponto-viciado sites.
- **Landfills.** Two closed landfills inside São Paulo are not in OSM as landfills: Bandeirantes (nearest
  OSM element 3.8 km) and Vila Albertina (4.7 km). Three others appear with center offsets of 189 m (Santo
  Amaro), 321 m (UVR Grajaú, a site 1.35 km across) and 716 m (CTL, probably the OSM polygon named after the
  closed São João landfill next door).
- **Ecopontos.** OSM has 24 of SP's 128, 2 of Rio's 127 and none of BH's 35 URPVs. Run the other way, 29 of
  SP's 54 OSM recycling centres are within 100 m of an official point, nearly all of them ecopontos.
- **Imagery look at official dump points.** I looked at 9 seeded `ponto_revitalizado` points on the 2020
  orthophoto (`images/sheet_sp_ponto_revitalizado.jpg`). All 9 are street corners, kerbs or slopes beside a
  road; at 80 m the image shows no pile. The nearest OSM element was 265 m to 6.9 km away. These sites are
  small and come back after cleaning, so they are not visible from above at this scale.

**Irregular dumps are not covered by OSM.**

## Open official datasets of irregular dump points (search result)

Searched 17 Nov 2026: GeoSampa WFS capabilities, dados.prefeitura.sp.gov.br, data.rio and pgeo3.rio.rj.gov.br
REST, dados.pbh.gov.br and the PBH geoservers, plus SNIS/SINIR/MapBiomas/IBGE.

| City | Dataset | Licence | Date | Count | Coordinates | Kind |
|---|---|---|---|---|---|---|
| SP | GeoSampa WFS `geoportal:ponto_revitalizado` | GeoSampa terms (free use with attribution; no per-layer licence stated) | 1st four-month period of 2021 | 1,499 | yes (point, EPSG:4326 on request) | former irregular dump points ("pontos viciados") the city cleaned |
| SP | GeoSampa WFS `geoportal:sac_remocao_entulho` | as above | Apr–Oct 2020 | 12,941 | yes | SP156 requests to remove rubble of unknown origin ("ponto viciado, entulho e caçamba"); has street and number |
| SP | GeoSampa `sac_cata_bagulho` | as above | not checked | 1,628 | yes | complaints about bulky waste not collected |
| SP | dados.prefeitura.sp.gov.br `dados-do-sp156` | CC0 | quarterly 2012–2026, updated 12 Nov 2026 | large | no (street, postcode, district) | all SP156 requests |
| SP | `revitalizacao-de-pontos-de-descarte-irregular-2025` | portal default | 2025 | one 10 KB XLSX (Itaim Paulista only) | not opened | cleaned dump points, one subprefeitura |
| BH | dados.pbh.gov.br `solicitacoes-dos-cidadaos-por-meio-dos-canais-de-atendimento-da-pbh` | CC-BY | 2020 – Jul 2023, monthly CSV of 12–15 MB | hundreds per month (459 "Deposição irregular" + 43 "Bota-fora" in the first 200 KB of Jul 2023) | yes (`Coordenadas`) | citizen requests about irregular dumping; rows carry street and number, so strip them; some rows are "Restrito" |
| Rio | none open | | | | | 1746 call-centre requests are in the `datario` BigQuery project, which needs a Google Cloud login (not checked). The `pgeo3 .../comlurb` folder needs a token. data.rio has only tonnage tables. |
| Brazil | none | | | | | SNIS/SINIR count lixões per municipality, with no points |

Facility layers found on the way:

- **SP:** GeoSampa `ecoponto` (128), `ponto_entrega_voluntaria` (507), `estacao_transbordo` (3),
  `aterro_sanitario` (9), `aterro_rcc` (3), `central_triagem_cooperativa` (24).
- **Rio:** ecopontos FeatureServer (127; open, no licence stated, last edited about Oct 2026).
- **BH:** URPV (35; CKAN CC-BY, updated 3 Nov 2026; WFS `ide_bhgeo:URPV`) and `germem:equip_limpeza_urbana` (106).

**Best source.**

- **São Paulo:** GeoSampa `ponto_revitalizado`. It is official, open, has point coordinates and lists 1,499 known
  chronic dump sites. It is a 2021 snapshot of sites after cleaning, so each one is a place where dumping
  recurs, not a current pile.
- **Belo Horizonte:** the PBH citizen-request CSVs are the only option, and they need filtering and address
  stripping.
- **Rio:** no open source was found.

The dataset search was done by a subagent from service capabilities, counts and small samples. I fetched and
counted the SP, Rio-ecopontos and BH-URPV layers myself (the counts in the comparison table).

## Limits

- **One labeller, no second opinion.** Labels are read from a single image date: 2020 for SP, 2024 for Rio,
  2025 for BH. A 2020 view of SP says nothing about 2026.
- **Hidden ground.** Roofs and viaducts hide what is under them. Recycling depots and ecopontos look alike from
  above, so "recycling depot" covers both.
- **Some labels lean on tags.** The ASMARE sheds, the Rio office and the ecopontos were labelled with help from
  their OSM name.
- **Center-to-center distances.** The official comparison underrates matches for large sites such as
  landfills. I checked those individually above.
- **Small samples.** BH has 4 elements in total. The recycling sample is 33 of 75.
- **Small dump points.** The 9-point imagery look at `ponto_revitalizado` only shows that these sites cannot be
  seen at 80 m. It does not test whether they are correct.

## Tests run

No hypothesis tests or p-values. Checks:

- 1 census per city (3).
- 2 judgements (label, center on site) plus 1 computed point-in-polygon on each of 48 elements.
- 8 official-layer proximity comparisons, plus 7 OSM-to-official rows.
- 1 imagery look at 9 official dump points.

## What this means for the scanner

- **"Dump or landfill" overstates.** Only 2 of 15 are active landfills, 4 are closed mounds, and the rest are
  depots, yards, garages or houses. No OSM tag marks a landfill as closed, so the scanner cannot tell them
  apart. A neutral label such as "Mapped waste site (OSM)" fits better than "Dump".
- **"Recycling" points are useful.** 61% are a yard with material outdoors, which is what the health service
  inspects. The center lands on the site or within about 20 m in 30 of 33.
- **The product cannot cover irregular dumps from OSM.** For SP, `ponto_revitalizado` could be added as
  "a place where dumping has recurred (Prefeitura de São Paulo, 2021)", with its date shown. BH would need the
  citizen-request CSVs. Rio has nothing open.

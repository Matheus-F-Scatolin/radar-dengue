# Cemeteries as strategic points: are they found, and are the points right?

Test run on 17 Nov 2026. Reproduce with:

```bash
.venv/bin/python -I scanner/places/landuse_test/cemeteries/test.py            # numbers + results.csv
.venv/bin/python -I scanner/places/landuse_test/cemeteries/test.py --images   # also contact sheets in images/
```

Downloads are cached in `images/raw/` (gitignored). A rerun on the cache gives the same numbers; a rerun after
deleting the cache fetches a newer OSM snapshot and may differ.

## Question

Radar Dengue lists cemeteries as strategic points (places to check). Two sources feed them:

- **OSM**, through `scan.osm_points()`: `landuse=cemetery` or `amenity=grave_yard`, reported at the element's
  center (`out center tags`).
- **`scanner/places.py`**: PBH economic-activity register (main CNAE 9603-3/01, BH only) and Overture Places
  (category cemetery).

For Belo Horizonte, São Paulo and Rio de Janeiro (whole municipalities) we asked: how many official cemeteries
does each source find (recall), how many reported cemeteries are real (precision), and does the reported point
fall on the cemetery.

## Method

1. **OSM.** One Overpass query per city over the IBGE municipal boundary (BH 3106200, SP 3550308, Rio 3304557),
   same tags as `scan.osm_points()`, `out center tags` plus `out geom` for the polygons. overpass-api.de; the
   private.coffee mirror served a May 2026 snapshot and was not used. Relations were assembled into rings from
   their member ways. All geometry in UTM 23S (EPSG:31983).
2. **places.py.** Rows of kind cemetery from `places._load()` (the same local extracts the scanner reads) that
   fall inside the municipal boundary.
3. **Recall.** An official cemetery is found if an OSM cemetery polygon contains it or lies within 100 m of it
   (polygon to polygon for BH and SP; for Rio, by name, see below). We also report whether the OSM *point*
   (center) is within 100 m of the official site, since that point is what the scanner shows.
4. **Precision.** OSM cemeteries that match no official site were all inspected on imagery (fewer than the cap
   of 15 per city, so no sampling was needed): cemetery / not a cemetery / unclear. For Rio, where the reference
   has no geometry, every OSM cemetery was inspected, matched or not. All places.py points were inspected too.
5. **Point placement.** For each OSM polygon: is the reported center inside it, within 25 m of its edge, or
   further out. Points more than 25 m off were looked at on imagery.
6. **Duplicates.** Two OSM elements count as one site if they overlap by 50% or more; we also note adjacent
   polygons that split one cemetery.

Imagery was looked at by one person (the agent) on contact sheets; yellow outline = OSM polygon, red ring =
reported point.

## Sources

| Source | Used for | Date | Licence |
|---|---|---|---|
| OpenStreetMap via Overpass (overpass-api.de) | candidate cemeteries | snapshots 2026-11-17 20:01–20:03 UTC | ODbL |
| PBH CKAN `cemiterio-publico` (FPMZB/PRODABEL) | BH reference, 4 public | file 2026-11-03 | CC-BY |
| PBH CKAN `cemiterio-particular` | BH reference, 3 private | file 2026-10-01 | CC-BY |
| GeoSampa WFS `geoportal:equipamento_cemiterio` | SP reference, 46 features | fetched 2026-11-17 | not stated on the WFS; the CKAN copies of GeoSampa layers are CC0 / CC-BY (see `../../README.md`) |
| Resolução SMIHC nº 34 de 29/12/2020 (price table), Rio | Rio reference, names only | 2020 | official act |
| CGCF cemetery booklet, conservacao.prefeitura.rio | Rio count check (13 public + 8 private) | fetched 2026-11-17 | official publication |
| IPP bairros, pgeo3 `Limites_administrativos/MapServer/4` | Rio bairro check | fetched 2026-11-17 | not checked for this layer (IPP layers on data.rio are CC BY 4.0) |
| Overture Places 2026-10-21.0 (local extract) | places.py | 2026-10-21 | CDLA-Permissive-2.0 |
| PBH Atividade Econômica (local extract) | places.py, BH | 2026-11-03 | CC-BY |
| GeoSampa WMS `ORTO_RGB_2020` | SP imagery | 2020 | CC BY-SA |
| IPP `Imagens/Mosaico_2024` ImageServer | Rio imagery | 1st half 2024 | CC BY 4.0 |
| Esri World Imagery via `scan.py` tile fetcher | BH imagery | unknown date | Esri terms; prototype only, 14 new tiles fetched, cached in `scanner/cache/` |

The SP layer has 46 features for 44 sites (DO MORUMBI and DO LAGEADO each appear twice); same-name features were
merged. It labels every site MUNICIPAL, though some are private.

No official Rio cemetery layer with geometry was found on data.rio or pgeo3 (the land-use layer has no cemetery
class). The Rio reference is therefore the 13 public cemeteries in Resolução SMIHC 34/2020 plus the two private
ones it names (Jardim da Saudade Paciência and Sulacap). It is weaker than BH and SP: names only, and 6 of the 8
private cemeteries in the booklet are missing from it.

**Rio matching rule.** An OSM cemetery matches an official name if its name fits a pattern for that cemetery
(and, for the two Jardim da Saudade sites, it lies in the right bairro), or if it is unnamed and lies in the
cemetery's bairro. The first run used a stricter rule and found 11/15. After looking at the misses, the rule was
widened once: Jardim da Saudade Paciência's polygon lies in the Santa Cruz bairro; Murundu (Realengo cemetery)
lies in Padre Miguel; and the Jardim da Saudade pattern no longer needs the bairro in the name. This widening
was made after seeing the data; read 14/15 with that in mind.

## Results

### OSM (what `scan.osm_points()` returns)

| City | Official sites | Found (polygon ≤100 m) | Point ≤100 m of site | OSM cemeteries | Matched | Unmatched: cemetery / not / unclear | Precision | Point inside own polygon |
|---|---|---|---|---|---|---|---|---|
| BH | 7 | 7 (100%) | 7 | 8 | 8 | 0 / 0 / 0 | 8/8 | 8/8 |
| SP | 44 | 43 (98%) | 42 | 43 | 41 | 0 / 1 / 1 | 41–42 of 43 (95–98%) | 39 inside, 2 within 25 m, 2 at 35–72 m |
| Rio | 15 (names) | 14 (93%; 11/15 under the first rule) | 14 | 23 | 15 | 7 / 0 / 1 | 22–23 of 23 by the reference + imagery; on imagery 21 cemetery, 0 not, 2 unclear | 23/23 |

All OSM cemeteries in the three cities are polygons (no nodes). Precision ranges are "unclear counted as wrong"
to "unclear counted as right".

### places.py

| City | Points | On imagery: cemetery / not / unclear | Within 100 m of an official site | Official sites found via places.py |
|---|---|---|---|---|
| BH | 7 (4 PBH register, 3 Overture) | 1 / 5 / 1 | 2 | 2 of 7 |
| SP | 2 (Overture) | 2 / 0 / 0 | 2 | 4 of 44 |
| Rio | 2 (Overture) | 2 / 0 / 0 | 2 | 2 of 15 |

## Failures, with examples

**One cemetery, several points.**
- BH: Consolação and Bosque da Esperança are adjacent official sites, drawn as three OSM polygons:
  way/217856599 "Cemitério da Consolação" (59,000 m²), way/217856598 "Cemitério Parque Bosque da Esperança"
  (263,000 m²) and way/810633212 "Cemitério Bosque da Esperança" (176,000 m², 1% overlap with the previous one).
  The scanner would show two points for Bosque da Esperança.
- Rio: way/339922029 "Jardim 1" is a section inside São João Batista; way/349593042 "Irajá Capelas" is a 196 m²
  chapel polygon next to Irajá cemetery; way/1023507203 "Cemitério dos Pássaros" (a bird memorial under canopy)
  sits next to Paquetá cemetery. Each adds a point.

**Missed cemeteries.**
- SP: Cemitério Parque dos Pinheiros, a lawn cemetery by the Fernão Dias highway, has no cemetery tag in OSM.
  Lawn cemeteries look like parks from above and are the likeliest to be missing.
- Rio: Piabas is not in OSM under that name, and we could not locate it to check whether an unnamed polygon
  covers it.

**Points that are not cemeteries.**
- SP: way/790565012 is a bare strip of ground on 2020 imagery. way/1426904207 is a 128 m² Lutheran churchyard
  (unclear: a real burial ground by its tags, but too small to see).
- BH places.py: three PBH register rows and two Overture rows sit on offices and houses, not cemeteries. The
  register records where a funeral or cemetery company is registered, not where it buries. pbh:19638 and two
  Overture rows fall on the same house. Only pbh:19639 (entrance of Parque da Colina) is on a cemetery; one
  Overture row lies 12 m outside Bosque da Esperança (unclear).

**Points off the cemetery.** The SP polygon way/356592463 (Parque Jaraguá) is V-shaped around a neighbour; its
center lands 72 m outside, on the graves of the adjacent Gethsêmani Anhanguera. way/436164656 (Carmo II) puts its
point 35 m out, on trees between the two arms of the polygon. Both points are still at or next to a cemetery.
Vila Alpina (SP) is matched, but its OSM center is more than 100 m from the official point because the cemetery
is large; the point is inside the polygon.

**Adjacent cemeteries blur together.** In SP, Consolação, Protestantes and Terceira Ordem do Carmo touch, as do
Araçá, Redentor and Santíssimo Sacramento. One Overture point in Consolação lies within 100 m of three official
sites. Recall counts are per official site, so this inflates places.py recall in SP (4 of 44 from 2 points).

## Limits

- The official lists cover large formal cemeteries. Small churchyards, private memorial parks and informal
  burial grounds are not in them, so "unmatched" OSM polygons are not automatically wrong (in Rio, 7 of 8 were
  real cemeteries).
- The Rio reference has no geometry and is incomplete for private cemeteries; Rio recall depends on a name and
  bairro rule that was widened once after the first run.
- Imagery dates differ (SP 2020, Rio 2024, BH Esri unknown). A site built or cleared since then would be
  mislabelled.
- One labeller, no second check. Lawn cemeteries under tree cover were hard to call (Paquetá, Pássaros).
- The scanner queries OSM with `around:` and reports the element center. For a large cemetery the center can lie
  outside a 500 m scan circle even when the cemetery reaches into it; that case was not tested.
- Cemeteries are a place to check (vases, drains, stored containers); this test says nothing about how many of
  them hold breeding sites.

## Tests run

4 measures × 3 cities = 12: recall against the official list, precision of OSM cemeteries, placement of the
reported point, and a check of places.py points. No significance tests. The Rio matching rule was changed once
after the first run (disclosed above); nothing else was changed after seeing results.

## Files

- `test.py`: the whole test; labels from imagery are in its `LABELS` dict with a note each.
- `results.csv`: one row per official site, OSM cemetery and places.py point (role column), with match, distance,
  center check and label.
- `images/` (gitignored): contact sheets `*_unmatched_*`, `*_places_*`, `*_missed_*`, `*_outside_*`,
  `rio_matched_*`; `raw/` caches the downloads and `summary.json`.

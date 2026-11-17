# Are OSM building sites and vacant lots still what the tag says?

Test run on 17 Nov 2026. The scanner turns `landuse=construction` into "Building site" and `landuse=brownfield`
into "Vacant lot" (`scan.osm_points()`). This checks a random sample of both against aerial imagery. The suspected
problem was stale construction tags. It is real and large: **in Belo Horizonte, 2 of 20 sampled building sites
are still building sites. Across both cities, 1 of 20 is still active when the last OSM edit is more than 5 years
old.**

Reproduce: `test.py fetch`, `test.py crops`, `test.py report` (see the docstring). The labels are in `LABELS` in
`test.py`. `results.csv` has one row per sampled element.

## Method

1. **Population.** One Overpass query per municipality, for `nwr[landuse~"^(construction|brownfield)$"]` inside the
   boundary with the matching `IBGE:GEOCODIGO`. The query uses `out center meta` for the last-edit timestamp and
   version, plus `out ids geom` for the outline. User and changeset fields are dropped on download. The center is
   Overpass's bounding-box centre, the same point the scanner uses. Calls were 3 s apart.
2. **Sample.** Seeded (`random.Random("0-<city>-<kind>")`), without replacement. Rio: 25 construction + 15
   brownfield. BH: 20 of 25 construction, plus both of its 2 brownfield.
3. **Imagery.** Each crop is the polygon's bounding box + 30 % + 20 m, at least 80 m and at most 600 m. It is shown
   twice, side by side: raw, and with the OSM outline in red. Three BH elements are relations without outer-way
   geometry, so they show only the centre point.
4. **Labels.** One labeller (Claude), by eye, from the contact sheets. The five classes are: active building site,
   finished building, vacant or rubble lot, other, unclear. A separate `derelict` flag marks an unfinished or
   abandoned structure with no sign of work, i.e. a stalled site.
   - "Still as tagged" means *active building site* for construction and *vacant or rubble lot* for brownfield.
   - Because a stalled site can be the worse breeding risk (`scanner/places/README.md`), a second table counts
     derelict as a hit too.
5. **Age.** The age is today minus the element's last-edit date, binned <2 y, 2–5 y and >5 y. Note that this is
   the last edit of the element. A later edit to any tag resets it, and so does a node move.

## Sources

| Source | Licence | Date | Use |
|---|---|---|---|
| OpenStreetMap via overpass-api.de | ODbL | fetched 17 Nov 2026 | population, tags, last edit |
| IPP Rio, `Imagens/Mosaico_2024` ImageServer (`exportImage`, EPSG:3857) | CC BY 4.0 (Instituto Pereira Passos, PCRJ) | flown 1st half 2024, 15 cm true ortho | Rio crops, 40 requests |
| Esri World Imagery (Vantor), through the scanner's tile cache | Esri terms; prototype only, tiles not published | 25 Dec 2025 (Esri metadata, every BH site) | BH crops at z19 (10), z18 (11), z17 (1); 75 new tiles (under the 100-tile cap) and 22 metadata queries for the capture date |

No Google tiles were used. Images and caches are in `images/`, which is gitignored.

## Population (whole municipality)

| city | kind | n | last edit <2 y | 2–5 y | >5 y | median age (y) |
|---|---|---|---|---|---|---|
| BH | construction | 25 | 1 | 2 | 22 | 9.2 |
| BH | brownfield | 2 | 0 | 0 | 2 | 7.4 |
| Rio | construction | 111 | 47 | 42 | 22 | 2.5 |
| Rio | brownfield | 85 | 17 | 50 | 18 | 3.4 |
| São Paulo | construction | 776 | 358 | 373 | 45 | 2.1 |
| São Paulo | brownfield | 510 | 249 | 184 | 77 | 2.1 |

OSM in BH has almost no building sites, and most were last touched around 2013–2021. São Paulo has 30× more, and
they were edited recently.

## Labels

| city | kind | n | active site | finished building | vacant / rubble | other | unclear | of which derelict |
|---|---|---|---|---|---|---|---|---|
| Rio | construction | 25 | 7 | 6 | 5 | 6 | 1 | 3 |
| Rio | brownfield | 15 | 1 | 2 | 10 | 2 | 0 | 1 |
| BH | construction | 20 | 2 | 13 | 2 | 3 | 0 | 2 |
| BH | brownfield | 2 | 0 | 1 | 1 | 0 | 0 | 0 |

## Still as tagged, by age of last OSM edit (Wilson 95 % CI)

| kind | city | <2 y | 2–5 y | >5 y | all |
|---|---|---|---|---|---|
| construction | Rio | 4/11 (36 %, 15–65) | 3/12 (25 %, 9–53) | 0/2 | 7/25 (28 %, 14–48) |
| construction | BH | 1/1 | 0/1 | 1/18 (6 %, 1–26) | 2/20 (10 %, 3–30) |
| construction | both | **5/12 (42 %, 19–68)** | **3/13 (23 %, 8–50)** | **1/20 (5 %, 1–24)** | **9/45 (20 %, 11–34)** |
| brownfield | Rio | 4/4 | 5/8 (62 %, 31–86) | 1/3 | 10/15 (67 %, 42–85) |
| brownfield | BH | – | – | 1/2 | 1/2 |
| brownfield | both | **4/4 (100 %, 51–100)** | **5/8 (62 %, 31–86)** | **2/5 (40 %, 12–77)** | **11/17 (65 %, 41–83)** |

When derelict structures also count as a hit:

| kind (both cities) | <2 y | 2–5 y | >5 y | all |
|---|---|---|---|---|
| construction | 8/12 (67 %, 39–86) | 3/13 (23 %, 8–50) | 3/20 (15 %, 5–36) | 14/45 (31 %, 20–46) |
| brownfield | 4/4 | 5/8 | 3/5 | 12/17 (71 %, 47–87) |

**Sensitivity.** For 19 of the 40 Rio sites, the last OSM edit is later than the photo. That covers every Rio site
in the <2 y bin. Leaving those 19 out does not change the >5 y result: construction is 1/20 still active.
The 2–5 y bin becomes 3/11 (27 %).

## Tests

Three tests were run, all two-sided Fisher exact tests with the cities pooled. A Bonferroni correction for 3 tests
sets the threshold at 0.017.

| comparison | result | p |
|---|---|---|
| construction, last edit <2 y vs ≥2 y | 5/12 vs 4/33 | 0.043 |
| construction, last edit <5 y vs ≥5 y | 8/25 vs 1/20 | 0.030 |
| brownfield, last edit <2 y vs ≥2 y | 4/4 vs 7/13 | 0.24 |

No test passes 0.017 after correction. The direction is consistent, though, and the >5 y construction share is low
even at the upper CI (24 %). Brownfield: no detectable age effect at n = 17 (null).

## Failures, with examples

- **Finished buildings still tagged construction. This is the main failure: 19 of 45.** Examples:
  - bh-const-03 "Epic Savassi" (edit 2022): finished tower with pool.
  - bh-const-06 (2015): finished condominium.
  - rio-const-08 "Highlight Jardim Botafogo" (2021): carries `opening_date=2022-09-01`, yet the tag stayed.
  - rio-const-14 (2013): named "Novo prédio do CCHS (em construção)", now a finished building with rooftop solar.
- **Vacant or wooded lots tagged construction (7).** These are sites announced but not started:
  - rio-const-06 "Arcos do Porto".
  - rio-const-07.
  - bh-const-11.
- **Wrong kind of place (other, not derelict, 4).** Examples:
  - rio-const-17 (Woods Park): a marsh.
  - rio-const-03: a depot shed with concrete pipes.
  - bh-const-20: a finished reservoir or shed.
- **Brownfield already built on (3).** These are:
  - rio-brown-26: whole polygon roofed.
  - rio-brown-31: finished apartment block.
  - bh-brown-21: new building in the middle.
- **Brownfield under construction (1).** rio-brown-32 had works in 2024 in the middle of the polygon. It is no
  longer vacant, though it is still a strategic point.
- **Derelict structures (6).** These may matter most, because two show ponded water on bare roof slabs:
  - rio-const-05 "Banco Central".
  - bh-const-07 "construção abandonada".

  Three of the six carry an explicit marker: `abandoned=yes` (rio-const-04, rio-const-18) or a description
  saying "abandonada" (bh-const-07). In the whole population that marker is rare: 3 construction elements in BH +
  Rio, and 8 elements in São Paulo.
- **Geometry.** rio-brown-39's outline is shifted half onto the neighbouring roof. Three BH relations have no
  usable outline.

## Recommendation

1. **Construction: drop elements whose last edit is more than 5 years old,** except those marked
   abandoned/disused. Keep the rest, but label them "Possible building site (mapped <year>)", never as a confirmed
   site. In BH the filter removes 22 of 25 elements, and the sample says about 1 in 20 of those is still active.
   - A 2 y cut is better in share (42 %, or 67 % with derelict) but keeps few elements outside SP: BH 1, Rio 47.
     The 2–5 y bin (23 %) is closer to >5 y than to <2 y, so 2 y is the stricter, defensible choice if the list
     must be precise. 5 y is the minimum.
   - Also drop construction with an `opening_date` in the past. That is 8 elements in Rio and 30 in SP, and one
     failure here (rio-const-08) had it.
2. **Brownfield: keep it, without an age filter.** About two thirds are still vacant (65 %, CI 41–83), and no age
   effect was detected. The label "Vacant lot" is right more often than not.
3. **Better source for building sites.** Receita Federal's **CNO (Cadastro Nacional de Obras)** lists registered
   building works with address and status, including active (02) and stalled (14). It is the alternative to OSM
   for this category (noted in `scanner/places/README.md`). Not downloaded here.

## Limits

- **Small n.** There are 45 construction and 17 brownfield elements, so the CIs are wide. BH has only 2
  brownfield elements in all of OSM, and the BH sample is close to a census of 25.
- **One labeller, no second pass.** Labels from 15–50 cm imagery cannot see inside a lot. "Active" means visible
  works (earthworks, formwork, cranes, unfinished frames). A site with work paused for a few weeks looks the same.
- **Imagery age.** Rio's photo is from H1 2024, 2.4 years before today. Sites active then may have finished since,
  e.g. rio-const-22 has `opening_date` 2025-06. So Rio's 2–5 y share is an upper bound for today. Rio's <2 y
  share describes the site *before* the edit. BH's imagery is 11 months old.
- **Age is a proxy.** The last-edit date is not the date the tag was set. Any edit, including bots and
  tag-cleanups, resets it.
- **BH relations.** Three BH relations were labelled from the centre point only.
- **Labels are subjective at the margins.** Wooded urban lots count as vacant, while natural marsh and woodland
  count as other. A partly built-on brownfield (rio-brown-37, -38: small sheds) counts as vacant.

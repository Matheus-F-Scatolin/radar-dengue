# Strategic points: a better source than OpenStreetMap

17 Nov 2026. Code: `scanner/places.py`. Not yet wired into `scan.py` (see [Integration](#integration)).

"Pontos estratégicos" are the place types Brazil's zoonoses services inspect every 15 days because they hold
many water-collecting containers: tyre shops, scrap yards, recycling depots, car repair, cemeteries, building
sites. `scan.osm_points()` takes them from OpenStreetMap, which has almost none in Brazilian cities.

## Result

Counts within 500 m. OSM is `scan.osm_points()` run on 17 Nov 2026; the others are `places.strategic_points()`.

| Point | OSM | Overture | PBH register (fixed premises) | PBH + Overture, deduplicated |
|---|---|---|---|---|
| Venda Nova, BH (−19.8165, −43.9555) | 0 | 10 (9 car repair, 1 tyres) | 34 (30 car repair, 3 tyres, 1 scrap) | 41 (36 car repair, 4 tyres, 1 scrap) |
| Pampulha, BH (−19.852, −43.985) | 0 | 1 car repair | 1 car repair | 2 car repair |
| Itaquera, São Paulo (−23.5400, −46.4560) | 0 | 11 (8 car repair, 3 tyres) | n/a | 11 |
| Madureira, Rio (−22.8711, −43.3378) | 1 car repair | 1 car repair | n/a | 1 |

Pampulha is a residential lakeside area, so a low count there is plausible. Madureira is a busy commercial
district, so 1 is too few: Overture's coverage of Rio looks thin (3,861 places in these categories citywide,
against 2,548 in BH, which has a third of Rio's population).

City totals:

| | Overture (Brazil extract) | PBH register, fixed premises |
|---|---|---|
| BH | 2,548: 2,215 car repair, 277 tyres, 43 recycling, 9 scrap, 4 cemeteries | 9,819: 7,893 car repair, 1,077 tyres, 684 scrap, 161 recycling, 4 cemeteries |
| São Paulo | 14,360: 12,751 car repair, 1,254 tyres, 297 recycling, 54 scrap, 4 cemeteries | n/a |
| Rio | 3,861: 3,492 car repair, 292 tyres, 64 recycling, 11 scrap, 2 cemeteries | n/a |
| Brazil | 146,596 | n/a |

In BH the municipal register has about 4× as many tyre shops and 75× as many scrap yards as Overture.

**Run time.** OSM: 27–40 s per call from Overpass, and calls sometimes fail. Here the slow part runs once, in
`build`. The Overture extract for all of Brazil takes 200 s (DuckDB reading Overture's public S3 bucket) and
makes a 5.2 MB file. The PBH extract takes 42–70 s (about 20 API pages, 1 s apart). A query reads the local files:
0.2 s for the first call, under 10 ms after that.

## Geocoding accuracy

No ground truth exists, so these are three indirect checks.

1. **Overture vs the PBH register, BH-wide.** For each Overture point, the distance to the nearest PBH point
   of the same kind:

   | Overture kind | n | PBH same kind ≤ 30 m | ≤ 100 m | PBH any strategic kind ≤ 100 m |
   |---|---|---|---|---|
   | tyres | 277 | 42% | 55% | 72% |
   | car repair | 2,215 | 46% | 66% | 68% |
   | scrap | 9 | 56% | 67% | 78% |
   | recycling | 43 | 7% | 9% | 60% |

   Where the two sources agree, they mostly agree within 30 m. Recycling disagrees because Overture's
   `recycling_center` covers collection points and NGOs, while the register uses CNAE codes for waste
   trade. Overture's `confidence` field does not separate good from bad: tyres with confidence ≥ 0.5 match
   PBH within 100 m 57% of the time, against 47% below 0.5. So `min_confidence` defaults to 0.
   In the other direction, only 21% of PBH tyre shops and 2% of PBH scrap yards have an Overture point
   within 100 m. Overture misses most of them.
2. **Imagery.** Fourteen points were checked on Esri z19 crops: 8 PBH and 1 Overture in Venda Nova, and 5
   Overture in Itaquera. Twelve fall on a built lot facing a street. One Overture point (confidence 0.28)
   and one PBH point fall in tree canopy inside a block. The trade itself cannot be seen from above. Two
   Itaquera Overture tyre points 10 m apart look like one shop listed twice.
3. **Street-name check (Overture, Nominatim reverse geocoding).** The test covered all 22 Overture points within 500 m of Venda Nova, Itaquera and
   Madureira. For each point, the street in its own address was compared with the street OSM finds at its
   coordinates. Addresses were held in memory only. 17 of 22 (77%) are on their own street: 10 of 11 in
   Itaquera, 7 of 10 in Venda Nova and 0 of 1 in Madureira. For the other 5, Nominatim's point for the named
   street lies 52, 91, 192 and 304 m away, and one street was not found. That is a rough bound, because
   Nominatim returns one point per street, not the nearest stretch. Most Overture points sit at the right
   street front. Some are a block or more off.

The PBH points are probably at lot or building level. 2,273 of the 9,819 fixed-premises rows share
coordinates with another row (at most 14 at one point), which fits shopping arcades and multi-unit
buildings.

## Sources compared

| Source | Coverage | Licence | Coordinates | Personal data | Verdict |
|---|---|---|---|---|---|
| **PBH Atividade Econômica** (dados.pbh.gov.br/dataset/atividade-economica), monthly, latest 3 Nov 2026, 576,502 rows | BH only | CC-BY (CKAN `license_id: cc-by`) | Yes, `GEOMETRIA` WKT point in EPSG:31983 | Yes: `NOME`, `NOME_FANTASIA`, `CNPJ`, address. About 64% of borracharias are MEIs, and some MEI names contain a CPF. **We request only** `ID_ATIV_ECON_ESTABELECIMENTO, CNAE_PRINCIPAL, CNAE, FORMA_ATUACAO, IND_POSSUI_ALVARA, GEOMETRIA`. | **Use for BH** |
| **Overture Maps Places**, release 2026-10-21.0 | All of Brazil, uneven (thin in Rio) | CDLA-Permissive-2.0 (all rows). 1,494 rows also Apache-2.0 (Foursquare), 574 also CC0 (AllThePlaces) | Yes | Business names, phones, emails, addresses, all **not read** | **Use as the national fallback** |
| OpenStreetMap (Overpass) | Good for land use (cemeteries, construction, landfill), almost no businesses | ODbL | Yes | No | Keep for land use only |
| Receita Federal CNPJ (Estabelecimentos) + IBGE CNEFE 2022 geocoding | All of Brazil, every registered firm | CNPJ: not verified (dados.gov.br returned 401). CNEFE: published as public, no licence stated | No, needs geocoding | Yes: MEI company names are owner names, and the Sócios files have CPFs. Read only CNAE, situação and address fields | **Next step** for SP, Rio and other cities |
| Municipal registers of pontos estratégicos | None published in BH, SP or Rio. SP's dengue plan gives only a total (2,607 PEs in 2022/23). | n/a | n/a | n/a | A LAI request to each zoonoses service is the only route |
| SP GeoSampa WFS (`equipamento_cemiterio` 46, `ecoponto` 128, `central_triagem_cooperativa` 24) | São Paulo | CKAN copies are CC0 / CC-BY; WFS licence not verified | Yes, EPSG:31983, BBOX filter works | None seen | Worth adding for SP cemeteries and recycling |
| BH cemetery datasets (`cemiterio-publico` 4, `cemiterio-particular` 3), `galpao-reciclagem` 8 | BH | CC-BY | Polygons and points | None | Small, worth adding |
| Rio data.rio / pgeo3 | No alvará register with coordinates found | n/a | n/a | n/a | Nothing usable |
| Foursquare OS Places | Brazil | Apache-2.0 | Yes | Names | The public S3 bucket is now empty, and access needs a sign-up. Overture already carries part of it. |
| Google Places API | Best coverage | Terms forbid caching and storing results; paid | n/a | n/a | Not used (the repo rule says no Google sources) |

### CNPJ + CNEFE, tried on 1 of 10 files

A subagent tried this in BH on one of the ten Estabelecimentos files: 4.75M rows, 22,235 active in BH,
677 matching the codes.

- **Geocoding against CNEFE 2022.** Coordinates were found for 96% of rows:
  - CEP + street + number: 74.9%
  - same street and number with another CEP: 10.2%
  - nearest number on the same street: 7.7%
  - CEP centroid: 3.5%
- **Compute time:** about 12 s.
- **Download:** about 6 min per file at about 1 MB/s. All 5.4 GB would take about 90 min.
- **Download location:** monthly folders now sit on a Nextcloud share,
  `https://arquivos.receitafederal.gov.br/index.php/s/YggdBLfdninEJX9` (WebDAV:
  `public.php/webdav/2026-11/EstabelecimentosN.zip`). The old `dados_abertos_cnpj/` paths return 404.
- **File format:** no header, `;` separator, latin-1.
- **Município codes** are Receita's own (TOM): BH 4123, São Paulo 7107, Rio 6001.
- **CNEFE files** are per município, under `ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/
  Censo_Demografico_2022/Arquivos_CNEFE/CSV/Municipio/`. Zip sizes: BH 33 MB, SP 177 MB, Rio 90 MB.
- **Two leads not tested:**
  - CNEFE species 6 rows carry a free-text establishment description, already geocoded. In BH it has 768
    tyre hits, 475 scrap and 260 recycling, as of 2022.
  - Receita's **CNO (Cadastro Nacional de Obras)**, `Dados/Cadastros/CNO/cno.zip`, 340 MB, lists
    building sites with address and status (02 active, 14 stalled). It is the only source found for
    building sites, a stalled site being the worse case. Its owner-name field is blank for individuals.

## CNAE codes used (PBH source)

Descriptions are from IBGE's CNAE API (`servicodados.ibge.gov.br/api/v2/cnae/subclasses/<code>`), 17 Nov 2026.

| Code | Description | Kind |
|---|---|---|
| 4520-0/06 | Serviços de borracharia para veículos automotores | tyres |
| 2212-9/00 | Reforma de pneumáticos usados | tyres |
| 4530-7/05 | Comércio a varejo de pneumáticos e câmaras de ar (**main activity only**) | tyres |
| 4687-7/03 | Comércio atacadista de resíduos e sucatas metálicos | scrap_yard |
| 4687-7/02 | Resíduos e sucatas não metálicos, exceto papel e papelão | scrap_yard |
| 3831-9/01, 3831-9/99 | Recuperação de sucatas de alumínio / de materiais metálicos | scrap_yard |
| 4687-7/01 | Resíduos de papel e papelão | recycling |
| 3832-7/00, 3839-4/99, 3839-4/01 | Recuperação de plásticos / outros materiais; usinas de compostagem | recycling |
| 9603-3/01 | Gestão e manutenção de cemitérios (**main activity only**) | cemetery |
| 4520-0/01 to /04, 4543-9/00 | Mecânica, funilaria e pintura, elétrica, alinhamento; motos | car_repair |

Excluded: 4520-0/05 (car wash), 4520-0/07 (accessories), 3811-4/00 (waste collection firms), 9603-3/03
(burial services; *not* cemeteries).

Two codes count only as the main activity. At Venda Nova, 6 of 9 "tyre" hits had 4530-7/05 as a secondary
code on parts shops, and both "cemetery" hits were one funeral office with 9603-3/01 as a secondary code.
Other codes count as secondary codes too, because a mechanic that also does borracharia work handles tyres.

Records whose `FORMA_ATUACAO` lacks "ESTABELECIMENTO FIXO" are dropped by default (`fixed_only=True`). Those
are home, street, door-to-door or online businesses. That leaves 9,819 of 12,800 rows. The point of a
non-fixed MEI is often the owner's home.

## Recommendation

1. **BH: use the PBH register, add Overture, keep OSM for land use.** The PBH register is official, CC-BY,
   already geocoded, refreshed monthly, and about 4× denser than Overture for tyre shops. Overture adds
   unlicensed shops (7 extra points at Venda Nova after deduplication). OSM stays the source for
   cemeteries, building sites and landfills, which neither business source covers. Public cemeteries are
   run by the prefeitura and have no alvará, so the register has only 4.
2. **Other cities, for now: Overture.** It covers the whole country from one 5 MB extract and is better than
   OSM everywhere tested, but it is thin in places (Madureira) and misses most scrap yards.
3. **Next: CNPJ + CNEFE for the other cities.** It covers every registered firm, so it should approach the
   PBH register's density everywhere. Two things must happen first: verify the Receita licence, and run the
   90-minute download once per month in a background job that keeps only CNAE, situação, address fields
   and the geocoded point. Add CNO for building sites, and GeoSampa layers for São Paulo cemeteries and
   ecopontos.
4. **Copy.** A register entry shows a licensed activity at that address. It does not show tyres in the
   open. Show these as "places to check". Label the source and its date (for example "Prefeitura de Belo
   Horizonte, Atividade Econômica, Nov 2026", and "Overture Maps Foundation" plus the source dataset).
   CC-BY requires that attribution.

## Land use checked on imagery (17 Nov 2026)

A test (17 Nov 2026; scripts and results in git history, commit `ab09525`) checked OSM cemeteries, building
sites and waste sites in BH, SP and Rio against official lists and aerial imagery. As a result, register cemeteries are dropped (`SKIP_KINDS`), and `scan.osm_points()` merges
split cemetery and waste elements, drops building sites last edited more than 5 years ago or already opened,
and drops landfills tagged or named as closed. Details in `docs/decisions.md`.

## Integration

Not done here: `scan.py` is being changed in another session.

```python
import places
pts = places.dedup(osm_points(lat, lon, radius), places.strategic_points(lat, lon, radius))
```

- `strategic_points` returns `kind, lat, lon, area_m2=None, name=None` like `osm_points`, plus `source`
  (`pbh-atividade-economica` or `overture`), `ref` (`pbh:<id>` or `overture:<gers id>`), `detail` (CNAE
  code or Overture category) and `confidence` (Overture only).
- Every kind it emits is already in `scan.KINDS`.
- `scan.py` currently overwrites `source` (`"osm" if "osm" in o else ...`). It needs to keep an existing
  `o["source"]`.
- Build the extracts once (`.venv/bin/python scanner/places.py build`). They live in
  `scanner/cache/places/`, which is gitignored. If no extract exists, `strategic_points` returns `[]`.
- The build step needs `duckdb` (installed in `.venv` as 2.0.0; not yet in `requirements.txt`). Queries
  need only the standard library, and the PBH build also uses `pyproj`.

## Limits

- **Both sources are about businesses, not containers.** Neither says whether tyres or scrap are stored
  outdoors.
- **The PBH register lists licensed activities.** A closed shop may linger until its alvará lapses, and
  informal borracharias are missing.
- **Overture is mostly Meta business pages** (143,958 of 146,596 rows). Some are stale, some are
  duplicates, and the `confidence` field does not help (see above).
- **The PBH query uses CKAN full-text search** on the `CNAE` field. Each hit is re-checked against the code
  list, so false hits are dropped. A record could still be missed if the search index misses it.
- **Coverage and placement were not checked on the ground.** The accuracy figures above are agreement
  between sources and placement on imagery, not verification.

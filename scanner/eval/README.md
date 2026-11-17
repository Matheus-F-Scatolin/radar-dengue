# Detector eval set (17 Nov 2026)

How well does the scanner's colour detector (`scan.detect` plus the `POOL_B_R` and tarp-brightness filters) find
pools, water tanks and tarps? Five cities, 19 neighbourhoods, 704 detector candidates and 600 random 30 m tiles.
Format and label set: `SPEC.md`. Rebuild the table: `.venv/bin/python scanner/eval/summarize.py`.

**Labels are silver.** Claude Opus 5.5 labelled every crop by looking at contact sheets. A blind check of 18
crops (BH and SP) agreed on 16; the two disagreements were ambiguous (shadow vs tarp, translucent roof vs
pool enclosure). Human audit (owner, 17 Nov 2026; `scanner/eval_review/`): 67 of the 305 sampled candidates,
no tiles. The human picked the model's class on 55 of 57 scored rows (96%, 95% CI 88–99%; 97% weighted for the
oversampling); 9 were marked unsure. Pools 29/30, tarps 1/2, every not-a-target class confirmed; both
disagreements are DF crops the human saw as roofs (one called tarp, one pool). The owner accepted the silver
labels as they are. Tile counts and water tanks (2 audited) remain unaudited.

## Cities

| City | Imagery | Licence | Year | m/px used | Neighbourhoods |
|---|---|---|---|---|---|
| BH | Esri World Imagery, cached tiles only (0 requests) | Esri terms, not redistributable | Dec 2025 | 0.28 | Venda Nova ×3, Pampulha |
| São Paulo | GeoSampa ORTO_RGB_2020 (WMS) | CC BY-SA 4.0 | 2020 | 0.27 | Paraisópolis, Itaim Paulista, Jardim Europa, República |
| Rio | IPP Mosaico_2024 (ImageServer) | CC BY 4.0 | 2024 | 0.275 | Rocinha, Irajá, Barra/Jardim Oceânico, Copacabana |
| Recife | PE3D via ESIG (ImageServer) | PE3D terms: free use with credit | 2015 | 0.30 (0.5 native) | Brasília Teimosa, Iputinga, Casa Forte, Boa Viagem |
| DF | GDF FOTO_2015 (ImageServer) | Public domain per a 2018 e-SIC reply quoted on the OSM wiki; no licence page found | 2015 | 0.27 | Sol Nascente, Ceilândia, Lago Sul, Asa Sul |

Each city's `README.md` has the source URL, the licence text, requests used and caveats.

## Results

"Passed" = kept by the scanner's filters. "Real" = labelled pool or water tank. Tile pool hit = a tile with a
labelled pool has a passing pool candidate inside it (a recall proxy; a lower bound in neighbourhoods where
only 60 of the candidates were labelled: Pampulha, Barra, Lago Sul and all of Recife).

| City | Candidates | Passed | Real among passed | Real pools/tanks the filter dropped | Tiles with a pool | …with a passing hit | Water tanks counted in tiles |
|---|---|---|---|---|---|---|---|
| BH | 137 | 98 | 73 (74%) | 6 | 10 | 6 | 10 |
| São Paulo | 87 | 57 | 25 (44%) | 14 | 9 | 2 | 98 |
| Rio | 146 | 78 | 54 (69%) | 37 | 19 | 5 | 306 |
| Recife | 240 | 89 | 2 (2%) | 9 | 9 | 0 | 41 |
| DF | 94 | 74 | 57 (77%) | 4 | 9 | 5 | 35 |
| **All** | **704** | **396** | **211 (53%)** | **70** | **56** | **18 (32%)** | **490** |

30 of the 396 passing candidates are labelled unsure; they count as not real above.

## What it says

1. **Precision follows wealth, not the detector.** In the high-income pool areas the passing hits are 90–96%
   pools (Pampulha 52/56, Barra 36/38, Jardim Europa 18/20, Lago Sul 53/55). Everywhere else it is 0–62%:
   Itaim Paulista 3/19, Rocinha 4/13, Sol Nascente 1/9, all of Recife 2/89. The false hits there are blue
   roofs, translucent roof strips, shadows with a blue cast and vehicles.
2. **The pool colour cut does not transfer between sources.** `POOL_B_R = 80` was set on Esri. It drops 70 real
   pools/tanks, 37 of them in Rio (real pools there score b_r 54–78, blue metal roofs 39–61) and every real pool
   in Recife (20–70). The tarp branch is mostly noise outside BH (SP: 5 real tarps of 36 kept; Recife: 65 of
   89 kept are shadows).
3. **Recall is low.** Of 56 tiles that contain a pool, 18 have a passing pool hit (32%, lower bound).
4. **Water tanks are where the people are, and the detector finds none.** 490 tanks were counted in the
   tiles, 259 of them in Rocinha and 67 in Paraisópolis; the "tank" kind (blobs under 6 m²) found 1 real
   tank in BH and a handful elsewhere, all lidded or unclear. Tank counts are rough (about 4 px per tank).
5. **No open tank was seen in 600 tiles.** At ~0.28 m/px a tank's lid cannot be judged. Whether a tank is
   open cannot come from this imagery; the product must not imply it can.

Taken together: today's detector mostly finds pools in rich neighbourhoods, which is the opposite of where
dengue weighs most. A source-independent classifier on crops (fixes 1–2) and a water-tank detector (fixes 4)
are the next steps; neither can fix 5.

## Limits

- Silver labels, one labeller; a human audit of 67 candidates agreed on 96% (none of the tiles audited).
- Small n per neighbourhood (9–60 candidates); 19 neighbourhoods; Recife and DF imagery is from 2015 and
  Recife's is 0.5 m native, so its numbers mix detector failure with coarse, hazy pixels.
- BH covers only Venda Nova and Pampulha: the zoom-18 cache is a checkerboard, so no favela or central area.
- The pool and tarp lists are not deduplicated against each other in `scan.py`; a few objects appear twice
  (noted in the city CSVs).
- 5 cities × ~4 neighbourhoods was one design; no other thresholds or variants were tested.

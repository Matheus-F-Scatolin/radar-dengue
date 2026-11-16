# What marks BH's dengue hotspots? Four hypothesis sets, 152 health-centre catchments

## Short answer

1. **Hotspots are stable.** The same catchments lead season after season.
   - Incidence rank in 2010-16 predicts 2024 at ρ 0.53 and 2019 at ρ 0.66.
   - The 2010-16 top fifth holds 13% of residents. It had 12 of 2024's top 30 catchments and 22% of 2024's cases.
   - Chart: `history_predicts.png`. Details: `history/`.
2. **The hotspots are low-rise neighbourhoods of houses** in Norte, Nordeste and Venda Nova, not favelas.
   - House share stays linked at the same literacy: ρ +0.34, q 0.002.
   - The favela share is not linked.
   - Details: `city-data/`.
3. **Satellite texture is a census proxy, not extra information.**
   - Imagery predicts literacy at ρ 0.77 and house share at 0.71.
   - It predicts incidence at 0.43, below the census at 0.60.
   - Every imagery feature drops to zero once literacy and house share are controlled. This covers grey roofs, shadow, pools and tarps, and street grid.
   - Details: `imagery-texture/`.
4. **One satellite signal adds something: surface temperature.** Within a regional, at the same literacy, house share and catchment size, hotter catchments had more dengue.
   - Season by season it holds in every epidemic from 2010 to 2019: ρ +0.20 to +0.36, all p < 0.05.
   - It is pooled over 7 seasons, from Landsat surface temperature on built ground, Oct 2023 to Mar 2024: partial ρ +0.28 (p 0.001).
   - Low ground near streams (HAND) goes the same way: ρ −0.16 to −0.25 for 2010-2019.
   - Neither holds in 2023 or 2024, when the epidemic reached almost everywhere.
   - In leave-one-regional-out prediction of the chronic score, out-of-sample ρ is:

     | Model | Out-of-sample ρ |
     |---|---|
     | Census | 0.51 |
     | Census + heat | 0.56 |
     | Census + heat + stream height | 0.58 |

   - Chart: `heat_seasons.png`. Code: `heat_seasons.py`.
5. **Elevation splits the city north to south.**
   - The lower regionais have more cases: across the 9 regionais, ρ −0.68.
   - Within a regional, elevation adds nothing.
   - With 9 regionais, warmth cannot be told apart from anything else that differs north to south.
   - Details: `environment/`.

## Tests run

| Set | Variables | Tests | Survive SES controls (q < 0.05) |
|---|---|---|---|
| Census + PBH open data + OSM (`city-data/`) | 46 | 138 | none on 2024; house share with literacy only |
| Imagery texture, Esri cache (`imagery-texture/`) | 35 | 175 | none (one artefact) |
| Open satellite: Sentinel-2, Landsat LST, DEM (`environment/`) | 34 | 102 | none on 2024 |
| All of the above vs the 2010-2024 chronic score (`join.py`) | 115 | 345 | heat and HAND (above); several poverty markers with the "wrong" sign |

### Controlled hits on the chronic score

- **Poverty markers with negative partial ρ** include crowding, children and garbage. Literacy and house share already carry this, so the negative signs are suppression, not findings.
- **Heat and HAND are the exceptions:**
  - Neither is a census variable.
  - Both hold season by season.
  - Heat survives a control for Landsat cloud cover. The north was less cloudy.
- **Leave-one-regional-out, census + all 34 environment features scores ρ 0.68** on the chronic score (`join_cv.csv`). This is above census + heat. A 34-feature ridge on 152 points is fragile, so the 3-feature model is the one to quote.

## Caveats

- **Cases.** Only cases notified by health centres count, which is 52% of the total. Better-off areas use private care, so they are undercounted.
- **Heat dates.** Heat was measured in 2023-24 and is assumed to be a stable property of the urban fabric. Its strongest link is with 2010.
- **Spatial autocorrelation.** Neighbouring catchments are alike (Moran's I 0.37), so p-values are too small.
- **Season-by-season tests.** These were chosen after the pooled result was seen. The repeated sign is the evidence, not any single p.
- **Catchment size.** Small catchments have noisier incidence and higher chronic scores (ρ −0.60 with size). Log population is controlled in `heat_seasons.py`.

## What this means for the argument

- **The satellite cannot show what we hoped.** Pools and water tanks don't mark where dengue is.
- **What the satellite can do:**
  - Map the stable, low-rise housing fabric where dengue keeps returning, as a census proxy that updates faster than the census.
  - Add a heat layer, which is real but modest.
- **Case history is the strongest single predictor.** The map of where to look is mostly already in SINAN.

## Follow-up: visible objects season by season (`visible_objects.py`)

Same controls as above (literacy, house share, log population, regional), one test per season. Chart: `visible_objects.png`.

| Feature | Chronic score | Seasons with ρ > 0 (of 7) | Significant seasons |
|---|---|---|---|
| Hotter ground (Landsat) | +0.28 (p 0.001) | 7 | 2010, 2013, 2015, 2016, 2019 |
| Houses on low ground by a stream | +0.20 (p 0.02) | 7 | none on its own |
| Small open water < 6 m² | +0.14 (n.s.) | 5 | 2019 (+0.18) |
| Pools | +0.11 (n.s.) | 5 | 2015 (+0.24) |
| Blue tarps | −0.04 | 2 | 2023, negative |

- **Small open water.** The detector's "tank" class is any cyan blob under 6 m². In the chronic hotspots this means:
  - mostly small backyard pools and open water tanks on house lots (`tank_examples.jpg`);
  - plus some false hits, for example a blue car.
- **The pool-count sign has flipped.** Earlier, pool count looked protective. Once wealth and size are held fixed, it leans positive in the 2010-2019 seasons.
- **Strength of evidence.** It is weak: one significant season out of seven. Treat it as a working hypothesis, not a finding.

## Follow-up: trees, woods and streams next door (`green-water/`)

- **No green or water feature goes with more dengue after controls.** This was 57 features × 8 outcomes × 3 specs, with BH over 1,368 tests.
- **Woods within 100 m of residents go with less chronic dengue.** Partial ρ is −0.28, q 0.035, negative in 7 of 7 seasons.
  - This is the heat gradient again: the two correlate at −0.64 after controls.
  - With heat and low ground in the model, the woods link halves to −0.14 and is no longer significant.
- **Streams next door: null.**
  - Open streams look positive only before controls, because they run through poorer areas.
  - Canalised stream length is weakly positive (+0.22, q 0.09). It falls to +0.11 once low ground is controlled.
- Charts: `green-water/seasons.png`, `green-water/woods_scatter.png`.

# Satellite research: what can be seen from above

Copied from the dengue-alert repo (`analyses/`, 16 Nov 2026; private). Only the write-ups and two summary figures
came over (`02-foci-vs-cases-bh.svg`, `05-other-cities.png`); the scripts, raw data and per-test CSVs stay in that
repo. File names, scripts and charts mentioned inside the write-ups refer to that repo unless they are listed
below. `low-ground-dsm/` is the exception: it was run here and has its own script.

| File | Question | Answer |
|---|---|---|
| [01-detector-brumadinho.md](01-detector-brumadinho.md) | Can a colour detector find pools, tarps and open water? | Yes, as a proof of concept. No case data. |
| [02-foci-vs-cases-bh.md](02-foci-vs-cases-bh.md) | Do BH catchments with more visible pools and tarps have more dengue? | No. Pools and tarps mark wealth; with literacy and house share controlled, ρ ≈ 0. Figure: [02-foci-vs-cases-bh.svg](02-foci-vs-cases-bh.svg). |
| [03-hotspot-hypotheses-bh.md](03-hotspot-hypotheses-bh.md) | What marks BH's hotspots? | They are stable and in low-rise house neighbourhoods. Case history is the best predictor. Of the satellite signals, only surface heat and low ground by a stream survive the wealth controls. |
| [04-trees-and-streams-bh.md](04-trees-and-streams-bh.md) | Do trees and streams matter? | Woods next door go with less dengue, but that is the same gradient as heat. |
| [05-other-cities.md](05-other-cities.md) ([method](05-other-cities-method.md)) | Does it hold in São Paulo, Rio, Recife, Campinas? | Heat repeats in 4 of 5 cities (partial ρ +0.27 to +0.47). Low ground in 3 of 5. Objects are not a general marker; grey slabs in SP and objects in house-dominated areas are the exceptions. Figure: [05-other-cities.png](05-other-cities.png). |
| [low-ground-dsm/](low-ground-dsm/README.md) | Is the high low-ground share in SP high-rise floodplains an artefact of the surface model? | No. On FABDEM (buildings removed) it goes up (Vila Olímpia 72% → 84%); SP and Rio are flatter than BH, so BH's yardstick does not transfer. |

## What this means for Radar Dengue

These are the rules the product's wording has to respect.

1. **The area signals are real; say them.** Built ground that is hotter than its surroundings, and houses on
   low ground near a stream, went with more dengue at the same wealth level. `scanner/context.py` computes both.
2. **A detected object is a place to check, not a focus.** Pools, open tanks and tarps do not predict dengue at
   district scale. They are useful as a to-do list for the person and the neighbourhood: a pool is only a
   breeding site if it is untreated, and the imagery cannot tell.
3. **Most household breeding sites are invisible from above.** Plant pots, bottles, rubbish and anything under a
   roof. The product must say so, and the "what to check at home" part cannot come from the satellite.
4. **Where objects help most:** low-rise house neighbourhoods (tanks, tarps, bare concrete slabs). In apartment
   areas they say little.
5. **Case history beats every satellite layer.** If a neighbourhood's past dengue is available (SINAN by
   bairro or health-centre catchment), it should be in the risk reading.

## Statistics convention (if new tests are run)

The unit is an area (health-centre catchment, distrito, bairro). Test: Spearman on rank residuals
(`partial()` in the dengue-alert repo, `analyses/foci-vs-cases/analyse.py`), with literacy 15+, house share and
log population as controls, and regional fixed effects. Report raw and partial ρ, the per-season sign count and
Benjamini–Hochberg q over every test run. Label subgroup searches as exploratory. A null is a result.

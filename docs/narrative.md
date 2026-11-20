# Narrative

The story Radar Dengue tells, and the facts it can lean on. The landing page is being rewritten from zero; this
file is the input for that work, not the copy itself. UI copy is in Brazilian Portuguese (since 19 Nov 2026).

## The idea in one line

Share your location, and Radar Dengue looks at the 500 m around you from above: the places where the mosquito
can breed, and whether your block has the traits that went with more dengue. Then it tells you what to check.

Why 500 m: *Aedes aegypti* stays close to where it hatched, so the sites that can reach your house are near it.
Sources checked 16 Nov 2026:
- CDC, "Life cycle of Aedes mosquitoes" (page dated 16 Apr 2024): "In their lifetime, these mosquitoes will only
  fly a few blocks." https://www.cdc.gov/mosquitoes/about/life-cycle-of-aedes-mosquitoes.html
- Maciel-de-Freitas R, Lourenço-de-Oliveira R. 2009. Presumed unconstrained dispersal of *Aedes aegypti* in the
  city of Rio de Janeiro, Brazil. Rev Saúde Pública 43(1). doi:10.1590/S0034-89102009000100002. Mark-release-
  recapture in Olaria, Rio, Dec 2006: 50% of females flew up to 350 m and **90% up to 500 m**; mean 288 m;
  farthest 690 m (one female). The authors recommend acting in "a radius of at least 500 m" around a case.
  This is the reason for the 500 m circle.
- Do not write "it flies at most 200 m". No source supports it, and the Rio study found 69% went beyond 200 m.
- Not verified (pages unreadable): Harrington et al. 2005 (Am J Trop Med Hyg 72(2), most females stay in the
  same or next house) and Honório et al. 2003 (Mem Inst Oswaldo Cruz 98(2), up to ~800 m, known only as cited by
  Maciel-de-Freitas). Do not quote them until read.

## Why now (kept from Dengue Alert)

**A strong El Niño is under way, and strong El Niños have come before Brazil's worst dengue years.**

The forecast:
- NOAA CPC, ENSO Diagnostic Discussion, 12 Nov 2026: strong to very strong El Niño likely through Jan–Mar 2027
  (> 79% chance), with a real chance of a record-strength event. Source:
  https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/enso_advisory/ensodisc.shtml (checked 16 Nov 2026).
  Synopsis: "a strong-to-very strong El Niño likely through January-March 2027 (remaining greater than a 79%
  chance)". Chance of a historic event (3-month RONI ≥ +2.5 °C, above any El Niño since 1950): "~60%" for
  Oct–Dec and Nov–Jan. Next update 10 Dec 2026; recheck before launch.

What Brazil's health authorities said (checked 16 Nov 2026; three different sources, never mix them):
- **Press interview, 4 Nov 2026.** The Health Ministry "estimou alta de 20% a 40% de casos de dengue no próximo
  ano", and "não detalhou os dados" (Folhapress, republished by ES Hoje:
  https://eshoje.com.br/?p=907027). Attribute it as "the Health Ministry told the press" and say no data were
  given. The figure is not in the Ministry's technical note.
- **Nota Informativa nº 10/2026-CGARB/DEDT/SVSA/MS, 5 Jul 2026.** Alert about more arbovirus cases in
  2026/2027 because of El Niño.
  https://www.gov.br/saude/pt-br/centrais-de-conteudo/publicacoes/estudos-e-notas-informativas/2026/nota-informativa-no-10-2026-cgarb-dedt-svsa-ms.pdf/@@download/file
  - It names 2015/2016 and 2023/2024 as the last medium-to-strong El Niños, when "o Brasil passou por grandes
    epidemias de arboviroses".
  - InfoDengue model: about 1.7 million suspected cases in 2027 (range 1.04 to 5.6 million), about 1 million
    probable, average "semelhantes aos de 2025".
  - A super El Niño: the Southeast "poderá apresentar o dobro dos casos" vs a second half-year without El Niño;
    South about +20%; North +10%; no aggravating effect expected for the Northeast and Center-West.
  - Written when a moderate-to-strong event was forecast; the forecast is now stronger (NOAA above).
- **Fiocruz report, early Oct 2026, as reported in the same Folhapress article** (not read directly): about
  1.5 million probable cases in 2027 without El Niño; under a strong El Niño, Sep 2026 to early 2027, rises of
  49% (Northeast) to 138% (South), +85% in the Southeast. Partial period, not a full-year projection.
- Never write "the Ministry forecasts a 20–40% rise" as if it were published. Never call the Nota a 20–40% source.

**Our own evidence: the 27 state capitals** (`research/el-nino/capitals/`, 17 seasons, InfoDengue + NOAA ONI):
- The three strong El Niño summers since 2009 came before the seasons with the most capitals in a bad dengue
  year: 10, 13 and 23 of 27, against a median of 7 in other seasons (permutation p = 0.006). 2023-24, the
  national record (about 6.5 million probable cases: 6,484,890 probable cases and 5,972 deaths in 2024, Health
  Ministry Painel de Monitoramento das Arboviroses, data to 28 Dec 2024, as reported by Folha de Pernambuco:
  https://www.folhape.com.br/noticias/casos-de-dengue-em-2024-passam-de-64-milhoes-mortes-somam-59-mil/382152/), put 23 of 27 capitals in a bad year.
- Weak or moderate El Niños did not stand out (median 6). The forecast event is strong, which is why it matters.
- Caveat to keep next to it: three events, a pattern, not proof. Immunity and the virus type also decide a
  season (DENV-3 returned in 2024). This is exploratory.
- Do not lead with Belo Horizonte. BH is the most extreme capital (3 of its 4 biggest seasons followed El Niño;
  `research/el-nino/README.md`), and the Southeast without BH shows no El Niño effect. Use BH only as a
  close-up, not as the evidence.
- The heat link from BH still holds as the mechanism to name: El Niño summers ran warmer, and warmer summers
  went with bigger seasons (ρ = 0.71); rain did not (ρ = −0.24).

**From the Pacific to your block.** The same variable works at street scale. Built ground that runs hotter
than the area around it had more dengue at the same wealth level in BH, São Paulo, Rio and Recife
(`research/satellite/`). A hot El Niño summer lands hardest on the hottest blocks. That is the bridge from the
national why-now to the personal "what about my area".

## What the scan can honestly say

From `research/satellite/README.md`:

| Can say | Cannot say |
|---|---|
| Your area's built ground is hotter / cooler than the city around it, and hotter areas had more dengue at the same income. | "Your area has X% more risk." No validated risk model exists. |
| A share of the houses here sit on low ground near a stream, which went with more dengue in three cities. | That a pool, tank or tarp is a focus. A treated pool is not one; imagery cannot tell. |
| Here are N places from above worth checking: pools, open tanks, tarps, ponds, tyre shops, scrap yards. | That no visible sites means no risk. Most household foci (pots, bottles, rubbish, anything under a roof) are invisible from above. |
| When the image was taken. | That the image shows today. Captures can be months or years old. |

## Health guidance (kept from Dengue Alert)

Rule: the product never gives its own medical advice. It quotes the Health Ministry verbatim, in Portuguese,
with any English translation labelled as ours, and links to the page.

Source: Ministério da Saúde, "Dengue" (Saúde de A a Z),
https://www.gov.br/saude/pt-br/assuntos/saude-de-a-a-z/d/dengue (accessed 10 Nov 2026). Recheck before launch.

- **When to seek care.** "Todo indivíduo que apresentar febre (39°C a 40°C) de início repentino e apresentar
  pelo menos duas das seguintes manifestações - dor de cabeça, prostração, dores musculares e/ou articulares e
  dor atrás dos olhos – deve procurar imediatamente um serviço de saúde, a fim de obter tratamento oportuno."
- **Most common signs and symptoms.** "Febre alta; Dor de cabeça e/ou atrás dos olhos; Enjoo; Moleza; Dor nas
  articulações; Manchas vermelhas no corpo."
- **Warning signs of severe dengue.** "Dor na barriga intensa; Vômitos frequentes; Tontura ou sensação de
  desmaio; Dificuldade de respirar; Sangramento no nariz, gengivas e fezes; Cansaço e/ou irritabilidade."
- **At home.** "Não se automedicar e procurar imediatamente o serviço de urgência em caso de sangramentos ou
  surgimento de pelo menos um sinal de alarme."

Our English translations of these are in the dengue-alert repo, `shared/content.js` (`MOH_GUIDANCE`).

## Principles carried over

- Every number shown has a source the page names.
- Limits are stated next to the claim, not hidden: imagery date, what cannot be seen, correlation not proof.
- Colour carries meaning. The old site used two families: heat (orange, `#E8501F`) for cases, temperature and
  risk; water (teal, `#1F8A94`) for rain, standing water and larvae; warm neutrals for the rest. A good fit for
  this product too, but the new landing is free to choose again.

## What changes from Dengue Alert

- **Location is now the input.** Dengue Alert promised "no location access". Radar Dengue needs a point. Open
  decision: how it is collected (browser geolocation, typed address, or a tap on a map), whether it leaves the
  device, and what is stored. The default should be: nothing stored, nothing logged, no third party gets it
  except the imagery and map requests a scan needs.
- **Any city, not one frozen week.** The scanner runs for any point in Brazil. The area-context reference for
  low ground is still BH's (`BH_REF` in `scanner/context.py`); heat is relative to the area around the point.
- **The audience is the resident first.** The municipal health secretary view of Dengue Alert is not carried
  over. A neighbourhood or community-agent view could come back later.

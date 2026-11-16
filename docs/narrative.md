# Narrative

The story Radar Dengue tells, and the facts it can lean on. The landing page is being rewritten from zero; this
file is the input for that work, not the copy itself. UI copy is in English.

## The idea in one line

Share your location, and Radar Dengue looks at the 500 m around you from above: the places where the mosquito
can breed, and whether your block has the traits that went with more dengue. Then it tells you what to check.

Why 500 m: *Aedes aegypti* rarely flies more than a few hundred metres in its life, so every site that can
reach your house is inside that circle.

## Why now (kept from Dengue Alert)

**El Niño is expected to push dengue up in 2027.**

- On 4 Nov 2026, Brazil's Health Ministry told the press it expects dengue cases to rise **20% to 40%** next
  year under El Niño. It did not publish the figures behind it.
- Sources, checked 10 Nov 2026:
  - Folhapress, 4 Nov 2026, as republished by ES Hoje: https://eshoje.com.br/?p=907027
  - Ministério da Saúde, Nota Informativa nº 10/2026 (arboviruses and El Niño, 2026/2027):
    https://www.gov.br/saude/pt-br/centrais-de-conteudo/publicacoes/estudos-e-notas-informativas/2026/nota-informativa-no-10-2026-cgarb-dedt-svsa-ms.pdf/@@download/file
- Always say the figures were not detailed. Cite the press report and the Nota, never "the Ministry
  published a forecast".

**Our own evidence that El Niño matters** (`research/el-nino/`, Belo Horizonte, 17 seasons):
- 3 of the 4 biggest dengue seasons followed an El Niño summer.
- Median January–June cases: 105,805 after El Niño, 6,552 after La Niña.
- The link we can show is heat: El Niño summers ran +0.5 °C warmer, and warmer summers went with bigger seasons
  (ρ = 0.71). Rain did not (ρ = −0.24); the wettest summer had one of the smallest seasons.
- Caveat to keep next to it: a pattern, not proof. Immunity and the virus type also decide a season, and
  2012-13 was big without El Niño.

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

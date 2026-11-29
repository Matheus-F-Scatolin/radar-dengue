# Radar Dengue

![Uma fêmea de Aedes aegypti pousada num braço, quadro do filme do projeto](docs/img/hero.jpg)

**Compartilhe a sua localização e veja, de cima, os lugares a checar nos 500 m ao seu redor.**

Hack Brasil 2026 · trilha Saúde & bem-estar

[Abrir o Radar Dengue](https://radar-dengue-118125344609.southamerica-east1.run.app/) ·
[Ver um exemplo](https://radar-dengue-118125344609.southamerica-east1.run.app/demo/?start=example) ·
[Assistir ao vídeo](https://github.com/Matheus-F-Scatolin/radar-dengue/releases/tag/film-v1)

## Por que agora

A NOAA (12 nov 2026) dá mais de 79% de chance de um El Niño forte a muito forte entre janeiro e março de 2027.
Nas 27 capitais, os três verões de El Niño forte desde 2009 vieram antes de temporadas com 10, 13 e 23 capitais
em ano ruim de dengue, contra uma mediana de 7 nas outras temporadas (InfoDengue + NOAA ONI, 17 temporadas). Três
eventos são um padrão, não uma prova: a imunidade e o sorotipo também decidem uma temporada.

## O que faz

- **Para quem mora ali:** piscinas, caixas d'água e lagos vistos em imagens aéreas e de satélite, mais
  borracharias, ferros-velhos e obras de mapas abertos e cadastros de empresas. Cada um é um lugar para checar.
- **Para o agente de saúde:** os mesmos lugares viram uma rota a pé pelas ruas.
- **Sobre a área:** dois traços que andaram junto com mais dengue em cidades brasileiras: chão construído mais
  quente que o entorno e casas em terreno baixo perto de um córrego.

O ponto exato que a pessoa compartilha nunca sai do navegador: o servidor recebe um ponto arredondado.

## Como funciona

![Como as partes se encaixam: navegador, Cloud Run, Modal e os dados abertos](docs/diagrams/system.svg)

Um scan lê várias fontes ao mesmo tempo, e os lugares chegam ao app conforme cada fonte termina.

![Um scan: as etapas rodam ao mesmo tempo](docs/diagrams/scan.svg)

Os detectores de piscinas e caixas d'água são RF-DETR treinados por nós. Para que um scan não espere minutos,
eles rodam numa GPU da Modal, e o scan cai para a CPU do Cloud Run se algo falhar.

![Os detectores: treino e quanto tempo levam em cada máquina](docs/diagrams/detectors.svg)

| O que fizemos | Ganho |
|---|---|
| Inferência em float16 | 3,5x mais rápido na GPU da Apple (7,4 s para 2,1 s); piscinas idênticas, 247 de 248 caixas d'água mantidas |
| Pular as janelas fora do círculo do scan | cerca de 13% a 15% menos janelas, mesmos achados |
| Detectores numa GPU da Modal | 1,3 s de inferência numa A10G, contra 60 a 120 s na CPU do Cloud Run; cerca de US$ 0,01 por scan |
| Aquecer o contêiner no início do scan | o cold start de cerca de 15 s corre junto com os downloads |
| Enviar os tiles originais, não o mosaico | 106 de 106 achados mantidos (um mosaico recomprimido perdia 6) |
| CPU como reserva | sem token, sem GPU livre em 60 s ou com qualquer erro, os mesmos modelos rodam na CPU |

Medições nossas, de 26 e 27 nov 2026; o método está em [docs/decisions.md](docs/decisions.md).

A página inicial é uma cena em three.js, sem etapa de build.

![Como a página inicial é feita](docs/diagrams/landing.svg)

O filme da inscrição foi renderizado por um path tracer em Metal escrito para ele, com som sintetizado.

![Como o filme é feito](docs/diagrams/film.svg)

## Rodar

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt -r scanner/detector/requirements.txt
bash scanner/detector/get_weights.sh   # pesos dos detectores, cerca de 255 MB; precisa de `gh auth login`
.venv/bin/python -I api/server.py      # http://localhost:8765/
```

Sem os pesos, o app roda com o pipeline de cores antigo. Os detalhes de cada parte estão em [AGENTS.md](AGENTS.md).

| Pasta | O quê |
|---|---|
| [`scanner/`](scanner/README.md) | O scan: detectores, mapas abertos, calor e terreno baixo |
| [`api/`](api/README.md) | O servidor: scan com progresso ao vivo, rota a pé, busca de endereço |
| `demo/` | O app |
| `landing/` | A página inicial |
| [`video/`](video/README.md) | O filme |
| [`research/`](research/README.md) | Os estudos por trás de cada afirmação |

## Fontes

Esri World Imagery (só no protótipo), ortofotos de São Paulo (GeoSampa 2020, CC BY-SA 4.0) e do Rio (IPP 2024,
CC BY 4.0), Sentinel-2, Landsat 8/9, Copernicus DEM e ESA WorldCover via Microsoft Planetary Computer,
OpenStreetMap (Overpass, Nominatim, Photon, OSRM), cadastro de empresas da Prefeitura de Belo Horizonte (CC-BY),
Overture Places, UFMG BH-Pools e BH-WaterTanks (imagens © Google Earth) para o treino dos detectores,
InfoDengue, Open-Meteo (ERA5), NOAA Oceanic Niño Index e Ministério da Saúde.

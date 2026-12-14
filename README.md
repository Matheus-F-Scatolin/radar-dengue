# Radar Dengue

![A tela de entrada do Radar Dengue, com o radar girando](docs/img/radar.gif)

**Compartilhe a sua localização e veja, de cima, os lugares a checar nos 500 m ao seu redor.**

Hack Brasil 2026 · trilha Saúde & bem-estar

[Abrir o Radar Dengue](https://radar-dengue.vercel.app/) ·
[Ver um exemplo](https://radar-dengue.vercel.app/demo/?start=example) ·
[Assistir ao vídeo](https://youtu.be/sy8A1FjOBZY)

## Por que agora

A NOAA (12 nov 2026) dá mais de 79% de chance de um El Niño forte a muito forte entre janeiro e março de 2027.
O último El Niño forte, em 2023-24, veio antes do pior ano de dengue no Brasil desde 2008: em 2024 foram 10,3
milhões de casos notificados, 167 mil internações no SUS e 6.322 mortes, recorde nas três medidas. Em 2010, depois
de outro El Niño forte, as três também bateram recorde (Ministério da Saúde/Sinan, DATASUS/SIH/SUS, NOAA ONI).

![Casos notificados, internações no SUS e mortes por dengue no Brasil por ano, 2008–2025, com os verões de El Niño em destaque](research/el-nino/national/three-measures-pt.png)

## O que faz

- **Para quem mora ali:** piscinas, caixas d'água e lagos vistos em imagens aéreas e de satélite, mais
  borracharias, ferros-velhos e obras de mapas abertos e cadastros de empresas. Cada um é um lugar para checar.
- **Para o agente de saúde:** os mesmos lugares viram uma rota a pé pelas ruas.
- **Sobre a área:** dois traços que andaram junto com mais dengue em cidades brasileiras: chão construído mais
  quente que o entorno e casas em terreno baixo perto de um córrego.

## Como funciona

### Arquitetura

![Como as partes se encaixam: navegador, Cloud Run, Modal e os dados abertos](docs/diagrams/system.svg)

### O scanner

Um scan lê várias fontes ao mesmo tempo, e os lugares chegam ao app conforme cada fonte termina.

![Um scan: as etapas rodam ao mesmo tempo](docs/diagrams/scan.svg)

### Os detectores na GPU

Os detectores de piscinas e caixas d'água são RF-DETR treinados por nós. Para que um scan não espere minutos,
eles rodam numa GPU da Modal, e o scan cai para a CPU do Cloud Run se algo falhar.

![Os detectores: treino e quanto tempo levam em cada máquina](docs/diagrams/detectors.svg)

| O que fizemos | Ganho |
|---|---|
| Inferência em float16 | 3,5x mais rápido na GPU da Apple (7,4 s para 2,1 s); piscinas idênticas, 247 de 248 caixas d'água mantidas |
| Pular as janelas fora do círculo do scan | cerca de 13% a 15% menos janelas, mesmos achados |
| Detectores numa GPU da Modal | 1,3 s de inferência numa A10G, contra 60 a 120 s na CPU do Cloud Run; cerca de US$ 0,01 por scan |
| Aquecer o contêiner no início do scan | o cold start de cerca de 15 s corre junto com os downloads |
| CPU como reserva | sem token, sem GPU livre em 60 s ou com qualquer erro, os mesmos modelos rodam na CPU |

Medições nossas, de 26 e 27 nov 2026; o método está em [docs/decisions.md](docs/decisions.md).

### A página inicial

A página inicial é uma cena em three.js, sem etapa de build.

![Como a página inicial é feita](docs/diagrams/landing.svg)

### O filme

O filme da inscrição foi renderizado por um path tracer em Metal escrito para ele, com som sintetizado.

![Como o filme é feito](docs/diagrams/film.svg)

## Rodar

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e Python 3.13 (o `uv venv` baixa o Python se ele faltar).

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt -r scanner/detector/requirements.txt
bash scanner/detector/get_weights.sh   # pesos dos detectores, cerca de 255 MB (com `gh` ou `curl`)
mkdir -p ~/.config/radar-dengue && cp .env.example ~/.config/radar-dengue/.env   # opcional: chave do Google Maps
.venv/bin/python -I api/server.py      # http://localhost:8765/
```

Para instalar exatamente as versões testadas, troque o `uv pip install` por um dos arquivos travados:

```bash
uv pip sync --python .venv/bin/python requirements.lock   # sem os detectores
uv pip sync --python .venv/bin/python --index-strategy unsafe-best-match scanner/detector/requirements.lock   # com eles; PyTorch só CPU no Linux
```

Opcional, os cadastros de empresas (Overture Places e Prefeitura de Belo Horizonte), que trazem borracharias,
ferros-velhos e oficinas:

```bash
uv pip install --python .venv/bin/python -r scanner/places/requirements-build.txt
.venv/bin/python -I scanner/places.py build   # cerca de 4 min
```

Sem os pesos, o app roda com o pipeline de cores antigo. Sem os cadastros, sem a chave do Google e sem a Modal,
ele também roda: com o OpenStreetMap, os detectores na CPU e sem os lugares dos cadastros.

Testes:

```bash
.venv/bin/python -m unittest discover -s tests -t .
```

Variáveis de ambiente, todas opcionais. O servidor lê a chave do Google também do arquivo `.env`; as outras, só do
ambiente (`set -a; . ~/.config/radar-dengue/.env; set +a` antes de subir o servidor).

| Variável | O que faz | Padrão |
|---|---|---|
| `GOOGLE_MAPS_API_KEY` | Mapa de ruas, nomes de lugares e busca de endereço pelo Google (Map Tiles, Geocoding e Places API (New)) | vazia: OpenStreetMap |
| `RADAR_ENV_FILE` | Arquivo de onde o servidor lê a chave do Google | `~/.config/radar-dengue/.env` |
| `PORT` | Porta do servidor | `8765` |
| `RADAR_CACHE` | Pasta dos scans prontos | `api/cache/` |
| `RADAR_IMAGERY` | `esri` usa sempre a Esri; `auto` lê as ortofotos de São Paulo e do Rio dentro dessas cidades | `auto` |
| `RADAR_MODAL_APP` | App da Modal que roda os detectores numa GPU | vazia: detectores nesta máquina |
| `RADAR_MODAL_TIMEOUT` | Segundos de espera pela GPU antes de cair para a CPU | `60` |
| `MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET` | Credenciais da Modal, lidas pela biblioteca `modal` | vazias |
| `RADAR_ORIGINS` | Outros sites que podem chamar a API, separados por vírgula | vazia |
| `RADAR_CLIENT_HOPS` | Qual entrada do `X-Forwarded-For` é o cliente, para os limites de uso | vazia: escolha automática |
| `RADAR_COMMIT` | Commit que o `deploy/deploy.sh` grava na imagem; o `/health` o devolve em `commit` | o commit local do git, ou `unknown` |
| `RADAR_CSP_REPORT_ONLY` | `1` envia a política de segurança (CSP) só como relatório, sem bloquear; serve para testar uma política mais estrita | vazia: CSP aplicada |

Desde 14 dez 2026 o site é uma cópia estática na Vercel, com o exemplo de Venda Nova (`deploy/vercel/build.sh`).
O deploy completo no Google Cloud (Cloud Run, Firebase Hosting e as cotas diárias da chave do Google) está em
[deploy/README.md](deploy/README.md).

Os detalhes de cada parte estão em [AGENTS.md](AGENTS.md).

| Pasta | O quê |
|---|---|
| [`scanner/`](scanner/README.md) | O scan: detectores, mapas abertos, calor e terreno baixo |
| [`api/`](api/README.md) | O servidor: scan com progresso ao vivo, rota a pé, busca de endereço |
| [`deploy/`](deploy/README.md) | O deploy no Google Cloud |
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

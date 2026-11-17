"""Download InfoDengue weekly dengue series (2010w01-2026w26) for Brazil's 27 state capitals.

One request per city to the public alertcity API, one second apart. Files go to raw/<geocode>.json (not in git).
Run: .venv/bin/python research/el-nino/capitals/fetch.py
"""
import json
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
RAW.mkdir(exist_ok=True)

# IBGE geocode, city, state, region
CAPITALS = [
    (1100205, "Porto Velho", "RO", "North"), (1200401, "Rio Branco", "AC", "North"), (1302603, "Manaus", "AM", "North"),
    (1400100, "Boa Vista", "RR", "North"), (1501402, "Belém", "PA", "North"), (1600303, "Macapá", "AP", "North"),
    (1721000, "Palmas", "TO", "North"),
    (2111300, "São Luís", "MA", "Northeast"), (2211001, "Teresina", "PI", "Northeast"), (2304400, "Fortaleza", "CE", "Northeast"),
    (2408102, "Natal", "RN", "Northeast"), (2507507, "João Pessoa", "PB", "Northeast"), (2611606, "Recife", "PE", "Northeast"),
    (2704302, "Maceió", "AL", "Northeast"), (2800308, "Aracaju", "SE", "Northeast"), (2927408, "Salvador", "BA", "Northeast"),
    (3106200, "Belo Horizonte", "MG", "Southeast"), (3205309, "Vitória", "ES", "Southeast"),
    (3304557, "Rio de Janeiro", "RJ", "Southeast"), (3550308, "São Paulo", "SP", "Southeast"),
    (4106902, "Curitiba", "PR", "South"), (4205407, "Florianópolis", "SC", "South"), (4314902, "Porto Alegre", "RS", "South"),
    (5002704, "Campo Grande", "MS", "Center-West"), (5103403, "Cuiabá", "MT", "Center-West"),
    (5208707, "Goiânia", "GO", "Center-West"), (5300108, "Brasília", "DF", "Center-West"),
]

URL = ("https://info.dengue.mat.br/api/alertcity?geocode={g}&disease=dengue&format=json"
       "&ew_start=1&ew_end=53&ey_start=2010&ey_end=2026")

if __name__ == "__main__":
    for g, name, uf, region in CAPITALS:
        path = RAW / f"{g}.json"
        if path.exists() and path.stat().st_size > 1000:
            continue
        req = urllib.request.Request(URL.format(g=g), headers={"User-Agent": "radar-dengue-research/0.1"})
        with urllib.request.urlopen(req, timeout=180) as r:
            data = r.read()
        path.write_bytes(data)
        print(f"{name}: {len(json.loads(data))} weeks")
        time.sleep(1)

"""Strategic points (pontos estratégicos): tyre shops, scrap yards, recycling, car repair, cemeteries.

OpenStreetMap barely maps these in Brazilian cities (0 within 500 m at two BH test points). Two sources here,
compared in scanner/places/README.md with their licences:

- pbh: Belo Horizonte's register of economic activities (alvarás), CC-BY, CNAE codes and a point per
  establishment. BH only.
- overture: Overture Maps Places (mostly Meta business pages), CDLA-Permissive-2.0. All of Brazil.

    .venv/bin/python scanner/places.py build             # Overture ~3.5 min (needs duckdb), PBH ~45 s
    .venv/bin/python scanner/places.py LAT LON [--radius 500]

`build` keeps only ids, codes or categories, coordinates and a few flags. Business names, CNPJ, phones,
emails and addresses are never requested, so no personal data lands in the cache (MEI names are often
the owner's name or CPF). Extracts go to scanner/cache/places/ (gitignored).

`strategic_points(lat, lon, r)` reads the local extracts (stdlib only, ~0.2 s first call, ms afterwards)
and returns dicts shaped like scan.osm_points() items. name is always None.

Neither source has building sites or landfills, and both have few cemeteries; keep OSM land use for those
and combine with `dedup(osm_pts, strategic_points(...))`.
"""

import argparse
import csv
import gzip
import json
import math
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / "cache" / "places"
BUCKET = "overturemaps-us-west-2"
BRAZIL = (-34.0, -74.0, 5.4, -34.0)  # south, west, north, east

# Overture taxonomy category -> scanner kind (scan.KINDS). Matched leaf-first along taxonomy.hierarchy,
# so children such as wheel_and_rim_repair inherit their parent's kind. car_wash, auto_glass_service and
# building_or_construction_service (contractors' offices, not sites) are left out on purpose.
CATS = {
    "tire_dealer_and_repair": "tyres",
    "tire_shop": "tyres",
    "junkyard": "scrap_yard",
    "scrap_metals": "scrap_yard",
    "recycling_center": "recycling",
    "landfill": "landfill",
    "cemetery": "cemetery",
    "automotive_repair": "car_repair",
    "auto_body_shop": "car_repair",
    "truck_repair": "car_repair",
    "motorcycle_repair": "car_repair",
}


# Belo Horizonte's register of economic activities (alvarás), CNAE 2.3 subclass -> kind. Codes checked against
# IBGE's CNAE API on 17 Nov 2026. A place with several matching codes takes the first kind in KIND_ORDER.
# Left out: 4520005 (car wash), 4520007 (accessories), 3811400 (waste collection firms), 9603302-04 (cremation,
# burial services, funeral homes).
PBH = "https://dados.pbh.gov.br/api/3/action"
PBH_DATASET = "atividade-economica"
PBH_CNAE = {
    "4520006": "tyres",       # serviços de borracharia
    "2212900": "tyres",       # reforma de pneumáticos usados
    "4530705": "tyres",       # comércio a varejo de pneumáticos e câmaras de ar
    "4687703": "scrap_yard",  # comércio atacadista de resíduos e sucatas metálicos
    "4687702": "scrap_yard",  # resíduos e sucatas não metálicos, exceto papel
    "3831901": "scrap_yard",  # recuperação de sucatas de alumínio
    "3831999": "scrap_yard",  # recuperação de materiais metálicos, exceto alumínio
    "4687701": "recycling",   # resíduos de papel e papelão
    "3832700": "recycling",   # recuperação de materiais plásticos
    "3839499": "recycling",   # recuperação de materiais não especificados
    "3839401": "recycling",   # usinas de compostagem
    "9603301": "cemetery",    # gestão e manutenção de cemitérios
    "4520001": "car_repair",  # mecânica
    "4520002": "car_repair",  # lanternagem, funilaria e pintura
    "4520003": "car_repair",  # elétrica
    "4520004": "car_repair",  # alinhamento e balanceamento
    "4543900": "car_repair",  # motocicletas
}
KIND_ORDER = ["tyres", "scrap_yard", "recycling", "cemetery", "car_repair"]
# Count only as the main activity: as a secondary code, tyre retail is mostly parts shops, and cemetery
# management shows up on funeral offices (checked at Venda Nova, 17 Nov 2026).
MAIN_ONLY = {"4530705", "9603301"}
UA = {"User-Agent": "radar-dengue-prototype/0.1"}
# Kinds the registers list but strategic_points() leaves out. Cemetery: a register row is where a funeral or
# cemetery company is registered, not where it buries; in BH 1 of 7 register points sat on a cemetery, while
# OSM found 64 of 66 official cemeteries in BH, SP and Rio (land-use test, 17 Nov 2026; git history, ab09525).
SKIP_KINDS = {"cemetery"}


def _get_json(url, tries=3):
    for i in range(tries):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read())
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(5 * (i + 1))


def build_pbh():
    """Pull BH's licensed establishments with the CNAE codes above (codes, form and point only; never names,
    CNPJ or address) into scanner/cache/places/pbh-<resource date>.csv.gz. About 20 requests, 1 s apart."""
    from pyproj import Transformer

    pkg = _get_json(f"{PBH}/package_show?id={PBH_DATASET}")["result"]
    res = sorted((r for r in pkg["resources"] if r.get("datastore_active")), key=lambda r: r["name"])[-1]
    fields = "ID_ATIV_ECON_ESTABELECIMENTO,CNAE_PRINCIPAL,CNAE,FORMA_ATUACAO,IND_POSSUI_ALVARA,GEOMETRIA"
    to_wgs = Transformer.from_crs("EPSG:31983", "EPSG:4326", always_xy=True)
    t = time.time()
    seen = {}
    for code in PBH_CNAE:
        offset = 0
        while True:
            q = urllib.parse.urlencode({"resource_id": res["id"], "q": json.dumps({"CNAE": code}), "fields": fields,
                                        "limit": 5000, "offset": offset})
            recs = _get_json(f"{PBH}/datastore_search?{q}")["result"]["records"]
            time.sleep(1)
            for rec in recs:
                codes = [c.strip() for c in (rec.get("CNAE") or "").split(",")]
                if code not in codes and rec.get("CNAE_PRINCIPAL") != code:
                    continue  # full-text hit on another field
                seen[rec["ID_ATIV_ECON_ESTABELECIMENTO"]] = rec
            if len(recs) < 5000:
                break
            offset += 5000
    CACHE.mkdir(parents=True, exist_ok=True)
    out = CACHE / f"pbh-{res['name'].split('_')[0]}.csv.gz"
    kept = 0
    with gzip.open(out, "wt", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["id", "kind", "cnae", "main", "lat", "lon", "fixed", "alvara"])
        for id_, rec in seen.items():
            g = rec.get("GEOMETRIA") or ""
            if not g.startswith("POINT"):
                continue
            x, y = map(float, g[g.index("(") + 1:g.index(")")].split())
            lon, lat = to_wgs.transform(x, y)
            main = rec.get("CNAE_PRINCIPAL")
            codes = [c.strip() for c in (rec.get("CNAE") or "").split(",")] + [main]
            hits = {PBH_CNAE[c]: c for c in reversed(codes) if c in PBH_CNAE and (c == main or c not in MAIN_ONLY)}
            kind = next((k for k in KIND_ORDER if k in hits), None)
            if kind is None:
                continue
            wr.writerow([id_, kind, hits[kind], int(rec.get("CNAE_PRINCIPAL") == hits[kind]), f"{lat:.6f}",
                         f"{lon:.6f}", int("ESTABELECIMENTO FIXO" in (rec.get("FORMA_ATUACAO") or "")),
                         rec.get("IND_POSSUI_ALVARA") or ""])
            kept += 1
    print(f"pbh {res['name']}: {kept} establishments in {time.time() - t:.0f} s -> {out}")
    return out


def latest_release():
    url = f"https://{BUCKET}.s3.us-west-2.amazonaws.com/?list-type=2&prefix=release/&delimiter=/"
    xml = urllib.request.urlopen(url, timeout=30).read().decode()
    rels = [p.split("/")[1] for p in xml.split("<Prefix>")[1:] if p.startswith("release/2")]
    return sorted(r.split("<")[0] for r in rels)[-1]


def extract_path(release):
    return CACHE / f"overture-{release}-br.csv.gz"


def build(release=None, bounds=BRAZIL):
    """Download the strategic-place categories for Brazil from Overture into a small local CSV."""
    import duckdb  # only the build step needs it

    release = release or latest_release()
    s, w, n, e = bounds
    cats = ", ".join(f"'{c}'" for c in CATS)
    con = duckdb.connect()
    con.sql(f"INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    t = time.time()
    rows = con.sql(f"""
        SELECT id, taxonomy.primary AS cat, taxonomy.hierarchy AS hier,
               bbox.ymin AS lat, bbox.xmin AS lon, confidence, operating_status,
               [x.dataset for x in sources] AS datasets, [x.license for x in sources] AS licences
        FROM read_parquet('s3://{BUCKET}/release/{release}/theme=places/type=place/*', hive_partitioning=1)
        WHERE bbox.xmin BETWEEN {w} AND {e} AND bbox.ymin BETWEEN {s} AND {n}
          AND list_has_any(taxonomy.hierarchy, [{cats}])
    """).fetchall()
    CACHE.mkdir(parents=True, exist_ok=True)
    out = extract_path(release)
    kept = 0
    with gzip.open(out, "wt", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["id", "kind", "category", "lat", "lon", "confidence", "operating_status", "datasets", "licences"])
        for id_, cat, hier, lat, lon, conf, status, ds, lic in rows:
            kind = next((CATS[h] for h in reversed(hier or []) if h in CATS), None)
            if kind is None or status in ("permanently_closed", "temporarily_closed"):
                continue
            wr.writerow([id_, kind, cat, f"{lat:.6f}", f"{lon:.6f}", f"{conf:.3f}" if conf is not None else "",
                         status or "", "|".join(sorted(set(d for d in ds if d != "Overture"))),
                         "|".join(sorted(set(l for l in lic if l)))])
            kept += 1
    print(f"overture {release}: {kept} places in {time.time() - t:.0f} s -> {out}")
    return out


_ROWS = {}


def _latest(prefix):
    found = sorted(CACHE.glob(f"{prefix}-*.csv.gz"))
    return found[-1] if found else None


def _load(source):
    """Rows (id, kind, detail, lat, lon, confidence, extra) of the newest local extract of a source."""
    path = _latest(source)
    if path is None:
        return []
    if path not in _ROWS:
        with gzip.open(path, "rt") as f:
            rd = csv.DictReader(f)
            if source == "overture":
                rows = [(r["id"], r["kind"], r["category"], float(r["lat"]), float(r["lon"]),
                         float(r["confidence"]) if r["confidence"] else None, dict(datasets=r["datasets"]))
                        for r in rd]
            else:
                rows = [(r["id"], r["kind"], r["cnae"], float(r["lat"]), float(r["lon"]), None,
                         dict(main_cnae=r["main"] == "1", fixed=r["fixed"] == "1", alvara=r["alvara"]))
                        for r in rd]
        _ROWS[path] = rows
    return _ROWS[path]


def dist_m(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(a))


def _near(source, lat, lon, r):
    dlat = r / 111320
    dlon = r / (111320 * math.cos(math.radians(lat)))
    for row in _load(source):
        if abs(row[3] - lat) <= dlat and abs(row[4] - lon) <= dlon and dist_m(lat, lon, row[3], row[4]) <= r:
            yield row


def dedup(first, second, same_m=40):
    """Keep all of `first`; add a point of `second` unless `first` has one of the same kind within same_m."""
    out = list(first)
    for p in second:
        if not any(o["kind"] == p["kind"] and dist_m(o["lat"], o["lon"], p["lat"], p["lon"]) <= same_m for o in first):
            out.append(p)
    return out


def strategic_points(lat, lon, r, sources=("pbh", "overture"), min_confidence=0.0, fixed_only=True, same_m=40,
                     skip_kinds=SKIP_KINDS):
    """Strategic places within r metres, shaped like scan.osm_points() items (kind, lat, lon, area_m2, name)
    plus source, ref and detail. `pbh` covers Belo Horizonte only; `overture` covers Brazil. An Overture
    point is dropped when a PBH point of the same kind lies within same_m metres. Kinds in skip_kinds are left
    out (SKIP_KINDS: cemeteries come from OSM only). name is always None."""
    out = []
    if "pbh" in sources:
        pts = []
        for id_, kind, cnae, la, lo, _, x in _near("pbh", lat, lon, r):
            if (fixed_only and not x["fixed"]) or kind in skip_kinds:
                continue
            pts.append(dict(kind=kind, lat=round(la, 6), lon=round(lo, 6), area_m2=None, name=None,
                            source="pbh-atividade-economica", ref=f"pbh:{id_}", detail=f"CNAE {cnae}",
                            main_cnae=x["main_cnae"], confidence=None))
        out = pts
    if "overture" in sources:
        pts = []
        for id_, kind, cat, la, lo, conf, x in _near("overture", lat, lon, r):
            if (conf is not None and conf < min_confidence) or kind in skip_kinds:
                continue
            pts.append(dict(kind=kind, lat=round(la, 6), lon=round(lo, 6), area_m2=None, name=None,
                            source="overture", ref=f"overture:{id_}", detail=cat,
                            confidence=round(conf, 2) if conf is not None else None))
        out = dedup(out, pts, same_m)
    return out


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        ap = argparse.ArgumentParser()
        ap.add_argument("cmd")
        ap.add_argument("--release", help="Overture release, default the latest")
        ap.add_argument("--only", choices=["overture", "pbh"])
        a = ap.parse_args()
        if a.only != "pbh":
            build(a.release)
        if a.only != "overture":
            build_pbh()
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("lat", type=float)
    ap.add_argument("lon", type=float)
    ap.add_argument("--radius", type=float, default=500)
    ap.add_argument("--sources", default="pbh,overture")
    ap.add_argument("--min-confidence", type=float, default=0.0, help="Overture confidence floor")
    ap.add_argument("--all-forms", action="store_true", help="PBH: keep non-fixed (home, street, online) businesses")
    a = ap.parse_args()
    t = time.time()
    pts = strategic_points(a.lat, a.lon, a.radius, tuple(a.sources.split(",")), a.min_confidence, not a.all_forms)
    counts = {}
    for p in pts:
        key = f"{p['source']}:{p['kind']}"
        counts[key] = counts.get(key, 0) + 1
    print(json.dumps(dict(count=len(pts), counts=counts, seconds=round(time.time() - t, 2), points=pts), indent=1))


if __name__ == "__main__":
    main()

"""Local backend for the Radar Dengue demo: scan any point, walking route by street, place names.

Run:  .venv/bin/python -I api/server.py [--port 8765]
Then open http://localhost:8765/: it serves the landing page, landing/ (also at /landing/), whose buttons open
the demo at /demo/ on this same server. /robots.txt, /sitemap.xml and /llms.txt come from site/.

Endpoints
  GET  /scan?lat=&lon=&radius=500   202 + progress while the scan runs, 200 + the demo JSON when done
  POST /route  {"start": [lat, lon], "stops": [[lat, lon], ...]}   stop order and leg paths along streets
  GET  /suggest?q=[&lat=&lon=&s=]    search as you type: addresses and places by name (Google Places Autocomplete
                                    with a key, else Photon; Brazil only)
  GET  /pick?id=[&s=]               the point of one Google search result (Place Details, location only)
  GET  /geocode?q=                  address search (Nominatim, Brazil only), the fallback when Photon fails
  GET  /place?lat=&lon=             neighbourhood and city for a point (Nominatim reverse)
  GET  /scans/<key>/<file>          aerial.jpg, heat.png, low.png, crops/<id>.jpg of a finished scan
  GET  /health

Privacy: points are rounded to 3 decimals (~110 m) before anything else happens; that rounded point is
what gets scanned, cached on disk and sent to other services. Request logs never include the query string.

Limits (see "abuse limits" below): radius 500 or 580 only; new scans per client, in all and at once; search, place
and map-tile requests per client and in all; new health-unit lookups per client, in all and at once; routes not
cached yet per client and in all; cross-site browser requests to the costly endpoints get 403.

Errors: a bad parameter is 400, another service that fails (Google, Overpass, OSRM, Nominatim, Photon, Esri) is 502,
anything else is a bug here and 500. Every response carries the security headers (security_headers below); static
files are served only for the extensions in STATIC_EXT.
"""
import argparse
import base64
import concurrent.futures as cf
import hashlib
import html
import http.client
import ipaddress
import json
import math
import os
import queue
import re
import ssl
import subprocess
import sys
import datetime as dt
import gzip
import threading
import time
import unicodedata
import traceback
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scanner"))
import scan as scanner  # noqa: E402  (scanner/scan.py; its on_mosaic and on_sites callbacks feed live progress)
from context import RES, _grid  # noqa: E402

DEMO = ROOT / "demo"
# RADAR_CACHE moves the scan cache, e.g. to a Cloud Storage mount on Cloud Run (deploy/README.md).
CACHE = Path(os.environ.get("RADAR_CACHE") or Path(__file__).resolve().parent / "cache")
UA = {"User-Agent": "radar-dengue-prototype/0.1 (hackathon demo)"}
ROUND = 3            # decimals kept from a shared point (~110 m)
AERIAL_PX = 4096     # the scan square at about the zoom-19 pixel size (0.3 m): nothing the mosaic has is thrown away
AERIAL_SMALL_PX = 2048   # aerial-2k.jpg, the same square for phones: 4096 px is 64 MB decoded, enough for iOS Safari
                         # to kill the tab (docs/decisions.md, 30 Nov 2026)
CROP_PX = 720        # close-ups; from a municipal orthophoto they are cut at its own resolution (10-15 cm)
TILE_Z = (20, 20)    # detail tiles the page may ask for where an orthophoto covers the scan (/tiles/...)
CROP_M = 20          # half side of a site close-up, metres
CROP_M_SMALL = 12    # water tanks are 1-2 m across: a tighter close-up (the scanner's gallery uses 25 m)
OSRM = "https://routing.openstreetmap.de/routed-foot"   # FOSSGIS public OSRM, foot profile
OSRM_TRIP_MAX = 100  # OSRM's default trip limit; above it the order stays straight-line
NOMINATIM = "https://nominatim.openstreetmap.org"
PHOTON = "https://photon.komoot.io/api/"   # komoot's public Photon (OSM data); fair use, built for typing
BRAZIL_BBOX = "-74.1,-33.8,-34.7,5.3"
UF = {"Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM", "Bahia": "BA", "Ceará": "CE",
      "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO", "Maranhão": "MA", "Mato Grosso": "MT",
      "Mato Grosso do Sul": "MS", "Minas Gerais": "MG", "Pará": "PA", "Paraíba": "PB", "Paraná": "PR",
      "Pernambuco": "PE", "Piauí": "PI", "Rio de Janeiro": "RJ", "Rio Grande do Norte": "RN",
      "Rio Grande do Sul": "RS", "Rondônia": "RO", "Roraima": "RR", "Santa Catarina": "SC", "São Paulo": "SP",
      "Sergipe": "SE", "Tocantins": "TO"}

# Portuguese copy per kind: label, what to check (question first), what to do. Every question is put so that
# "yes" means there is something to act on. UI copy is in Brazilian Portuguese (owner, 19 Nov 2026).
KINDS = {
    "pool": ("Piscina", "A água está verde, ou ela está vazia com água de chuva? Uma piscina sem tratamento pode criar mosquitos.",
             "Mantenha com cloro, ou cubra se não estiver em uso."),
    "tank": ("Caixa-d'água ou piscina pequena", "Está aberta, ou a tampa está solta? Água parada em caixa pode criar mosquitos.",
             "Feche com tampa bem ajustada ou tela fina."),
    "water_tank": ("Caixa-d'água", "Está aberta, ou a tampa está solta? Água parada em caixa pode criar mosquitos.",
                   "Feche com tampa bem ajustada ou tela fina."),
    "tarp": ("Lona ou cobertura plástica", "Tem água de chuva parada nas dobras? Dobras de lona seguram água por dias.",
             "Estique bem ou incline para a água escorrer."),
    "pond": ("Lagoa", "Tem lixo ou recipientes na beira? Água aberta raramente cria Aedes; beiras paradas e lixo podem criar.",
             "Tire lixo e recipientes da beira."),
    "tyres": ("Borracharia", "Os pneus ficam ao ar livre? Pneus do lado de fora juntam água de chuva.",
              "Guarde os pneus cobertos, furados ou secos."),
    "scrap_yard": ("Ferro-velho", "Tem sucata ao ar livre? Sucata junta água em muitos recipientes pequenos.",
                   "Cubra ou escoe a sucata."),
    "recycling": ("Depósito de reciclagem ou resíduos", "Há recipientes ou resíduos guardados ao ar livre? Recipientes e resíduos juntam água de chuva.",
                  "Guarde os recipientes cobertos ou de boca para baixo."),
    "cemetery": ("Cemitério", "Os vasos de flores acumulam água? Vasos nos túmulos juntam água de chuva.",
                 "Encha os vasos com areia."),
    "landfill": ("Área de resíduos mapeada", "Tem lixo a céu aberto? Lixo junta água de chuva.", "Avise a prefeitura."),
    "construction": ("Possível obra", "Tem água parada em lajes ou tambores? Obras costumam deixar os dois ao ar livre.",
                     "Escoe as lajes e cubra os tambores."),
    "brownfield": ("Terreno baldio", "Tem entulho ou lixo jogado aqui? Entulho e lixo juntam água de chuva.", "Avise a prefeitura."),
    "car_repair": ("Oficina mecânica", "Pneus ou peças ficam ao ar livre? Pneus e peças juntam água de chuva.",
                   "Guarde pneus e peças cobertos."),
}
IMAGE_KINDS = ("pool", "water_tank", "tank", "tarp")
# Where a strategic point comes from, as said on its card: a listing, never a sighting.
STRATEGIC_SRC = {
    "osm": ("© colaboradores do OpenStreetMap (ODbL)", "Mapeado no OpenStreetMap"),
    "pbh-atividade-economica": ("Prefeitura de Belo Horizonte", "Consta no cadastro de atividades econômicas da prefeitura"),
    "overture": ("Overture Maps", "Consta no Overture Maps Places"),
}
DATA_V = 10          # demo JSON version: scans cached by an older server are scanned again (3: Sentinel-2 ponds on
                     # reflectance; 4: no colour tarps without the detector, sentinel2_note, detector reason;
                     # 5: copy in Portuguese; 6: fp16 detector, which moves a few water-tank hits;
                     # 7: municipal orthophotos, 4096 px aerial, 720 px close-ups, image.tiles;
                     # 8: zoom from Esri's tilemap, blank "Map data not yet available" tiles filled from above;
                     # 9: the mosaic covers the whole aerial square, so aerial.jpg is no longer stretched;
                     # 10: the scanner's context block in English: meta["context"], English level words)
STAGES = ["image", "pool", "tarp", "pond", "osm", "heat", "low", "build"]


MONTHS_PT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']


def fmt_date(iso):
    try:
        y, m, d = (int(x) for x in str(iso)[:10].split("-"))
        return f"{d} {MONTHS_PT[m - 1]} {y}"
    except Exception:
        return None


def log(msg):
    """Server log: never coordinates, keys or queries."""
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def round_point(lat, lon):
    return round(float(lat), ROUND), round(float(lon), ROUND)


def scan_key(lat, lon, r):
    return f"{lat:.{ROUND}f}_{lon:.{ROUND}f}_{r}m"


KEY_RE = re.compile(r"^-?\d{1,2}\.\d{%d}_-?\d{1,3}\.\d{%d}_\d{3,4}m$" % (ROUND, ROUND))
GMAP_RE = re.compile(r"^(roadmap|labels)/(\d{1,2})/(\d{1,8})/(\d{1,8})$")
TILE_RE = re.compile(r"^([a-z-]{1,16})/(20)/(\d{1,8})/(\d{1,8})\.jpg$")
FILE_RE = re.compile(r"^(aerial\.jpg|aerial-2k\.jpg|heat\.png|low\.png|crops/[0-9A-Za-z_-]{1,12}\.jpg)$")


# ---------- outbound requests: polite, throttled ----------

class Throttle:
    def __init__(self, gap_s):
        self.gap, self.lock, self.last = gap_s, threading.Lock(), 0.0

    def wait(self):
        with self.lock:
            dt = self.last + self.gap - time.monotonic()
            if dt > 0:
                time.sleep(dt)
            self.last = time.monotonic()


NOMI_T, OSRM_T = Throttle(1.1), Throttle(1.0)   # Nominatim policy: max 1 request per second
PHOTON_T = Throttle(0.25)                       # the page already waits for a pause in typing


class UpstreamError(RuntimeError):
    """Another service (Google, Overpass, OSRM, Nominatim, Photon, Esri, ...) failed or gave an answer that cannot be
    used. The HTTP handler answers 502 for it. Its message names the service and the kind of failure, never a key, a
    query or a point."""


# What counts as another service failing, raised as it is by urllib and http.client. Anything else from a request
# handler is a bug here (500).
UPSTREAM = (UpstreamError, urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError, ssl.SSLError)


def http_json(url, throttle, timeout=30):
    throttle.wait()
    # Place names as people there say them ("Centro", not "Centre"); the UI copy around them is English.
    req = urllib.request.Request(url, headers=dict(UA, **{"Accept-Language": "pt-BR,pt"}))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
        return json.loads(raw)
    except (*UPSTREAM, json.JSONDecodeError, UnicodeDecodeError) as ex:   # a busy server can answer with an HTML page
        raise UpstreamError(f"{urllib.parse.urlsplit(url).netloc}: {type(ex).__name__}") from None


# ---------- in-memory caches: bounded ----------

_MISS = object()


class LRU:
    """A small thread-safe cache: at most `size` entries, the least recently used dropped first. Reads go through
    get() (one lock), not `k in c` then c[k], since another thread may drop the entry in between. Item assignment
    works as on a dict (api/build_example.py sets _place_cache[(lat, lon)])."""

    def __init__(self, size):
        self.size, self._d, self._lock = size, OrderedDict(), threading.Lock()

    def get(self, k, default=None):
        with self._lock:
            v = self._d.get(k, _MISS)
            if v is _MISS:
                return default
            self._d.move_to_end(k)
            return v

    def __getitem__(self, k):
        v = self.get(k, _MISS)
        if v is _MISS:
            raise KeyError(k)
        return v

    def __setitem__(self, k, v):
        with self._lock:
            self._d[k] = v
            self._d.move_to_end(k)
            while len(self._d) > self.size:
                self._d.popitem(last=False)

    def __contains__(self, k):
        with self._lock:
            return k in self._d

    def __len__(self):
        with self._lock:
            return len(self._d)

    def pop(self, k, default=None):
        with self._lock:
            return self._d.pop(k, default)

    def clear(self):
        with self._lock:
            self._d.clear()


# ---------- health units nearby (OpenStreetMap) ----------
# Where to seek care: hospitals, UPAs, emergency rooms and basic health units mapped in OpenStreetMap within
# CARE_R of the rounded point. Other clinics (dentists, private practices) are left out: only a place whose tags
# or name say what it is gets listed. OSM does not say reliably whether a unit takes SUS patients or is open
# now, so the app says so next to the list.

CARE_R = 3000
CARE_T = Throttle(2.0)
# Mirrors tried in order when overpass-api.de (the scanner's instance) fails or times out. On 29 Nov 2026 a small
# query timed out at 30 s on overpass-api.de, overpass.kumi.systems and overpass.private.coffee, while
# maps.mail.ru answered in 7 s; GET /care had answered 502 twice before working. The scanner's own OSM lookup keeps
# one instance (docs/decisions.md): a scan records the failure and goes on, the health-unit list has nothing else.
CARE_MIRRORS = ["https://maps.mail.ru/osm/tools/overpass/api/interpreter",
                "https://overpass.kumi.systems/api/interpreter"]
CARE_TIMEOUT_S = 50    # per server; the first answer for a point took 47 s on 23 Nov 2026
CARE_BUDGET_S = 120    # no further mirror once this much time has gone
try:   # maps.mail.ru's root (HARICA 2021) is in certifi's bundle, not in macOS's /etc/ssl/cert.pem
    import certifi
    _CARE_SSL = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _CARE_SSL = None
_care_cache = LRU(512)   # rounded point -> up to 20 units (a few KB); also on disk
_care_jobs, _care_jobs_lock = {}, threading.Lock()   # key -> "running" | "error"
_CARE_KINDS = [   # first match wins
    ("upa", re.compile(r"\bUPA\b|pronto[ -]atendimento", re.I)),
    ("ps", re.compile(r"pronto[ -]socorro|\bPS\b|emerg[êe]ncia", re.I)),
    ("ubs", re.compile(r"\bUBS\b|\bUSF\b|\bESF\b|\bUAPS\b|unidade b[áa]sica|centro de sa[úu]de|posto de sa[úu]de|sa[úu]de da fam[íi]lia", re.I)),
]


def _care_kind(tags):
    name = " ".join(tags.get(k, "") for k in ("name", "short_name", "official_name", "alt_name"))
    for kind, rx in _CARE_KINDS:
        if rx.search(name):
            return kind
    if tags.get("amenity") == "hospital" or tags.get("healthcare") == "hospital":
        return "hospital"
    return None


def _care_overpass(q):
    """Ask overpass-api.de as the scanner does (a fast 502/504 is tried once more), then each mirror once, until one
    answers with JSON or CARE_BUDGET_S has gone. Every request waits for CARE_T."""
    body = urllib.parse.urlencode(dict(data=q)).encode()
    t0, err = time.monotonic(), None
    for url in [None] + CARE_MIRRORS:
        if err is not None and time.monotonic() - t0 > CARE_BUDGET_S:
            break
        CARE_T.wait()
        try:
            if url is None:
                raw = scanner.overpass(body, timeout=CARE_TIMEOUT_S)
            else:
                with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=UA),
                                            timeout=CARE_TIMEOUT_S, context=_CARE_SSL) as r:
                    raw = r.read()
            data = json.loads(raw)   # a busy server can answer 200 with an HTML or XML error page
            if "elements" in data:
                return data
            err = "no elements"
        except Exception as e:
            err = type(e).__name__
        log(f"health units: {'overpass-api.de' if url is None else urllib.parse.urlsplit(url).netloc} failed ({err})")
    raise UpstreamError(f"overpass: {err}")


def care_status(lat, lon, admit=None):
    """(HTTP code, body) for the health units near a rounded point. 200 with the list when it is known; otherwise
    202 while a background thread asks Overpass, which can take close to a minute. The page polls, so no request
    waits on Overpass: Firebase Hosting, in front of the service, cuts any request at 60 s. A failed lookup is
    reported once with 502; the next request starts a fresh one. Cached in memory and in api/cache/care/.
    Only a new lookup is limited: above CARE_RUNNING_MAX running lookups it is a 429, and admit() (None to go
    ahead, else a (code, body) refusal) is asked last. Cached answers and polls of a running lookup never are."""
    key = f"{lat:.{ROUND}f}_{lon:.{ROUND}f}"
    known = _care_cache.get(key)
    if known is not None:
        return 200, known
    f = CACHE / "care" / f"{key}.json"
    if f.exists():
        known = _care_cache[key] = json.loads(f.read_text())
        return 200, known
    with _care_jobs_lock:
        state = _care_jobs.get(key)
        if state == "error":
            del _care_jobs[key]
            return 502, dict(status="error", message="Um serviço externo não respondeu.")
        if state is None:
            if sum(v == "running" for v in _care_jobs.values()) >= CARE_RUNNING_MAX:
                log("limit: care refused (running)")
                return busy(BUSY_MSG, 30)
            no = admit() if admit else None
            if no:
                return no
            _care_jobs[key] = "running"
            threading.Thread(target=_care_job, args=(lat, lon, key), daemon=True).start()
    return 202, dict(status="pending")


def _care_job(lat, lon, key):
    try:
        _care_units(lat, lon, key)
        with _care_jobs_lock:
            _care_jobs.pop(key, None)
    except Exception as e:
        log(f"health units failed: {type(e).__name__}")
        with _care_jobs_lock:
            _care_jobs[key] = "error"


def _care_units(lat, lon, key):
    f = CACHE / "care" / f"{key}.json"
    a = f"(around:{CARE_R},{lat},{lon})"
    # exact tags, not a regex: the public Overpass servers answer this in under a minute, a regex often times out
    tags = ("amenity=hospital", "amenity=clinic", "amenity=doctors", "healthcare=hospital", "healthcare=clinic", "healthcare=centre")
    q = "[out:json][timeout:60];(" + "".join(f"nwr{a}[{t}];" for t in tags) + ");out center tags 400;"
    data = _care_overpass(q)
    units, seen = [], set()
    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        kind, name = _care_kind(tags), (tags.get("name") or "").strip()
        c = el.get("center") or el
        if not kind or not name or "lat" not in c or name.lower() in seen:
            continue
        seen.add(name.lower())
        dx = (c["lon"] - lon) * 111320 * math.cos(math.radians(lat))
        dy = (c["lat"] - lat) * 110574
        units.append(dict(name=name, kind=kind, lat=round(c["lat"], 6), lon=round(c["lon"], 6), _d=math.hypot(dx, dy),
                          public=tags.get("operator:type") in ("public", "government"),
                          emergency=tags.get("emergency") == "yes"))
    units.sort(key=lambda u: u.pop("_d"))
    out = dict(units=units[:20], radius_m=CARE_R, source="OpenStreetMap")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, ensure_ascii=False))
    _care_cache[key] = out
    return out


# ---------- place names ----------

_place_cache = LRU(2048)   # rounded point -> {name, city, state, where}


def place_name(lat, lon):
    k = (lat, lon)
    known = _place_cache.get(k)
    if known is not None:
        return known
    if google_key():
        try:
            p = _place_cache[k] = google_place_name(lat, lon)
            return p
        except Exception as ex:
            log("place name: Google failed, Nominatim instead: " + str(ex)[:60])
    q = urllib.parse.urlencode(dict(lat=lat, lon=lon, format="jsonv2", zoom=16, addressdetails=1))
    a = http_json(f"{NOMINATIM}/reverse?{q}", NOMI_T).get("address", {})
    p = dict(name=a.get("suburb") or a.get("neighbourhood") or a.get("quarter") or a.get("city_district")
             or a.get("village") or a.get("town") or a.get("city") or "Esta área",
             city=a.get("city") or a.get("town") or a.get("municipality") or a.get("village") or "",
             state=(a.get("ISO3166-2-lvl4") or "").replace("BR-", "") or a.get("state", ""))
    # Out at sea Nominatim gives only the state (Copacabana beach, 1 km out: "Rio de Janeiro", no city).
    on_land = any(a.get(f) for f in ("city", "town", "village", "municipality", "suburb", "hamlet", "city_district"))
    p["where"] = ("abroad" if a.get("country_code") not in (None, "br")
                  else "br" if on_land else "sea")
    _place_cache[k] = p
    return p


_geo_cache = LRU(1024)   # typed address -> up to 5 results


def geocode(q):
    q = " ".join(q.split())[:120]
    known = _geo_cache.get(q.lower())
    if known is not None:
        return known
    if google_key():
        try:
            out = _geo_cache[q.lower()] = google_search(q)
            return out
        except Exception as ex:
            log("address search: Google failed, Nominatim instead: " + str(ex)[:60])
    p = urllib.parse.urlencode(dict(q=q, format="jsonv2", addressdetails=1, limit=5, countrycodes="br"))
    out = []
    for r in http_json(f"{NOMINATIM}/search?{p}", NOMI_T):
        a = r.get("address", {})
        main = r.get("name") or r.get("display_name", "").split(",")[0]
        if a.get("road") and a.get("house_number"):
            main = f"{a['road']}, {a['house_number']}"
        area = a.get("suburb") or a.get("neighbourhood") or a.get("city_district") or ""
        city = a.get("city") or a.get("town") or a.get("municipality") or ""
        st = (a.get("ISO3166-2-lvl4") or "").replace("BR-", "")
        sub = " · ".join(x for x in [area if area != main else "", ", ".join(x for x in [city, st] if x)] if x)
        out.append(dict(lat=float(r["lat"]), lon=float(r["lon"]), main=main, sub=sub))
    _geo_cache[q.lower()] = out
    return out


_sug_cache = LRU(2048)   # (typed text, bias) -> up to 6 suggestions
SKIP_PLACES = {("highway", "bus_stop"), ("highway", "platform"), ("public_transport", "platform"),
               ("public_transport", "stop_position"), ("amenity", "bicycle_parking"), ("amenity", "parking_entrance")}


def suggest(q, bias=None, session=None):
    """Search as you type: Google Places Autocomplete with a key, Photon without one or when Google fails.
    Streets, neighbourhoods, cities and named places, Brazil only. bias is a point rounded to 1 decimal
    (~11 km), only to rank nearby results first. Google's results carry an id and no point: the page asks
    /pick for the point of the one chosen, in the same session, so Google bills the session once."""
    q = " ".join(q.split())[:120]
    k = (q.lower(), bias)
    known = _sug_cache.get(k)
    if known is not None:
        return known
    out = None
    if google_key() and time.time() >= _places_off[0]:
        try:
            out = google_suggest(q, bias, session)
        except Exception as ex:
            if "HTTP 403" in str(ex):   # Places API (New) not on for this key: stop asking for a while
                _places_off[0] = time.time() + 600
            log("search as you type: Google failed, Photon instead: " + str(ex)[:60])
    if out is None:
        out = photon_suggest(q, bias)
    _sug_cache[k] = out
    return out


def photon_suggest(q, bias=None):
    params = dict(q=q, limit=12, bbox=BRAZIL_BBOX, lang="default")   # local names, not English ones
    if bias:
        params.update(lat=bias[0], lon=bias[1])
    out, seen = [], set()
    for f in http_json(f"{PHOTON}?{urllib.parse.urlencode(params)}", PHOTON_T, timeout=10).get("features", []):
        p = f.get("properties", {})
        if p.get("countrycode") != "BR" or (p.get("osm_key"), p.get("osm_value")) in SKIP_PLACES:
            continue
        lon, lat = f["geometry"]["coordinates"][:2]
        name, street, num = p.get("name"), p.get("street"), p.get("housenumber")
        main = name or (f"{street}, {num}" if street and num else street) or p.get("city")
        if not main:
            continue
        addr = f"{street}, {num}" if street and num else (street if street and street != main else "")
        area = p.get("district") or p.get("locality") or ""
        city = p.get("city") or p.get("county") or ""
        st = UF.get(p.get("state", ""), p.get("state", ""))
        where = ", ".join(x for x in [city if city != main else "", st] if x)
        sub = " · ".join(x for x in [addr if name else "", area if area not in (main, city) else "", where] if x)
        key = (main.lower(), sub.lower())
        if key in seen:   # a long avenue comes back once per OSM segment
            continue
        seen.add(key)
        out.append(dict(lat=round(lat, 6), lon=round(lon, 6), main=main, sub=sub,
                        kind="street" if p.get("osm_key") == "highway" else
                        "area" if p.get("osm_key") in ("place", "boundary") else
                        "address" if not name else "place"))
        if len(out) == 6:
            break
    return out


# ---------- walking route along streets ----------

def _straight_order(start, stops):
    """Nearest neighbour then 2-opt on an open path, in metres (same as the demo's fallback)."""
    pts = [start] + stops
    d = lambda i, j: scanner.dist_m(pts[i][0], pts[i][1], pts[j][0], pts[j][1])  # noqa: E731
    left, path, cur = list(range(1, len(pts))), [0], 0
    while left:
        nxt = min(left, key=lambda j: d(cur, j))
        left.remove(nxt)
        path.append(nxt)
        cur = nxt
    improved, guard = True, 0
    while improved and guard < 50:
        improved, guard = False, guard + 1
        for i in range(1, len(path) - 1):
            for k in range(i + 1, len(path)):
                a, b, c = path[i - 1], path[i], path[k]
                e = path[k + 1] if k + 1 < len(path) else None
                before = d(a, b) + (d(c, e) if e is not None else 0)
                after = d(a, c) + (d(b, e) if e is not None else 0)
                if after < before - 0.5:
                    path[i:k + 1] = path[i:k + 1][::-1]
                    improved = True
    return [i - 1 for i in path[1:]]


def _legs(osrm_legs):
    out = []
    for lg in osrm_legs:
        pts = []
        for st in lg.get("steps", []):
            for lon, lat in st["geometry"]["coordinates"]:
                p = [round(lat, 6), round(lon, 6)]
                if not pts or pts[-1] != p:
                    pts.append(p)
        out.append(dict(distance_m=round(lg["distance"]), duration_s=round(lg["duration"]), path=pts))
    return out


def _streets(waypoints):
    """The street the router put each stop on (the nearest walkable way, an approximation of its address) and
    how far the stop is from it, in metres. None where that way has no name."""
    return [dict(name=w["name"], off_m=round(w.get("distance") or 0)) if w.get("name") else None for w in waypoints]


def street_route(start, stops):
    """Order stops along streets with OSRM's trip service (foot); fall back to straight-line order routed along
    streets; raise if OSRM is unreachable (the demo then keeps its own straight-line order)."""
    if not stops:
        return dict(source="none", order=[], legs=[])
    pts = [start] + stops
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in pts)
    opts = "steps=true&geometries=geojson&overview=false"
    if len(pts) <= OSRM_TRIP_MAX:
        # roundtrip from the start; the last leg (back to the start) is dropped
        r = http_json(f"{OSRM}/trip/v1/foot/{coords}?source=first&roundtrip=true&{opts}", OSRM_T, timeout=60)
        if r.get("code") == "Ok":
            pos = [w["waypoint_index"] for w in r["waypoints"]]
            order = [i - 1 for i in sorted(range(1, len(pts)), key=lambda i: pos[i])]
            return dict(source="osrm-trip-foot", order=order, legs=_legs(r["trips"][0]["legs"][:len(stops)]),
                        streets=_streets(r["waypoints"][1:]))   # trip waypoints come in input order
    order = _straight_order(start, stops)
    seq = [start] + [stops[i] for i in order]
    coords = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in seq)
    r = http_json(f"{OSRM}/route/v1/foot/{coords}?{opts}", OSRM_T, timeout=60)
    if r.get("code") != "Ok":
        raise UpstreamError(f"osrm: {r.get('code')}")
    named = _streets(r["waypoints"][1:])                    # route waypoints come in visiting order
    streets = [None] * len(stops)
    for j, i in enumerate(order):
        streets[i] = named[j]
    return dict(source="osrm-route-foot", order=order, legs=_legs(r["routes"][0]["legs"]), streets=streets)


_route_cache = LRU(64)   # route of up to 400 stops with its leg paths: can reach a few MB


def _route_key(start, stops):
    return hashlib.sha1(json.dumps([start, stops]).encode()).hexdigest()


def route_known(start, stops):
    """Whether route_cached() has this route already: only a miss asks OSRM, so only a miss is limited."""
    return _route_key(start, stops) in _route_cache


def route_cached(start, stops):
    h = _route_key(start, stops)
    out = _route_cache.get(h)
    if out is None:
        out = _route_cache[h] = street_route(start, stops)
    return out


# ---------- addresses (optional: Google Geocoding API) ----------

GOOGLE_T = Throttle(0.1)
ADDR_LOCK = threading.Lock()
_google_key = []


def env_file():
    """The local secrets file: RADAR_ENV_FILE, else ~/.config/radar-dengue/.env. It lives outside the repo so
    no build context (Cloud Build, Docker) can pick it up."""
    return Path(os.environ.get("RADAR_ENV_FILE") or Path.home() / ".config" / "radar-dengue" / ".env").expanduser()


def google_key():
    """GOOGLE_MAPS_API_KEY from the environment or the local secrets file (env_file). Without it the page shows
    only the nearest street the router gives. The key stays on the server and is never logged."""
    if not _google_key:
        k = os.environ.get("GOOGLE_MAPS_API_KEY", "")
        env = env_file()
        if not k and env.is_file():
            for line in env.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("GOOGLE_MAPS_API_KEY="):
                    k = line.split("=", 1)[1].strip().strip("'\"")
        _google_key.append(k)
    return _google_key[0]


GMAP_BODY = {
    "roadmap": dict(mapType="roadmap", language="pt-BR", region="BR", scale="scaleFactor2x", highDpi=True),
    # the roads and their names alone, transparent, for over the aerial image
    "labels": dict(mapType="satellite", language="pt-BR", region="BR", layerTypes=["layerRoadmap"], overlay=True,
                   scale="scaleFactor2x", highDpi=True),
}
_gmap_sessions, GMAP_LOCK = {}, threading.Lock()


def gmap_session(kind):
    """Map Tiles API session token for one kind of tile; Google gives it about two weeks, renewed a day early."""
    with GMAP_LOCK:
        tok, exp = _gmap_sessions.get(kind, (None, 0))
        if not tok or time.time() > exp - 86400:
            req = urllib.request.Request("https://tile.googleapis.com/v1/createSession?key=" + google_key(),
                                         data=json.dumps(GMAP_BODY[kind]).encode(), headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    d = json.loads(r.read())
                tok, exp = d["session"], float(d.get("expiry") or time.time() + 86400)
            except Exception as ex:   # the URL holds the key: only the kind of failure goes on
                raise UpstreamError("map session failed: " + type(ex).__name__) from None
            _gmap_sessions[kind] = (tok, exp)
        return tok


_gmap_conns = queue.LifoQueue()


def gmap_fetch(path):
    """One GET from tile.googleapis.com over a kept-alive connection: a new TLS handshake per tile made a map
    view take 6 s to fill. Connections are handed back to a small pool; a stale one is replaced once."""
    for attempt in range(2):
        try:
            conn = _gmap_conns.get_nowait()
        except queue.Empty:
            conn = http.client.HTTPSConnection("tile.googleapis.com", timeout=20)
        try:
            conn.request("GET", path)
            r = conn.getresponse()
            data = r.read()
            if r.status != 200:
                raise UpstreamError(f"tiles: HTTP {r.status}")
            if _gmap_conns.qsize() < 12:
                _gmap_conns.put(conn)
            else:
                conn.close()
            return data, r.getheader("Content-Type", "image/png"), r.getheader("Cache-Control")
        except RuntimeError:
            conn.close()
            raise
        except Exception as ex:
            conn.close()
            if attempt:   # DNS, TLS, a reset or a timeout, twice
                raise UpstreamError("tiles: " + type(ex).__name__) from None


def google_geocode(**params):
    q = urllib.parse.urlencode(dict(params, key=google_key(), language="pt-BR"))
    GOOGLE_T.wait()
    try:
        with urllib.request.urlopen("https://maps.googleapis.com/maps/api/geocode/json?" + q, timeout=20) as r:
            res = json.loads(r.read())
    except Exception as ex:   # the URL holds the key: never let it reach a log or a traceback
        raise UpstreamError("geocoding failed: " + type(ex).__name__) from None
    if res.get("status") not in ("OK", "ZERO_RESULTS"):
        raise UpstreamError("geocoding: " + str(res.get("status")))
    return res.get("results") or []


def _parts(result):
    """Google address components by type: long names, and the state's two letters as "uf"."""
    out = {}
    for c in result.get("address_components", []):
        for t in c["types"]:
            out.setdefault(t, c["long_name"])
            if t == "administrative_area_level_1":
                out["uf"] = c["short_name"]
            if t == "country":
                out["cc"] = c["short_name"].lower()
    return out


def google_place_name(lat, lon):
    """place_name() from Google: neighbourhood, city, state and where (br, abroad, sea)."""
    res = google_geocode(latlng=f"{lat},{lon}")
    a = {}
    for r in res:   # the first results are the most specific; later ones fill what they lack
        for k, v in _parts(r).items():
            a.setdefault(k, v)
    hood = a.get("sublocality_level_1") or a.get("sublocality") or a.get("neighborhood") or a.get("administrative_area_level_4")
    city = a.get("administrative_area_level_2") or a.get("locality") or ""
    on_land = bool(hood or a.get("route") or a.get("locality") or a.get("administrative_area_level_2"))
    return dict(name=hood or city or "Esta área", city=city, state=a.get("uf", ""),
                where="abroad" if a.get("cc") not in (None, "br") else "br" if on_land else "sea")


def google_search(q):
    """geocode() from Google: up to 5 places in Brazil for a typed address."""
    out = []
    for r in google_geocode(address=q, components="country:BR")[:5]:
        a, loc = _parts(r), r["geometry"]["location"]
        if set(r.get("types", [])) == {"country", "political"}:   # nothing matched: Google answers "Brasil"
            continue
        main = (a.get("route", "") + (f", {a['street_number']}" if a.get("street_number") and a.get("route") else "")) \
            or a.get("point_of_interest") or a.get("sublocality_level_1") or a.get("administrative_area_level_2") \
            or r["formatted_address"].split(",")[0]
        area = a.get("sublocality_level_1") or ""
        city = a.get("administrative_area_level_2") or a.get("locality") or ""
        sub = " · ".join(x for x in [area if area != main else "", ", ".join(x for x in [city if city != main else "", a.get("uf", "")] if x)] if x)
        out.append(dict(lat=loc["lat"], lon=loc["lng"], main=main, sub=sub))
    return out


PLACES = "https://places.googleapis.com/v1"
GOOGLE_AREA = {"locality", "sublocality", "sublocality_level_1", "neighborhood", "postal_code", "political",
               "administrative_area_level_1", "administrative_area_level_2", "administrative_area_level_3",
               "administrative_area_level_4"}
_pick_cache = LRU(2048)   # Google place id -> its point
_places_off = [0.0]   # until when search as you type skips Google after it refused the key


def google_places(path, body=None, fields=None):
    """One call to Places API (New). The key goes in a header, never in a URL a log could show."""
    h = {"X-Goog-Api-Key": google_key(), "Content-Type": "application/json"}
    if fields:
        h["X-Goog-FieldMask"] = fields
    data = json.dumps(body).encode() if body is not None else None
    GOOGLE_T.wait()
    try:
        with urllib.request.urlopen(urllib.request.Request(PLACES + path, data=data, headers=h), timeout=10) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as ex:
        try:
            why = json.loads(ex.read()).get("error", {}).get("status", "")
        except Exception:
            why = ""
        raise UpstreamError(f"places: HTTP {ex.code} {why}") from None
    except Exception as ex:
        raise UpstreamError("places failed: " + type(ex).__name__) from None


def google_suggest(q, bias=None, session=None):
    """suggest() from Google Places Autocomplete (New): up to 6 predictions in Brazil, each with its place id."""
    body = dict(input=q, languageCode="pt-BR", regionCode="br", includedRegionCodes=["br"])
    if session:
        body["sessionToken"] = session
    if bias:
        body["locationBias"] = dict(circle=dict(center=dict(latitude=bias[0], longitude=bias[1]), radius=30000.0))
    out = []
    for s in google_places("/places:autocomplete", body).get("suggestions", []):
        p = s.get("placePrediction")
        if not p or not p.get("placeId"):
            continue
        f = p.get("structuredFormat") or {}
        main = (f.get("mainText") or {}).get("text") or (p.get("text") or {}).get("text", "")
        sub = (f.get("secondaryText") or {}).get("text", "")
        sub = re.sub(r",?\s*(Brasil|Brazil)$", "", sub).strip(" ,")
        types = set(p.get("types") or [])
        out.append(dict(id=p["placeId"], main=main, sub=sub,
                        kind="street" if "route" in types else
                        "area" if types and types <= GOOGLE_AREA | {"geocode"} else
                        "address" if types & {"street_address", "premise", "subpremise"} else "place"))
        if len(out) == 6:
            break
    return out


def google_pick(pid, session=None):
    """The point of one autocomplete result (Place Details, location only). Closes the autocomplete session."""
    known = _pick_cache.get(pid)
    if known is not None:
        return known
    qs = urllib.parse.urlencode(dict(languageCode="pt-BR", **({"sessionToken": session} if session else {})))
    loc = google_places(f"/places/{urllib.parse.quote(pid)}?{qs}", fields="location").get("location") or {}
    if "latitude" not in loc or "longitude" not in loc:
        raise UpstreamError("places: no location")
    out = dict(lat=round(loc["latitude"], 6), lon=round(loc["longitude"], 6))
    _pick_cache[pid] = out
    return out


def site_address(key, sid):
    """The street address nearest to one place of a finished scan: {address, street, number, exact}. Asked of
    Google once, when the place's card is first shown, and kept in the scan's folder (addresses.json). None when
    there is no such finished scan or place."""
    folder = CACHE / key
    f = folder / "addresses.json"
    if not (folder / "demo.json").is_file():
        return None
    with ADDR_LOCK:
        known = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    if sid in known:
        return known[sid]
    d = json.loads((folder / "demo.json").read_text(encoding="utf-8"))
    s = next((x for x in d["sites"] if x["id"] == sid), None)
    if s is None:
        return None
    res = google_geocode(latlng=f"{s['lat']},{s['lon']}", result_type="street_address|premise")
    out = dict(address=None)
    if res:
        a = _parts(res[0])
        street, number = a.get("route"), a.get("street_number")
        if street:
            out = dict(address=street + (f", {number}" if number else ""), street=street, number=number,
                       exact=res[0]["geometry"].get("location_type") == "ROOFTOP")
    with ADDR_LOCK:
        known = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        known[sid] = out
        f.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")
    return out


# ---------- city and weather context: official numbers, each with its source ----------

_ibge = {}               # IBGE's municipality table, read once (about 5,570 entries)
_ctx_cache = LRU(512)    # (rounded point, day) -> dengue level and rain


def _norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", str(s).lower()) if c.isalnum())


def ibge_code(city, uf):
    """IBGE's 7-digit code of a municipality, from its name and state (IBGE localidades API, read once)."""
    if not _ibge:
        for m in http_json("https://servicodados.ibge.gov.br/api/v1/localidades/municipios", Throttle(0), timeout=40):
            try:
                st = m["microrregiao"]["mesorregiao"]["UF"]["sigla"]
            except Exception:
                st = ((m.get("regiao-imediata") or {}).get("regiao-intermediaria") or {}).get("UF", {}).get("sigla", "")
            _ibge[(_norm(m["nome"]), st)] = m["id"]
    return _ibge.get((_norm(city), uf))


def city_context(lat, lon):
    """{dengue: {city, level, cases, week}, rain: {mm, days, wet_days, until}}; a part that fails is None.
    Dengue: InfoDengue's weekly alert for the municipality (its level 1 to 4 and the reported cases, never its
    model estimates). Rain: Open-Meteo's daily totals at the rounded point for the last 14 days. No forecast."""
    k = (lat, lon, dt.date.today().isoformat())
    known = _ctx_cache.get(k)
    if known is not None:
        return known
    out = dict(dengue=None, rain=None)
    try:
        p = place_name(lat, lon)
        code = ibge_code(p.get("city"), p.get("state"))
        if code:
            y, w, _ = dt.date.today().isocalendar()
            q = urllib.parse.urlencode(dict(geocode=code, disease="dengue", format="json", ew_start=max(1, w - 8), ew_end=w,
                                            ey_start=y, ey_end=y))
            rows = http_json("https://info.dengue.mat.br/api/alertcity?" + q, Throttle(0), timeout=30)
            if rows:
                r = max(rows, key=lambda x: x.get("SE") or 0)
                se = str(r.get("SE") or "")
                out["dengue"] = dict(city=p["city"], level=r.get("nivel"), cases=r.get("casos"),
                                     week=f"{se[4:]} de {se[:4]}" if len(se) == 6 else se)
    except Exception as ex:
        log("context: dengue level failed: " + type(ex).__name__)
    try:
        q = urllib.parse.urlencode(dict(latitude=round(lat, 2), longitude=round(lon, 2), daily="precipitation_sum",
                                        past_days=14, forecast_days=1, timezone="auto"))
        d = http_json("https://api.open-meteo.com/v1/forecast?" + q, Throttle(0), timeout=30)["daily"]
        days = [(t, v) for t, v in zip(d["time"], d["precipitation_sum"]) if v is not None and t < dt.date.today().isoformat()][-14:]
        if days:
            out["rain"] = dict(mm=round(sum(v for _, v in days), 1), days=len(days), wet_days=sum(1 for _, v in days if v >= 1),
                               until=days[-1][0])
    except Exception as ex:
        log("context: rain failed: " + type(ex).__name__)
    if out["dengue"] or out["rain"]:
        _ctx_cache[k] = out
    return out


# ---------- scan jobs ----------

JOBS, JOBS_LOCK = {}, threading.RLock()   # re-entrant: scan_status calls job.progress() while holding it
SCAN_LOCK = threading.Lock()   # one scan at a time: Esri, Planetary Computer and Overpass stay unhurried


class Job:
    def __init__(self, key, lat, lon, r):
        self.key, self.lat, self.lon, self.r = key, lat, lon, r
        self.status, self.stage, self.stage_t, self.error, self.t0 = "queued", "image", time.monotonic(), None, time.monotonic()
        self.created, self.ended = time.monotonic(), None   # ended: when it finished (prune_jobs)
        # Live progress: the aerial square once the mosaic exists, and the places each source found so far.
        # Lists are replaced, never changed in place, so a progress reply never sees half an update.
        self.out, self.square, self.image, self.partial, self.batches = None, None, None, [], []
        self.mosaic = None   # (im, ox, oy, z) from on_mosaic: build_scan reuses it instead of reading the tiles again
        # Batches that end before the mosaic (OSM and the registers often do) wait here: x, y need its square.
        self.early, self.sites_lock = [], threading.Lock()

    def set_stage(self, s):
        self.stage, self.stage_t = s, time.monotonic()

    def on_log(self, msg):
        """scan() and context() progress lines -> stage keys. Nothing is printed. The image stage ends with its
        batch (on_sites), not with a log line: "detector not used" comes before the pools are found."""
        m = str(msg)
        if m.startswith(("detector:", "modal ")):  # where the detectors ran and how long; counts only, no places
            log(m)
        if m.startswith("mosaic"):
            self.set_stage("pool")
        elif m.startswith("sentinel-2"):   # done or failed
            self.set_stage("osm")
        elif m.startswith("places"):
            self.set_stage("heat")
        elif m.startswith("landsat"):
            self.set_stage("low")

    def on_mosaic(self, im, ox, oy, z, mpp):
        """Write aerial.jpg as soon as the mosaic exists, so the page can show it while the scan goes on."""
        # meta["imagery"]["m_per_px"] is rounded to 3 decimals and build_scan uses that: same here, same square
        self.mosaic = (im, ox, oy, z)
        sq = aerial_square(im, ox, oy, z, round(mpp, 3), self.lat, self.lon, self.r)
        write_aerial(self.out, im, sq)
        with self.sites_lock:
            self.square = sq
            for source, pts in self.early:
                self._add_sites(source, pts)
            self.early = []
            # zoom: the page warns at once when the area has no zoom-19 imagery (the detectors need it)
            self.image = dict(src="aerial.jpg", side_m=round(sq["side_m"], 1), px=AERIAL_PX, zoom=z)

    def on_sites(self, source, pts):
        """A source is final: keep its places (kind, group, lat, lon, x, y as in the demo JSON). Never logged.
        Called from the scan's source threads, one at a time; before the mosaic exists the batch waits."""
        if source == "image":
            self.set_stage("pond")
        with self.sites_lock:
            if self.square is None:
                self.early.append((source, pts))
            else:
                self._add_sites(source, pts)

    def _add_sites(self, source, pts):
        sq = self.square
        new = []
        for s in pts:
            x, y = site_xy(s["lat"], s["lon"], sq)
            new.append(dict(kind=s["kind"], group=site_group(s["kind"], strategic=source in ("osm", "places")),
                            priority=scanner.KINDS[s["kind"]]["prio"], lat=s["lat"], lon=s["lon"],
                            x=round(x, 4), y=round(y, 4), batch=len(self.batches) + 1))
        self.partial = self.partial + new
        self.batches = self.batches + [dict(source=source, n=len(new))]

    def progress(self):
        now = time.monotonic()
        d = dict(status=self.status, stage=self.stage, elapsed_s=round(now - self.t0), stage_s=round(now - self.stage_t),
                 image=self.image, sites=self.partial, batches=self.batches)
        if self.status == "queued":
            with JOBS_LOCK:
                d["ahead"] = sum(1 for j in JOBS.values() if j is not self and j.status in ("queued", "running")
                                 and j.created < self.created)
        return d

    def run(self):
        with SCAN_LOCK:
            self.status, self.t0 = "running", time.monotonic()
            self.set_stage("image")
            log("scan started")
            try:
                build_scan(self, route=False)
                self.status = "done"
                log(f"scan done in {time.monotonic() - self.t0:.0f} s")
            except Exception as ex:
                self.status, self.error = "error", repr(ex)[:200]
                log("scan failed: " + type(ex).__name__)
                traceback.print_exc(limit=3)
            finally:
                self.mosaic = None
                self.ended = time.monotonic()


def write_crop(path, crop):
    cv2.imwrite(str(path), cv2.resize(crop, (360, 360), interpolation=cv2.INTER_CUBIC), [cv2.IMWRITE_JPEG_QUALITY, 84])


def aerial_square(im, ox, oy, z, mpp, lat, lon, r):
    """The square of the mosaic the demo shows: (r + scanner.MOSAIC_MARGIN_M) m each side of the scan centre. The
    scanner builds its mosaic with the same margin, so the square lies inside it."""
    gx_c, gy_c = scanner.global_px(lat, lon, z)
    half = int((r + scanner.MOSAIC_MARGIN_M) / mpp)
    x0, y0 = int(gx_c - ox - half), int(gy_c - oy - half)
    return dict(z=z, mpp=mpp, ox=ox, oy=oy, x0=x0, y0=y0, half=half, side_m=2 * half * mpp)


def aerial_crop(im, sq):
    """The aerial square's pixels: always 2 * half a side, black where the mosaic does not reach (a pixel of
    rounding at most), so resizing it to AERIAL_PX scales both axes alike and x, y and image.side_m hold."""
    x0, y0, side = sq["x0"], sq["y0"], 2 * sq["half"]
    h, w = im.shape[:2]
    if x0 >= 0 and y0 >= 0 and x0 + side <= w and y0 + side <= h:
        return im[y0:y0 + side, x0:x0 + side]
    square = np.zeros((side, side) + im.shape[2:], im.dtype)
    ax, ay, bx, by = max(0, x0), max(0, y0), min(w, x0 + side), min(h, y0 + side)
    if bx > ax and by > ay:
        square[ay - y0:by - y0, ax - x0:bx - x0] = im[ay:by, ax:bx]
    return square


def write_aerial(out, im, sq):
    square = aerial_crop(im, sq)
    tmp = out / "aerial.tmp.jpg"
    grow = square.shape[0] < AERIAL_PX
    cv2.imwrite(str(tmp), cv2.resize(square, (AERIAL_PX, AERIAL_PX), interpolation=cv2.INTER_CUBIC if grow else cv2.INTER_AREA),
                [cv2.IMWRITE_JPEG_QUALITY, 88])
    tmp.replace(out / "aerial.jpg")
    write_aerial_small(out)


def write_aerial_small(out):
    """aerial-2k.jpg from aerial.jpg (written with it; made on request for scans cached before it existed)."""
    big = cv2.imread(str(out / "aerial.jpg"))
    if big is None:
        return False
    tmp = out / f"aerial-2k.{threading.get_ident()}.tmp.jpg"   # two requests may make it at once
    cv2.imwrite(str(tmp), cv2.resize(big, (AERIAL_SMALL_PX, AERIAL_SMALL_PX), interpolation=cv2.INTER_AREA),
                [cv2.IMWRITE_JPEG_QUALITY, 88])
    tmp.replace(out / "aerial-2k.jpg")
    return True


def site_xy(lat, lon, sq):
    """A place's position in the aerial square, 0 to 1 from the top left (the demo JSON's x, y)."""
    gx, gy = scanner.global_px(lat, lon, sq["z"])
    return (gx - sq["ox"] - sq["x0"]) / (2 * sq["half"]), (gy - sq["oy"] - sq["y0"]) / (2 * sq["half"])


def site_group(kind, strategic):
    return "strategic" if strategic else ("tank" if kind in ("water_tank", "tank") else kind)


def detector_reason(det):
    """Why the trained detectors did not run, in a few words for the page."""
    if det.get("used"):
        return ""
    skip = str(det.get("skipped") or "")
    if skip.startswith("zoom"):
        return "sem detector neste zoom"
    if skip.startswith("--no-detector"):
        return "detector desligado"
    return "detector não carregado" if det.get("error") else "detector não usado"


def build_scan(job, out=None, route=True):
    """Scan the job's point and write demo.json, aerial.jpg, the overlays and the crops in `out`. route=False leaves
    demo.json's route empty: a live scan's page keeps only the places within 500 m of the exact spot, so it asks
    POST /route for its own list anyway (demo/app.js setData), and the server's route only cost time."""
    lat, lon, r = job.lat, job.lon, job.r
    out = Path(out) if out else CACHE / job.key
    (out / "crops").mkdir(parents=True, exist_ok=True)
    job.out = out
    # scan.py v2 defaults: detectors on, business registers on, tarps off. The detector models stay loaded in
    # this process between scans (scan.detector_model() keeps them). scan() runs the area context beside the
    # other sources and records a failure in meta["context"]["error"].
    # write_files=False: none of scan()'s own files (sites.json, map.jpg, ...) is served, and on Cloud Run each
    # file written to the cache mount costs about 80 ms.
    res = scanner.scan(lat, lon, r, out=out, use_context=True, log=job.on_log,
                       on_mosaic=job.on_mosaic, on_sites=job.on_sites, write_files=False)
    meta = res["meta"]
    arrays = res.get("context_arrays")
    # Places to check: what the image shows (pools, water tanks, ponds; OSM points are skipped here) and the
    # strategic points (OSM plus business registers), which scan() lists apart under `strategic`.
    raw = [s for s in res["sites"] if s.get("source") != "osm"] + list(res.get("strategic") or [])
    job.set_stage("build")

    img = meta["imagery"]
    z, mpp = img["zoom"], img["m_per_px"]
    ortho = img.get("source") if img.get("source") in scanner.ORTHO else None
    mos, job.mosaic = job.mosaic, None   # a finished Job stays in JOBS: it must not keep the image (about 50 MB)
    if mos is not None and mos[3] == z:
        im, ox, oy, _ = mos
    else:
        im, ox, oy, _ = scanner.mosaic(lat, lon, r, z, source=ortho)   # tiles are cached by the scan: no new requests
    sq = aerial_square(im, ox, oy, z, mpp, lat, lon, r)
    x0, y0, half, side_m = sq["x0"], sq["y0"], sq["half"], sq["side_m"]
    if job.square != sq:   # a live job wrote the same square when the mosaic came in
        write_aerial(out, im, sq)

    img_source = img["provider"] if ortho else "Esri World Imagery" + (f" ({img['provider']})" if img.get("provider") else "")
    img_date = fmt_date(img.get("date")) or (str(img["date"]) if img.get("date") else None)   # an orthophoto has only a year
    credits = list(meta.get("credits") or [])
    det = meta.get("detector") or {}

    def src_line(s):
        if s["id"].startswith("s"):
            who, how = STRATEGIC_SRC.get(s.get("source"), ("um cadastro", "Consta em um cadastro"))
            full = next((c for c in credits if c.startswith(who)), who)
            return how + ".", full
        if s["kind"] == "pond":
            return "Água aberta na passagem do Sentinel-2.", f"Sentinel-2 L2A (ESA Copernicus), {fmt_date((meta.get('sentinel2') or {}).get('date')) or ''}".rstrip(", ")
        how = "Visto por um detector na imagem aérea." if s.get("source") == "detector" else "Visto pela cor na imagem aérea."
        return how, f"{img_source}, {img_date or 'data desconhecida'}"

    # Crops and overlays are written 16 at a time: on Cloud Run each file in the cache mount takes about 80 ms to
    # upload, one by one that was 8 s for 100 crops. demo.json is written last, once they all exist.
    writer = cf.ThreadPoolExecutor(16, thread_name_prefix="write")
    writes = []
    sites, crop_jobs = [], []
    for s in raw:
        kind = s["kind"]
        cm = CROP_M_SMALL if kind in ("water_tank", "tank") else CROP_M
        gx, gy = scanner.global_px(s["lat"], s["lon"], z)
        px, py = int(gx - ox), int(gy - oy)
        ch = int(cm / mpp)
        crop = im[max(0, py - ch):py + ch, max(0, px - ch):px + ch]
        crop_jobs.append((s["id"], s["lat"], s["lon"], cm, crop))
        x, y = site_xy(s["lat"], s["lon"], sq)
        bearing = (math.degrees(math.atan2(x - 0.5, 0.5 - y)) + 360) % 360
        label, check, fix = KINDS.get(kind, (kind.replace("_", " ").capitalize(),
                                             "Pode ter água parada aqui?", "Esvazie ou cubra o que junta água."))
        if kind == "construction" and s.get("mapped_year"):  # OSM keeps finished sites tagged for years
            label = f"{'Obra parada' if s.get('stalled') else 'Possível obra'} (mapeada em {s['mapped_year']})"
        how, src = src_line(s)
        group = site_group(kind, strategic=s["id"].startswith("s"))
        sites.append(dict(id=s["id"], kind=kind, group=group, label=label, check=check, fix=fix, how=how, src=src,
                          priority=s["priority"], dist_m=s["dist_m"], area_m2=s.get("area_m2"), source=s.get("source"),
                          lat=s["lat"], lon=s["lon"], x=round(x, 4), y=round(y, 4), bearing=round(bearing, 1),
                          crop=f"crops/{s['id']}.jpg", crop_m=2 * cm))

    def save_crop(sid, crop):
        if crop.shape[:2] != (CROP_PX, CROP_PX):
            crop = cv2.resize(crop, (CROP_PX, CROP_PX), interpolation=cv2.INTER_CUBIC)
        if ortho:   # a mild unsharp mask: edges read crisper at this enlargement, nothing is added
            crop = cv2.addWeighted(crop, 1.5, cv2.GaussianBlur(crop, (0, 0), 3), -0.5, 0)
        cv2.imwrite(str(out / "crops" / f"{sid}.jpg"), crop, [cv2.IMWRITE_JPEG_QUALITY, 88])

    # The orthophoto patches are read one at a time (cached requests; a miss must not turn into parallel requests
    # to a city's server); resizing and writing go to the pool.
    for sid, slat, slon, cm, crop in crop_jobs:
        if ortho:   # twice the pixels of the mosaic the detectors read, from the same cached requests
            try:
                crop = scanner.ortho_patch(ortho, slat, slon, cm, z)
            except Exception:
                pass
        if crop.size:
            writes.append(writer.submit(save_crop, sid, crop))

    counts, groups, by_source = {}, {}, {}
    for s in sites:
        counts[s["kind"]] = counts.get(s["kind"], 0) + 1
        groups[s["group"]] = groups.get(s["group"], 0) + 1
        if s["group"] == "strategic":
            by_source[s["source"]] = by_source.get(s["source"], 0) + 1

    ctx = meta.get("context", {})
    has_heat = arrays is not None and arrays.get("anom") is not None
    if arrays is not None:
        writes.append(writer.submit(draw_overlays, out, arrays, lat, lon, r, z, ox + x0, oy + y0, 2 * half))

    try:
        place = place_name(lat, lon)
    except Exception:
        place = dict(name="Esta área", city="", state="")
    if route:
        try:
            route = route_cached([lat, lon], [[s["lat"], s["lon"]] for s in sites])
        except Exception as ex:
            route = dict(source="error", error=type(ex).__name__)
    else:
        route = None

    s2 = meta.get("sentinel2", {})
    finder = ("Piscinas e caixas-d'água: detectores treinados" if det.get("used")
              else "Piscinas e caixas abertas: regra de cor" + (" e classificador de recortes" if (meta.get("classifier") or {}).get("used") else ""))
    stages = [
        dict(key="image", label="Baixando a imagem aérea", detail=f"{img_date or 'data desconhecida'} · " + (f"{round(img['source_res_m'] * 100)} cm por pixel" if ortho
                                                               else f"{f'{mpp:.1f}'.replace('.', ',')} m por pixel")),
        dict(key="pool", label="Procurando piscinas e caixas-d'água",
             detail="Detectores treinados" if det.get("used") else "Regra de cor (" + detector_reason(det) + ")"),
    ]
    if groups.get("tarp"):
        stages.append(dict(key="tarp", label="Procurando lonas"))
    stages += [
        dict(key="pond", label="Checando lagoas na última passagem do Sentinel-2", detail=fmt_date(s2.get("date")) or ""),
        dict(key="osm", label="Listando borracharias, oficinas e ferros-velhos", detail="OpenStreetMap e cadastros de empresas"),
        dict(key="heat", label="Medindo o calor da superfície", detail=f"{(ctx.get('landsat') or {}).get('scenes', 0)} passagens do Landsat"),
        dict(key="low", label="Mapeando terreno baixo perto de córregos"),
    ]
    data = dict(
        v=DATA_V, key=job.key, place=place, center=dict(lat=lat, lon=lon), radius_m=r,
        image=dict(src="aerial.jpg", side_m=round(side_m, 1), px=AERIAL_PX, date=img.get("date"), date_label=img_date,
                   source=img_source, zoom=z, m_per_px=round(side_m / AERIAL_PX, 3),
                   ortho=ortho, tiles=f"/tiles/{ortho}/" if ortho else None, tiles_z=list(TILE_Z) if ortho else None),
        overlays=dict(heat="heat.png" if has_heat else None, low="low.png" if arrays is not None else None),
        counts=counts, groups=groups, strategic_by_source=by_source,
        credits=credits, finder=finder,
        detector=dict(used=bool(det.get("used")), note=det.get("skipped") or det.get("error"), reason=detector_reason(det)),
        context=dict(heat_anom_c=ctx.get("heat_anom_built_c"), heat_percentile=ctx.get("heat_percentile"),
                     low_ground_share=ctx.get("low_ground_built_share"), low_ground_level=ctx.get("low_ground_level"),
                     landsat_scenes=(ctx.get("landsat") or {}).get("scenes"), sentinel2_date=s2.get("date"),
                     error=ctx.get("error")),
        sources=dict(sentinel2_error=s2.get("error"), sentinel2_note=None if s2.get("date") or s2.get("error") else s2.get("note"),
                     osm_error=(meta.get("osm") or {}).get("error"),
                     places_error=(meta.get("places") or {}).get("error")),
        flight=dict(half_within_m=350, ninety_within_m=500, mean_m=288),
        stages=stages,
        sites=sites,
        route=route,
    )
    try:
        for w in writes:
            w.result()   # an error writing a crop or an overlay fails the scan, as before
    finally:
        writer.shutdown(wait=True)
    tmp = out / "demo.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out / "demo.json")
    return data


def draw_overlays(out, a, lat, lon, r, z, gx0, gy0, span_px):
    """Heat and low-ground overlays resampled from the 30 m UTM grid onto the aerial square."""
    from pyproj import Transformer
    crs, tr, *_ = _grid(lat, lon, max(5000, r + 3000))
    ux0, uy1 = tr.c, tr.f
    to_utm = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    N = 256
    ii, jj = np.mgrid[0:N, 0:N]
    gpx, gpy = gx0 + (jj + 0.5) / N * span_px, gy0 + (ii + 0.5) / N * span_px
    lats, lons = np.vectorize(lambda X, Y: scanner.global_ll(X, Y, z))(gpx, gpy)
    ux, uy = to_utm.transform(lons, lats)
    col = np.clip(((ux - ux0) / RES).astype(int), 0, a["hand"].shape[1] - 1)
    row = np.clip(((uy1 - uy) / RES).astype(int), 0, a["hand"].shape[0] - 1)
    if a.get("anom") is not None:
        heat = np.zeros((N, N, 4), np.uint8)
        an = a["anom"][row, col]
        b = a["built"][row, col] & np.isfinite(an)
        t = np.clip(np.nan_to_num(an) / 3.0, 0, 1)
        heat[..., 0], heat[..., 1], heat[..., 2] = 232, (80 + (1 - t) * 90).astype(np.uint8), 31
        heat[..., 3] = np.where(b, np.clip((np.nan_to_num(an) - 0.4) / 2.4, 0, 1) * 190, 0).astype(np.uint8)
        cv2.imwrite(str(out / "heat.png"), cv2.cvtColor(cv2.GaussianBlur(heat, (5, 5), 0), cv2.COLOR_RGBA2BGRA))
    low = np.zeros((N, N, 4), np.uint8)
    hand, stream = a["hand"][row, col], a["streams"][row, col]
    low[..., 0], low[..., 1], low[..., 2] = 31, 138, 148
    low[..., 3] = np.where(stream, 220, np.where(hand < 5, 120, 0)).astype(np.uint8)
    cv2.imwrite(str(out / "low.png"), cv2.cvtColor(cv2.GaussianBlur(low, (5, 5), 0), cv2.COLOR_RGBA2BGRA))


BR_LON, BR_LAT = (-74.1, -34.7), (-33.8, 5.3)


def where_refused(lat, lon):
    """A reason not to scan this point (outside Brazil, out at sea), or None. Nominatim down: scan anyway."""
    if not (BR_LAT[0] <= lat <= BR_LAT[1] and BR_LON[0] <= lon <= BR_LON[1]):
        return "Este ponto fica fora do Brasil. O Radar Dengue só faz a varredura de lugares no Brasil."
    try:
        w = place_name(lat, lon).get("where")
    except Exception:
        return None
    if w == "abroad":
        return "Este ponto fica fora do Brasil. O Radar Dengue só faz a varredura de lugares no Brasil."
    if w == "sea":
        return "Este ponto parece estar no mar ou em água aberta. Mova o marcador para a terra."
    return None


def fresh_allowed(d, done):
    """Whether "fresh=1" may drop this cached answer and scan again. The page sends it only from "Varrer de novo",
    which it shows when a step did not run (demo/app.js, STAGE_RESULT: Sentinel-2 or OSM failed, no low-ground
    reading); that case is always allowed. Otherwise only an answer older than FRESH_MIN_AGE_S is scanned again, so
    fresh=1 cannot be used to rerun the same scan over and over."""
    src, ctx = d.get("sources") or {}, d.get("context") or {}
    if src.get("sentinel2_error") or src.get("osm_error") or ctx.get("low_ground_share") is None:
        return True
    try:
        return time.time() - done.stat().st_mtime > FRESH_MIN_AGE_S
    except OSError:
        return False


def prune_jobs():
    """Forget finished jobs after JOB_KEEP_S, so JOBS stays small. Call with JOBS_LOCK held."""
    now = time.monotonic()
    for k in [k for k, j in JOBS.items() if j.ended is not None and now - j.ended > JOB_KEEP_S]:
        del JOBS[k]


def active_jobs():
    with JOBS_LOCK:
        return sum(1 for j in JOBS.values() if j.status in ("queued", "running"))


def scan_status(lat, lon, r, fresh=False, admit=None):
    """(HTTP code, body) for a scan. A cached answer (200) and a job already queued or running (202) are answered
    as they are. Only a new scan asks admit(), which returns None to go ahead or a (code, body) refusal (429:
    too many scans, see SCAN_LIMITS). With fresh, a cached answer that fresh_allowed() lets go is scanned again;
    it is set aside (demo.prev.json) only once the new scan is admitted."""
    key = scan_key(lat, lon, r)
    done = CACHE / key / "demo.json"
    redo = None
    if done.exists():
        d = json.loads(done.read_text(encoding="utf-8"))
        if d.get("v") != DATA_V:
            redo = "old"   # built by an older scanner (see DATA_V): scan again
        elif fresh and fresh_allowed(d, done):
            redo = "fresh"
        else:
            return 200, d
    with JOBS_LOCK:
        prune_jobs()
        job = JOBS.get(key)
        if job and job.status == "error":
            del JOBS[key]   # report once; the next request starts a fresh scan
            return 502, dict(status="error", message="A varredura falhou. Tente de novo em um minuto.")
        if job and job.status in ("queued", "running"):
            return 202, dict(job.progress(), key=key)   # a poll: never counted against any limit
        if job and job.status == "done" and done.exists() and not redo:
            return 200, json.loads(done.read_text(encoding="utf-8"))
    # A new scan from here on.
    if admit:
        no = admit()
        if no:
            return no
    if key not in JOBS:
        why = where_refused(lat, lon)
        if why:
            return 422, dict(status="refused", message=why)
    with JOBS_LOCK:
        job = JOBS.get(key)
        if job and job.status in ("queued", "running"):   # another request started it meanwhile
            return 202, dict(job.progress(), key=key)
        if sum(1 for j in JOBS.values() if j.status in ("queued", "running")) >= SCAN_ACTIVE_MAX:
            return busy(BUSY_MSG, 60)
        if redo == "fresh" and done.exists():
            done.replace(done.with_name("demo.prev.json"))
        elif redo == "old" and done.exists():
            done.unlink()
        job = JOBS[key] = Job(key, lat, lon, r)
        threading.Thread(target=job.run, daemon=True).start()
        return 202, dict(job.progress(), key=key)


# ---------- abuse limits ----------
# The service is public and has one instance: scans hold it for minutes and call Esri, Planetary Computer and
# Overpass; the search and map endpoints are billed to the Google key. Limits are token buckets (a burst of n, then
# n per window), in memory, never written anywhere. A poll of a running scan and a cached answer are never counted.
# Nothing here logs an address of any kind.

SCAN_RADII = (500, 580)          # the server's default and documented value; the page always asks 580 (demo/app.js
                                 # SCAN_R: 500 m around the exact spot plus the rounding to 3 decimals)
SCAN_ACTIVE_MAX = 3              # scans queued or running: a 4th new one is refused (each takes 1 to 6 min)
SCAN_LIMITS = dict(client=(10, 600), all=(30, 600))   # new scans: 10 per 10 min per client (a room on one Wi-Fi), 30 per 10 min in all
# Search and place endpoints (Google with a key, else Nominatim and Photon). The page waits SUGGEST_MS = 250 ms after
# the last key before it asks /suggest and cancels the one before, so even nonstop typing sends at most 4 a second,
# and real typing (pauses between words) far fewer; 120 at once then 2 a second never stops a person.
SEARCH_LIMITS = dict(client=(120, 60), all=(600, 60))
# Map tiles through /gmap/: one view asks 20 to 40 at once, panning and zooming many more; the browser keeps each
# for an hour.
GMAP_LIMITS = dict(client=(600, 60), all=(1500, 60))
# Health units near a point (/care): one new lookup per scan, each up to a few Overpass requests in the background.
# Polls of a running lookup and cached answers are never counted. At most CARE_RUNNING_MAX run at once.
CARE_LIMITS = dict(client=(20, 60), all=(120, 60))
CARE_RUNNING_MAX = 8
# Walking routes (POST /route): one OSRM request (more for over 100 stops) per route not already cached here.
ROUTE_LIMITS = dict(client=(30, 60), all=(200, 60))
FRESH_MIN_AGE_S = 3600           # fresh=1 on a scan with every step done waits this long (fresh_allowed)
JOB_KEEP_S = 3600                # a finished job is forgotten after this long (prune_jobs)
QUERY_MAX = 200                  # characters of a search query
BUSY_MSG = "Muitas buscas agora. Tente de novo em um minuto."
BUSY_CLIENT_MSG = "Muitas buscas seguidas deste endereço. Tente de novo em alguns minutos."
MAPS_DOWN_MSG = "O serviço de mapas não respondeu. Tente de novo em instantes."   # 502: another service failed


class Bucket:
    """Token buckets by key: n tokens at most, refilled at n per `per_s` seconds. At most max_keys keys are kept,
    the least recently used dropped first (a dropped key starts full again, which is what it would be soon)."""

    def __init__(self, n, per_s, max_keys=4096):
        self.n, self.rate, self.max_keys = n, n / per_s, max_keys
        self.keys = {}   # key -> (tokens, monotonic time); dicts keep insertion order: oldest use first

    def _level(self, key, now):
        tokens, t = self.keys.get(key, (self.n, now))
        return min(self.n, tokens + (now - t) * self.rate)

    def wait_s(self, key, now):
        """0 if a token is there, else seconds until one is."""
        return max(0.0, (1 - self._level(key, now)) / self.rate)

    def take(self, key, now):
        tokens = self._level(key, now) - 1
        self.keys.pop(key, None)
        self.keys[key] = (tokens, now)
        while len(self.keys) > self.max_keys:
            del self.keys[next(iter(self.keys))]

    def reset(self):
        self.keys.clear()


LIMIT_LOCK = threading.Lock()
LIMITS = {name: {k: Bucket(*v) for k, v in spec.items()}
          for name, spec in (("scan", SCAN_LIMITS), ("search", SEARCH_LIMITS), ("gmap", GMAP_LIMITS),
                             ("care", CARE_LIMITS), ("route", ROUTE_LIMITS))}


def busy(message, retry_s):
    return 429, dict(status="busy", message=message, retry_s=int(math.ceil(retry_s)))


def take_limit(name, client):
    """None if the client may go ahead (and the request is counted), else a (429, body) refusal. A request
    refused by the global bucket does not use up the client's token, nor the other way round."""
    b = LIMITS[name]
    with LIMIT_LOCK:
        now = time.monotonic()
        mine, every = b["client"].wait_s(client, now), b["all"].wait_s(None, now)
        if mine or every:
            log(f"limit: {name} refused ({'client' if mine else 'all'})")
            return busy(BUSY_CLIENT_MSG if mine else BUSY_MSG, max(mine, every))
        b["client"].take(client, now)
        b["all"].take(None, now)
    return None


# Who a request comes from, for the per-client limits. X-Forwarded-For can be written by the client, so only the
# entries the platform appends count. Google's front end appends the address it took the connection from, the
# rightmost entry (Cloud Run; the external HTTPS load balancer documents the same for its own two entries). Direct
# requests to the run.app address therefore carry the client in the rightmost entry. Through Firebase Hosting the
# connection comes from Hosting's CDN (Fastly: the live site answers with x-served-by: cache-..., x-timer), which
# appends the client first, so the header ends "<client>, <Hosting's egress>". Hosting's egress is recognised by
# address only (Fastly's published ranges, Google's front-end ranges), never by a header: a direct caller can send
# any header, Fastly-Client-IP included, but not the rightmost entry. Then the entry left of it is the client,
# skipping any further CDN hops; Fastly-Client-IP is read only when no entry is left. Someone who connects through
# a CDN address of their own can still pick a key: the global buckets above are the limit no header changes.
# RADAR_CLIENT_HOPS=k (an integer) pins the choice to the entry k places left of the rightmost, once the deployed
# header shape is known (/health shows it without any address). An IPv6 client is keyed by its /64.
PROXY_NETS = [ipaddress.ip_network(n) for n in (
    # Fastly, https://api.fastly.com/public-ip-list (read 12 Dec 2026)
    "23.235.32.0/20", "43.249.72.0/22", "90.98.0.0/17", "90.98.128.0/18", "103.244.50.0/24", "103.245.222.0/23",
    "103.245.224.0/24", "104.156.80.0/20", "140.248.64.0/18", "140.248.128.0/17", "146.75.0.0/17", "151.101.0.0/16",
    "157.52.64.0/18", "167.82.0.0/17", "167.82.128.0/20", "167.82.160.0/20", "167.82.224.0/20", "172.111.64.0/18",
    "185.31.16.0/22", "199.27.72.0/21", "199.232.0.0/16", "2a04:4e40::/32", "2a04:4e42::/31", "2a04:4e44::/32",
    # Google front ends (the ranges Google's load balancers and proxies connect from)
    "35.191.0.0/16", "130.211.0.0/22",
    # Google's own service ranges (in https://www.gstatic.com/ipranges/goog.json, not in cloud.json; read 12 Dec
    # 2026). Firebase Hosting reaches Cloud Run from these (66.102.0.0/20 seen live), and no customer VM sends from
    # them. Only the front-end and fetcher blocks: goog.json minus cloud.json also lists ISP blocks of real users.
    "64.233.160.0/19", "66.102.0.0/20", "66.249.64.0/19", "72.14.192.0/18", "74.125.0.0/16", "108.177.0.0/17",
    "142.250.0.0/15", "172.217.0.0/16", "172.253.0.0/16", "173.194.0.0/16", "209.85.128.0/17", "216.58.192.0/19",
    "216.239.32.0/19", "2001:4860::/32", "2404:6800::/32", "2607:f8b0::/32", "2800:3f0::/32", "2a00:1450::/32",
    # internal hops: RFC 1918, carrier-grade NAT, unique local IPv6 (loopback and link-local are checked apart)
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "fc00::/7")]


def _ip(s):
    try:
        return ipaddress.ip_address(s.strip())
    except ValueError:
        return None


def _is_proxy(ip):
    return ip is not None and (ip.is_loopback or ip.is_link_local
                               or any(ip in n for n in PROXY_NETS if n.version == ip.version))


def client_of(headers, peer):
    """(key, how) for a request: key is a client address as a string (never logged), how says which rule chose it
    ("socket", "direct", "cdn", "pinned") for /health."""
    xff = [_ip(e) for e in ",".join(headers.get_all("X-Forwarded-For") or []).split(",") if e.strip()]
    if not xff:
        ip, how = _ip(peer or ""), "socket"
    elif os.environ.get("RADAR_CLIENT_HOPS", "").isdigit():
        ip, how = xff[max(0, len(xff) - 1 - int(os.environ["RADAR_CLIENT_HOPS"]))], "pinned"
    elif _is_proxy(xff[-1]):   # the platform's own entry, which the client cannot write
        i = len(xff) - 2
        for _ in range(3):   # further CDN hops (an edge and a shield), if any
            if i > 0 and _is_proxy(xff[i]):
                i -= 1
        ip = xff[i] if i >= 0 else (_ip(headers.get("Fastly-Client-IP") or "") or xff[-1])
        how = "cdn"
    else:
        ip, how = xff[-1], "direct"
    if ip is None:
        return "invalid", how
    if ip.version == 6:
        return str(ipaddress.ip_network(f"{ip}/64", strict=False)), how
    return str(ip), how


# Pages that may call the API from a browser: the public site, its Firebase twin, the service's own address
# (deploy/README.md) and local runs; RADAR_ORIGINS adds more, comma-separated (e.g. a custom domain). A page on the
# same host as the request is always allowed.
ORIGINS = {"https://radardengue.web.app", "https://radardengue.firebaseapp.com",
           "https://radar-dengue-118125344609.southamerica-east1.run.app",
           "http://localhost:8765", "http://127.0.0.1:8765"}
ORIGINS |= {o.strip().rstrip("/") for o in os.environ.get("RADAR_ORIGINS", "").split(",") if o.strip()}
# Endpoints that cost something per call: billed to the Google key or sent to a public service. Cross-site browser
# requests to them are refused.
GOOGLE_PATHS = ("/suggest", "/pick", "/geocode", "/place", "/context", "/address")
COSTLY_PATHS = GOOGLE_PATHS + ("/scan", "/care", "/route")


# ---------- HTTP ----------

# Static files: how long caches may keep them, and which are sent gzipped. Firebase Hosting's CDN in front keeps a
# "public" response for s-maxage and is purged only by a new Hosting release, not by a Cloud Run deploy; the files
# are not fingerprinted, so the times stay short. demo/shared/ holds the bundled example's Esri pixels: "private",
# never in a shared cache (AGENTS.md). Everything else the static handler serves stays "no-cache".
CC_PAGE = "public, max-age=300, s-maxage=600"      # pages, and the demo's code, which must match the API
# Pages only: once stale, a browser or the CDN may show the old page for up to a day while it fetches the new one.
# Not the demo's code: an app.js a day old could disagree with the API.
CC_HTML = CC_PAGE + ", stale-while-revalidate=86400"
CC_ASSET = "public, max-age=3600, s-maxage=3600"   # the landing's scripts, models, texture; icons
GZIP_EXT = {".html", ".htm", ".css", ".js", ".mjs", ".json", ".svg", ".txt", ".xml", ".glb", ".wasm", ".csv", ".kml"}
_GZ = LRU(256)   # (path, mtime_ns, size) -> gzipped bytes, or None when gzip does not pay; each file compressed once
# The only kinds of file the static handler serves from demo/ and landing/ (what the two pages load). Anything else
# there (landing/prep.py, the build scripts, a stray .env) is a 404. The crawler files in site/ are served by name
# (Handler.SITE_FILES), whatever their extension.
STATIC_EXT = {".html", ".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".ico", ".glb", ".woff2"}


# ---------- security headers ----------
# Sent on every response, the API's JSON and the error pages included. The Content-Security-Policy allows what the
# landing page and the demo load: three.js and the Draco decoder from jsDelivr (pinned to three@0.170.0; the decoder
# runs in a blob: worker and compiles WebAssembly, hence 'wasm-unsafe-eval'), Google Fonts, Esri's imagery tiles and
# tilemaps, OpenStreetMap's tiles, and this server (the API, /gmap/ for Google's tiles, /scans/, /tiles/). Inline
# scripts are allowed by their hashes, read from the pages themselves (inline_hashes), so editing one needs no change
# here; inline styles stay allowed (the demo writes style attributes). RADAR_CSP_REPORT_ONLY=1 sends the policy as
# Content-Security-Policy-Report-Only instead, an escape hatch if a browser breaks on it.
THREE_CDN = "https://cdn.jsdelivr.net/npm/three@0.170.0/"
CSP = (
    ("default-src", "'self'"),
    ("script-src", f"'self' {THREE_CDN} 'wasm-unsafe-eval'"),   # + the inline hashes
    ("style-src", "'self' 'unsafe-inline' https://fonts.googleapis.com"),
    ("font-src", "'self' https://fonts.gstatic.com"),
    ("img-src", "'self' data: blob: https://server.arcgisonline.com https://tile.openstreetmap.org"),
    ("connect-src", f"'self' blob: data: https://server.arcgisonline.com {THREE_CDN}"),
    ("worker-src", "'self' blob:"),
    ("object-src", "'none'"),
    ("base-uri", "'self'"),
    ("form-action", "'self'"),
    ("frame-ancestors", "'self'"),
)
SECURITY_HEADERS = (("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "strict-origin-when-cross-origin"),
                    ("X-Frame-Options", "SAMEORIGIN"))
_SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.S | re.I)
_TAG_RE = re.compile(r"<[a-zA-Z][^>]*>")
_HANDLER_RE = re.compile(r"""\son[a-z]+\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)
_SCRIPT_TYPES = ("", "module", "importmap", "text/javascript", "application/javascript")
_csp = {}   # "key" -> (mtimes of the pages, header value)


def _sha256(text):
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode() + "'"


def inline_hashes(page):
    """(script hashes, event-handler hashes) of one HTML page: each inline script the browser runs (classic, module,
    import map; not JSON-LD), and each on...="" attribute, which CSP allows only with 'unsafe-hashes'."""
    text = Path(page).read_text(encoding="utf-8")
    scripts = set()
    for attrs, body in _SCRIPT_RE.findall(text):
        if re.search(r"\bsrc\s*=", attrs, re.I):
            continue
        m = re.search(r"""\btype\s*=\s*["']?([^"'\s>]*)""", attrs, re.I)
        if (m.group(1).lower() if m else "") in _SCRIPT_TYPES:
            scripts.add(_sha256(body))
    handlers = {_sha256(html.unescape(a or b)) for tag in _TAG_RE.findall(_SCRIPT_RE.sub(lambda m: f"<script{m.group(1)}>", text))
                for a, b in _HANDLER_RE.findall(tag)}
    return scripts, handlers


def csp_header():
    """The Content-Security-Policy value, with the hashes of every inline script in the pages this server sends.
    Rebuilt when a page changes on disk."""
    pages = sorted(p for d in (ROOT / "landing", DEMO, ROOT / "site") for p in d.glob("*.html"))
    stamp = tuple((str(p), p.stat().st_mtime_ns) for p in pages if p.is_file())
    if _csp.get("stamp") != stamp:
        scripts, handlers = set(), set()
        for p in pages:
            try:
                a, b = inline_hashes(p)
            except (OSError, UnicodeDecodeError):
                continue
            scripts |= a
            handlers |= b
        extra = " ".join(sorted(scripts) + (["'unsafe-hashes'"] + sorted(handlers) if handlers else []))
        _csp["value"] = "; ".join(f"{k} {v} {extra}" if k == "script-src" and extra else f"{k} {v}" for k, v in CSP)
        _csp["stamp"] = stamp
    return _csp["value"]


def security_headers():
    """(name, value) pairs for every response."""
    name = "Content-Security-Policy-Report-Only" if os.environ.get("RADAR_CSP_REPORT_ONLY") == "1" else "Content-Security-Policy"
    return SECURITY_HEADERS + ((name, csp_header()),)


# ---------- the deployed commit ----------

_commit = []


def commit():
    """The commit this server runs: RADAR_COMMIT (deploy/deploy.sh bakes it into the image), else what git says of
    this checkout, with "-dirty" when tracked files changed, else "unknown". Read once; never raises. main() reads it
    before the model threads start: on macOS a fork after torch has loaded can crash the child (git got SIGSEGV)."""
    if not _commit:
        c = os.environ.get("RADAR_COMMIT", "").strip()
        if not c or c == "unknown":
            try:
                run = dict(cwd=ROOT, capture_output=True, text=True, timeout=5)
                head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], **run)
                dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], **run)
                c = head.stdout.strip() if head.returncode == 0 else ""
                if c and dirty.returncode == 0 and dirty.stdout.strip():
                    c += "-dirty"
            except Exception:
                c = ""
        _commit.append(c if re.fullmatch(r"[0-9a-f]{4,40}(-dirty)?", c or "") else "unknown")
    return _commit[0]


def static_cache(path):
    p = Path(path).resolve()
    if p.is_relative_to(DEMO / "shared"):
        return "private, no-cache"
    if p.is_relative_to(DEMO):
        return CC_HTML if p.suffix in (".html", ".htm") else CC_PAGE if p.suffix in (".js", ".css") else CC_ASSET
    if p.is_relative_to(ROOT / "landing"):
        return CC_HTML if p.suffix in (".html", ".htm") else CC_ASSET
    return None


def accepts_gzip(headers):
    for part in (headers.get("Accept-Encoding") or "").lower().split(","):
        name, _, q = part.partition(";")
        if name.strip() in ("gzip", "*"):
            return q.strip().replace(" ", "") not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
    return False


def gzipped(path):
    st = os.stat(path)
    k = (path, st.st_mtime_ns, st.st_size)
    gz = _GZ.get(k, _MISS)
    if gz is _MISS:
        raw = Path(path).read_bytes()
        gz = gzip.compress(raw, 9, mtime=0)
        gz = _GZ[k] = gz if len(gz) < len(raw) * 0.9 else None
    return gz


class BadParam(ValueError, KeyError):
    """A request parameter missing or out of range: 400. A ValueError and a KeyError, as _num raised before."""


def _num(qs, name, lo, hi):
    try:
        v = float(qs[name][0])
    except (KeyError, IndexError, TypeError, ValueError):
        raise BadParam(name) from None
    if not (lo <= v <= hi) or math.isnan(v):
        raise BadParam(name)
    return v


def _point_ok(p):
    """A [lat, lon] pair of finite numbers on the globe (POST /route)."""
    return len(p) == 2 and all(math.isfinite(v) for v in p) and -90 <= p[0] <= 90 and -180 <= p[1] <= 180


class Handler(SimpleHTTPRequestHandler):
    server_version = "RadarDengue/0.1"

    # A page opened from disk (file://, Origin "null") may call the API only when the server listens on a loopback
    # address (main() sets this): the local case api/README.md describes, never the public service.
    allow_file = False

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(DEMO), **kw)

    def client(self):
        return client_of(self.headers, self.client_address[0] if self.client_address else "")

    def origin_ok(self, origin):
        if origin in ORIGINS:
            return True
        if origin == "null":
            return self.allow_file
        host = (self.headers.get("Host") or "").lower()
        return bool(host) and urllib.parse.urlsplit(origin.lower()).netloc == host   # a page on this same host

    def cross_site(self):
        """A browser request made by a page we do not know: an Origin header outside origin_ok(), or Sec-Fetch-Site
        "cross-site" without an allowed Origin. Requests with neither header (curl, scripts) pass, and meet the
        per-client limits instead. The demo and the landing page call the API from their own origin."""
        origin, site = self.headers.get("Origin"), (self.headers.get("Sec-Fetch-Site") or "").lower()
        if origin is not None and not self.origin_ok(origin):
            return True
        return site == "cross-site" and origin is None

    # "/" serves the landing page (the folder landing/, also at LANDING; its <base href> keeps its relative URLs on
    # /landing/). The demo is at /demo/, so one server runs both and the demo finds its API on the same origin. Other
    # root paths still map to demo/, as before, except the crawler files in site/ (SITE_FILES). The landing page lived
    # at /prototypes/7-tampa/ until 29 Nov 2026; links to it are redirected (OLD_LANDING).
    LANDING = "/landing/"
    OLD_LANDING = "/prototypes/7-tampa"
    MOUNTS = (("/demo/", DEMO), ("/landing/", ROOT / "landing"))
    SITE = ROOT / "site"
    SITE_FILES = {"/": ROOT / "landing" / "index.html", "/index.html": ROOT / "landing" / "index.html",
                  "/robots.txt": SITE / "robots.txt", "/sitemap.xml": SITE / "sitemap.xml", "/llms.txt": SITE / "llms.txt"}
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".txt": "text/plain; charset=utf-8", ".xml": "application/xml; charset=utf-8"}

    def translate_path(self, path):
        exact = self.SITE_FILES.get(path.split("?", 1)[0].split("#", 1)[0])
        if exact:
            return str(exact)
        for prefix, folder in self.MOUNTS:
            if path.startswith(prefix):
                saved = self.directory
                self.directory = str(folder)
                try:
                    return super().translate_path("/" + path[len(prefix):])   # still drops any ".." parts
                finally:
                    self.directory = saved
        return super().translate_path(path)

    def list_directory(self, path):   # no folder listings (e.g. /demo/shared/): a folder without index.html is 404
        self.send_error(HTTPStatus.NOT_FOUND, "File not found")
        return None

    def log_message(self, fmt, *args):  # path only: the query string can hold a location
        pass

    def send_error(self, code, message=None, explain=None):
        """A missing page gets a short page in Portuguese (site/404.html) instead of Python's English one. API paths
        answer their own JSON errors (send_json) and never come here."""
        page = self.SITE / "404.html"
        if code != 404 or not page.is_file():
            return super().send_error(code, message, explain)
        body = page.read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_request(self, code="-", size="-"):
        path = self.path.split("?", 1)[0]
        if path.startswith(("/scans/", "/tiles/", "/gmap/")):   # a tile address is a place
            return
        log(f"{self.command} {path} {int(code) if str(code).isdigit() else code}")

    def send_header(self, keyword, value):
        if keyword.lower() == "cache-control":
            self._cache_set = True
        elif keyword.lower() == "content-length" and getattr(self, "_gz", None) is not None:
            value = str(len(self._gz))
            super().send_header("Content-Encoding", "gzip")
        super().send_header(keyword, value)

    def parse_request(self):   # per request: a kept-alive connection reuses this handler
        self._static = self._gz = None
        self._started = False
        return super().parse_request()

    def send_response(self, code, message=None):
        self._started = True   # an error after this cannot send another answer (fail)
        if code != 200:
            self._gz = None
            if code != 304:
                self._static = None
        super().send_response(code, message)

    def send_head(self):
        """A static file: its cache policy (static_cache), and the gzipped body when the browser takes it. The rest
        (404, 304 from If-Modified-Since, headers) is the standard handler's; the 301 that adds a "/" is redirect()."""
        path, url = self.translate_path(self.path), urllib.parse.urlsplit(self.path).path
        if ".." in urllib.parse.unquote(url).replace("\\", "/").split("/"):   # e.g. /demo/..%2f..%2fapi/server.py
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        if os.path.isdir(path) and not url.endswith("/"):   # the standard handler's 301, as a path (redirect)
            self.redirect(301, url + "/", urllib.parse.urlsplit(self.path).query)
            return None
        if os.path.isdir(path) and url.endswith("/"):
            path = os.path.join(path, "index.html")   # what the standard handler serves for a folder
        if os.path.isfile(path) and not self.static_ok(path):
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        if os.path.isfile(path):   # not for "file/", a folder without its "/" or a folder listing
            gz_ok = os.path.splitext(path)[1].lower() in GZIP_EXT
            self._static = (static_cache(path), gz_ok)
            if gz_ok and "Range" not in self.headers and accepts_gzip(self.headers):
                try:
                    self._gz = gzipped(path)
                except OSError:
                    pass
        return super().send_head()

    def static_ok(self, path):
        """Whether the static handler may send this file: an extension in STATIC_EXT, or one of SITE_FILES."""
        p = Path(path)
        return p.suffix.lower() in STATIC_EXT or p.resolve() in {f.resolve() for f in self.SITE_FILES.values()}

    def copyfile(self, source, outputfile):
        if getattr(self, "_gz", None) is not None:
            outputfile.write(self._gz)
        else:
            super().copyfile(source, outputfile)

    def static_headers(self):
        cc, gz_ok = getattr(self, "_static", None) or (None, False)
        if cc and not getattr(self, "_cache_set", False):
            self.send_header("Cache-Control", cc)
        if gz_ok:
            self.send_header("Vary", "Accept-Encoding")

    def end_headers(self):
        self.static_headers()
        if not getattr(self, "_cache_set", False):
            self.send_header("Cache-Control", "no-cache")   # demo files: revalidate, so an edit shows on a plain reload
        self._cache_set = False
        headers = getattr(self, "headers", None)   # not there when the request line itself was bad
        origin = headers.get("Origin") if headers else None
        if origin and self.origin_ok(origin):   # only pages we know may read the answers (see ORIGINS)
            self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        for k, v in security_headers():
            self.send_header(k, v)
        super().end_headers()

    def send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        gz = len(body) > 1024 and accepts_gzip(self.headers)   # a finished scan is tens to hundreds of KB
        body = gzip.compress(body, 6) if gz else body
        self.send_response(code)
        if code == 429 and isinstance(obj, dict) and obj.get("retry_s"):
            self.send_header("Retry-After", str(obj["retry_s"]))
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def fail(self, where, ex, upstream_msg):
        """Answer an exception from a request: 502 with upstream_msg when another service failed (UPSTREAM), else 500
        (a bug here). Logs the kind of error and, for a bug, the line it came from; never its message, which may hold
        a query or a point. Nothing is sent when the answer had already started (the client went away mid-answer)."""
        if getattr(self, "_started", False):   # e.g. BrokenPipeError: the answer had begun when the client left
            log(f"{where} failed while answering: {type(ex).__name__}")
            return None
        if isinstance(ex, UPSTREAM):
            log(f"{where} failed: {type(ex).__name__} (another service)")
            return self.send_json(502, dict(status="error", message=upstream_msg))
        tb = traceback.extract_tb(ex.__traceback__)
        at = f" at {Path(tb[-1].filename).name}:{tb[-1].lineno}" if tb else ""
        log(f"{where} failed: {type(ex).__name__}{at}")
        return self.send_json(500, dict(status="error", message="Algo deu errado do nosso lado. Tente de novo em instantes."))

    def redirect(self, code, to, query=""):
        """A redirect within this site. Location is always a path on the same host ("/..."), never an absolute URL
        built from the Host header, so no answer sends a browser to the service's run.app address."""
        if not to.startswith("/") or to.startswith(("//", "/\\")):
            return self.send_error(HTTPStatus.NOT_FOUND, "File not found")
        self.send_response(code)
        self.send_header("Location", to + ("?" + query if query else ""))
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        qs = urllib.parse.parse_qs(u.query)
        if u.path == self.OLD_LANDING or u.path.startswith(self.OLD_LANDING + "/"):
            return self.redirect(302, self.LANDING + u.path[len(self.OLD_LANDING):].lstrip("/"), u.query)
        if u.path + "/" in dict(self.MOUNTS):   # /demo and /landing: the folder, with its "/"
            return self.redirect(301, u.path + "/", u.query)
        gmap = u.path.startswith("/gmap/")
        if (u.path in COSTLY_PATHS or gmap) and self.cross_site():
            return self.send_json(403, dict(status="forbidden", message="Origem não permitida."))
        if u.path in GOOGLE_PATHS or gmap:
            no = take_limit("gmap" if gmap else "search", self.client()[0])
            if no:
                return self.send_json(*no)
        try:
            if u.path == "/scan":
                lat, lon = round_point(_num(qs, "lat", -60, 60), _num(qs, "lon", -180, 180))
                r = _num(qs, "radius", 100, 1000) if "radius" in qs else 500
                if r != int(r) or int(r) not in SCAN_RADII:
                    raise BadParam("radius")
                r, client = int(r), self.client()[0]

                def admit():   # only a new scan gets here: polls and cached answers are never counted
                    if active_jobs() >= SCAN_ACTIVE_MAX:
                        return busy(BUSY_MSG, 60)
                    return take_limit("scan", client)
                return self.send_json(*scan_status(lat, lon, r, fresh=(qs.get("fresh") or [""])[0] == "1", admit=admit))
            if u.path == "/place":
                lat, lon = round_point(_num(qs, "lat", -90, 90), _num(qs, "lon", -180, 180))
                return self.send_json(200, place_name(lat, lon))
            if u.path == "/suggest":
                q = (qs.get("q") or [""])[0].strip()
                if len(q) > QUERY_MAX:
                    raise BadParam("q")
                bias = None
                if "lat" in qs and "lon" in qs:
                    bias = (round(_num(qs, "lat", -35, 6), 1), round(_num(qs, "lon", -75, -34), 1))
                s = (qs.get("s") or [""])[0]
                s = s if re.match(r"^[0-9A-Za-z_-]{8,64}$", s) else None
                return self.send_json(200, dict(results=suggest(q, bias, s) if len(q) >= 3 else []))
            if u.path == "/pick":
                pid, s = (qs.get("id") or [""])[0], (qs.get("s") or [""])[0]
                if not google_key() or not re.match(r"^[0-9A-Za-z_-]{10,300}$", pid):
                    return self.send_json(404, dict(status="none"))
                return self.send_json(200, google_pick(pid, s if re.match(r"^[0-9A-Za-z_-]{8,64}$", s) else None))
            if u.path == "/geocode":
                q = (qs.get("q") or [""])[0].strip()
                if len(q) > QUERY_MAX:
                    raise BadParam("q")
                return self.send_json(200, dict(results=geocode(q) if len(q) >= 3 else []))
            if u.path == "/care":
                lat, lon = round_point(_num(qs, "lat", -35, 6), _num(qs, "lon", -75, -34))
                client = self.client()[0]
                return self.send_json(*care_status(lat, lon, admit=lambda: take_limit("care", client)))
            if u.path == "/health":
                # client: which X-Forwarded-For rule picked the client (client_of), xff: how many entries the header
                # had; never an address. Shows the deployed header shape, e.g. after a change in front of the service.
                xff = [e for e in ",".join(self.headers.get_all("X-Forwarded-For") or []).split(",") if e.strip()]
                return self.send_json(200, dict(ok=True, google=bool(google_key()), client=self.client()[1], xff=len(xff),
                                                detector=detector_status(), commit=commit()))
            if u.path.startswith("/gmap/"):
                return self.send_gmap(u.path[len("/gmap/"):])
            if u.path == "/context":
                lat, lon = round_point(_num(qs, "lat", -35, 6), _num(qs, "lon", -75, -34))
                return self.send_json(200, city_context(lat, lon))
            if u.path == "/address":
                key, sid = (qs.get("key") or [""])[0], (qs.get("id") or [""])[0]
                if not google_key() or not KEY_RE.match(key) or not re.match(r"^[0-9A-Za-z_-]{1,12}$", sid):
                    return self.send_json(404, dict(status="none"))
                a = site_address(key, sid)
                return self.send_json(200, a) if a is not None else self.send_json(404, dict(status="none"))
            if u.path.startswith("/tiles/"):
                return self.send_tile(u.path[len("/tiles/"):])
            if u.path.startswith("/scans/"):
                return self.send_scan_file(urllib.parse.unquote(u.path[len("/scans/"):]))
        except BadParam:
            return self.send_json(400, dict(status="error", message="Parâmetros inválidos."))
        except Exception as ex:   # the path's first part only: a tile or scan address is a place
            return self.fail("/" + u.path.split("/")[1], ex, MAPS_DOWN_MSG)
        return super().do_GET()

    def do_POST(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path != "/route":
            return self.send_json(404, dict(status="error"))
        if self.cross_site():
            return self.send_json(403, dict(status="forbidden", message="Origem não permitida."))
        try:
            n = int(self.headers.get("Content-Length") or "")   # missing: ValueError, as for a bad number
            if not 0 < n <= 200_000:
                raise ValueError("length")
        except ValueError:
            return self.send_json(400, dict(status="error", message="Pedido de rota inválido."))
        try:
            body = json.loads(self.rfile.read(n))
            start = [round(float(v), 6) for v in body["start"]][:2]
            stops = [[round(float(p[0]), 6), round(float(p[1]), 6)] for p in body["stops"]][:400]
            if not all(_point_ok(p) for p in [start] + stops):
                raise ValueError("point")
        except Exception:
            return self.send_json(400, dict(status="error", message="Pedido de rota inválido."))
        if not route_known(start, stops):   # only a route not cached yet asks OSRM
            no = take_limit("route", self.client()[0])
            if no:
                return self.send_json(*no)
        try:
            return self.send_json(200, route_cached(start, stops))
        except Exception as ex:
            return self.fail("/route", ex, "O serviço de rotas não respondeu. Tente de novo em instantes.")

    def send_gmap(self, rest):
        """A Google map tile (road map, or the street names alone for over the aerial image), passed through with
        the key kept here. Not stored: the browser keeps it for as long as Google's own header says."""
        m = GMAP_RE.match(rest)
        if not m or not google_key():
            return self.send_json(404, dict(status="none"))
        kind, z, x, y = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
        try:
            data, ctype, _ = gmap_fetch(f"/v1/2dtiles/{z}/{x}/{y}?session={gmap_session(kind)}&key={google_key()}")
        except UPSTREAM as ex:   # the URL holds the key: only the kind of failure is logged
            log("map tile failed: " + type(ex).__name__)
            return self.send_json(502, dict(status="error", message=MAPS_DOWN_MSG))
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        # "private": the browser may keep it, a shared cache (Firebase Hosting's CDN, in front of the service) may not
        self.send_header("Cache-Control", "private, max-age=3600")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_tile(self, rest):
        """A detail tile of a municipal orthophoto (zoom 20), cut from the chunks the scan cached. The page
        asks for these only inside a finished scan's square, when someone zooms in."""
        m = TILE_RE.match(rest)
        if not m or m.group(1) not in scanner.ORTHO:
            return self.send_json(404, dict(status="error"))
        src, z, x, y = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))
        n = 2 ** z
        lat, lon = scanner.global_ll((x + 0.5) * 256, (y + 0.5) * 256, z)
        s_, w_, n_, e_ = scanner.ORTHO[src]["bbox"]
        if not (0 <= x < n and 0 <= y < n and s_ <= lat <= n_ and w_ <= lon <= e_):
            return self.send_json(404, dict(status="error"))
        # zoom 20 is the pixel grid of the chunks a zoom-19 scan cached: cut from them, no request to the city.
        # A chunk no scan cached is a 404 (the page then shows aerial.jpg under the gap), never a fetch.
        tile = scanner.ortho_cut(src, z - 1, x * 256, y * 256, 256, 256, fetch=False)
        if tile is None:
            return self.send_json(404, dict(status="error"))
        data = cv2.imencode(".jpg", tile, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Cache-Control", "private, max-age=86400")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_scan_file(self, rest):
        key, _, f = rest.partition("/")
        if not KEY_RE.match(key) or not FILE_RE.match(f):
            return self.send_json(404, dict(status="error"))
        p = CACHE / key / f
        if f == "aerial-2k.jpg":   # missing (a scan cached before it existed) or older than a rewritten aerial.jpg
            big = p.with_name("aerial.jpg")
            try:
                if big.is_file() and (not p.is_file() or p.stat().st_mtime < big.stat().st_mtime):
                    write_aerial_small(p.parent)
            except OSError:
                pass
        if not p.is_file():
            return self.send_json(404, dict(status="error"))
        data = p.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "image/png" if f.endswith(".png") else "image/jpeg")
        # "private": Esri pixels stay out of shared caches (Firebase Hosting's CDN), and a fresh scan shows at once
        self.send_header("Cache-Control", "private, max-age=86400")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def _warm_pysheds():
    try:
        import pysheds.grid  # noqa: F401
        log("pysheds loaded")
    except Exception as ex:
        log(f"pysheds not loaded ({type(ex).__name__})")


# Where a scan's pool and water-tank detection runs, for /health and the start-up log: "modal" (RADAR_MODAL_APP set:
# a Modal GPU, with this process as the fallback), "rf-detr" (the trained detectors are loaded here), "loading"
# (the start-up warm-up is loading them), "colour-fallback" (they could not be loaded: scans use the colour rule),
# "not-loaded" (no warm-up ran; the first scan loads them). Read from state that exists; never loads a model.
_detector_here = ["not-loaded"]


def detector_here():
    if scanner._DETECTOR is not None:
        return "rf-detr"
    weights = all((r / "checkpoint_best_total.pth").exists() for r in scanner.DETECTOR_RUNS)
    if _detector_here[0] == "not-loaded" and not weights:
        return "colour-fallback"   # no weights (scanner/detector/get_weights.sh): a load could only fail
    return _detector_here[0]


def detector_status():
    return "modal" if scanner.MODAL_APP else detector_here()


def _detector_log():
    here = detector_here()
    log(f"detector: modal (here as fallback: {here})" if scanner.MODAL_APP else f"detector: {here}")


def _warm_detector():
    try:
        scanner.detector_model()
        _detector_here[0] = "rf-detr"
    except (Exception, SystemExit) as ex:   # infer.load_run exits on a missing file
        _detector_here[0] = "colour-fallback"
        log(f"detector models not loaded ({type(ex).__name__})")
    _detector_log()


def warm_models():
    """Load the detector models and pysheds at start-up, each in its own thread, so a scan seldom waits for them.

    Importing pysheds compiles or loads its numba functions (about 60 s cold, about 2 s from the cache the
    Docker image ships). The detector load (import torch, import rfdetr, build both models) takes about 30 s on a
    cold Cloud Run instance. Neither holds SCAN_LOCK: a scan asked for meanwhile starts at once (mosaic, OSM,
    registers, area context) and only blocks in scan.run_detector(), on detector_model()'s own lock, if the
    models are still loading when its mosaic is ready.
    """
    _detector_here[0] = "loading"
    _detector_log()
    for target in (_warm_pysheds, _warm_detector):
        threading.Thread(target=target, daemon=True).start()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT") or 8765))   # Cloud Run sets PORT
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    # A map view asks for 20 to 40 tiles at once (map tiles pass through here); the default backlog of 5
    # refused some of them.
    ThreadingHTTPServer.request_queue_size = 128
    Handler.allow_file = a.host in ("127.0.0.1", "localhost", "::1")
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    log(f"commit {commit()}")
    warm_models()
    log(f"Radar Dengue demo on http://localhost:{a.port}/")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

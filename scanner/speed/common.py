"""Shared paths, test locations and helpers for the scan speed study (scanner/speed/README.md).

Every location is a documented public test point (scanner/README.md, scanner/eval/*/README.md,
api/build_example.py, research/satellite/low-ground-dsm/compare.py). Never add a location a user shared.
"""
import importlib
import json
import math
import os
import resource
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent          # scanner/speed
SCANNER = HERE.parent                           # scanner
REPO = SCANNER.parent
OUT = HERE / "out"
MOSAICS = OUT / "mosaics"
REF = OUT / "ref"
BENCH = OUT / "bench"
ACC = OUT / "accuracy"
SCANS = OUT / "scans"

# Esri tiles and business-register extracts live in the main checkout's cache (never committed). Reading them
# is fine; the harness never fetches more than a few missing tiles for one point.
# A git worktree under .claude/worktrees/<name> shares the main checkout's caches.
_REPO = SCANNER.parent
MAIN_REPO = _REPO.parents[2] if _REPO.parent.name == "worktrees" and _REPO.parents[1].name == ".claude" else _REPO
MAIN_CACHE = MAIN_REPO / "scanner" / "cache"
UFMG_DATA = MAIN_REPO / "scanner" / "detector" / "data"
DETECTOR_RUNS = [SCANNER / "detector" / "runs" / "pools028", SCANNER / "detector" / "runs" / "tanks028"]
CLASSES = ["pool", "water_tank"]
RADIUS = 500
Z = 19

sys.path.insert(0, str(SCANNER))
sys.path.insert(0, str(HERE))
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")

# name: (lat, lon, where documented, what it is). Documented public points only, chosen for variety. Coverage of
# the radius-500 zoom-19 mosaic in the main tile cache (checked 26 Nov 2026, scanner/speed/README.md):
# the first four are complete; jdeuropa_sp (182/256) and vilaolimpia_sp (239/272) are partial and stay partial (more
# than ~20 tiles missing, so nothing is fetched): their missing tiles are black, which exercises the detector's
# black-window skip. Rejected for lack of cached tiles (0 of ~250 cached): the other eval windows in
# scanner/eval/{rio,sp,df,recife}/README.md (Rocinha, Barra, Copacabana, Paraisopolis, Itaim Paulista, Republica,
# Sol Nascente, Lago Sul, Asa Sul, Brasilia Teimosa, Casa Forte, Boa Viagem), Jardim Helena and Tijuca
# (research/satellite/low-ground-dsm/compare.py); Paulista (compare.py) under half cached.
LOCATIONS = {
    "vendanova_bh": (-19.8165, -43.9555, "scanner/README.md; api/build_example.py (bundled example)",
                     "dense low-rise periphery with many small pools and tanks"),
    "pampulha_bh": (-19.852, -43.985, "scanner/README.md; eval bh `pamp` window (-19.85488, -43.98514)",
                    "high-income houses with pools, lagoon edge"),
    "iraja_rio": (-22.8368, -43.3242, "scanner/README.md; scanner/eval/rio/README.md",
                  "low-rise North Zone houses, low-sun imagery"),
    "itaquera_sp": (-23.5400, -46.4560, "scanner/README.md", "low-rise east-zone periphery"),
    "jdeuropa_sp": (-23.5790, -46.6775, "scanner/eval/sp/README.md",
                    "high-income houses with pools, Itaim towers at one corner; 29% of tiles missing (black)"),
    "vilaolimpia_sp": (-23.5945, -46.6890, "research/satellite/low-ground-dsm/compare.py",
                       "high-rise on the Pinheiros floodplain; 12% of tiles missing (black)"),
}

def mpp_at(lat, z=Z):
    return 156543.03392 * math.cos(math.radians(lat)) / 2 ** z


def use_main_cache():
    """Point scan.py (and places.py) at the main checkout's caches. Returns the scan module."""
    import scan
    scan.CACHE = MAIN_CACHE
    try:
        import places
        places.CACHE = MAIN_CACHE / "places"
    except Exception:
        pass
    return scan


def mosaic_tiles(lat, lon, r=RADIUS, z=Z):
    """The (x, y) tiles scan.mosaic() reads for this point (same arithmetic)."""
    import scan
    s, w, n, e = scan.bbox(lat, lon, r + 40)
    gx0, gy0 = scan.global_px(n, w, z)
    gx1, gy1 = scan.global_px(s, e, z)
    tx0, ty0, tx1, ty1 = int(gx0 // 256), int(gy0 // 256), int(gx1 // 256), int(gy1 // 256)
    return [(x, y) for x in range(tx0, tx1 + 1) for y in range(ty0, ty1 + 1)]


def load_mosaic(name, folder=None):
    d = np.load(Path(folder or MOSAICS) / f"{name}.npz")
    return dict(im=d["im"], ox=int(d["ox"]), oy=int(d["oy"]), z=int(d["z"]), mpp=float(d["mpp"]),
                lat=float(d["lat"]), lon=float(d["lon"]), radius=float(d["radius"]))


def saved_locations(folder=None):
    return sorted(p.stem for p in Path(folder or MOSAICS).glob("*.npz"))


def load_variant(name, **kw):
    """variants/<name>.py make(**kw) -> object with detect(im, ox, oy, z, mpp, center=None, radius=None)."""
    mod = importlib.import_module(f"variants.{name}")
    return mod.make(**kw)


def free_variant(v):
    if hasattr(v, "close"):
        try:
            v.close()
        except Exception:
            pass
    import gc
    gc.collect()
    try:
        import torch
        if torch.backends.mps.is_available():
            torch.mps.empty_cache()
    except Exception:
        pass


def peak_rss_mb():
    """Peak resident set size of this process (macOS ru_maxrss is in bytes)."""
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1 if sys.platform != "darwin" else 1024 * 1024) / (1024 if sys.platform != "darwin" else 1), 1)


def mps_mem_mb():
    try:
        import torch
        if torch.backends.mps.is_available():
            return dict(driver=round(torch.mps.driver_allocated_memory() / 2 ** 20, 1),
                        current=round(torch.mps.current_allocated_memory() / 2 ** 20, 1))
    except Exception:
        pass
    return None


def mps_sync():
    try:
        import torch
        if torch.backends.mps.is_available():
            torch.mps.synchronize()
    except Exception:
        pass


def dump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=float))


def parse_variant(spec):
    """'name' or 'name:key=value,key=value' (values read as JSON when they parse, else strings) -> (name, kw)."""
    name, _, rest = spec.partition(":")
    kw = {}
    for part in filter(None, rest.split(",")):
        k, _, v = part.partition("=")
        try:
            kw[k] = json.loads(v)
        except ValueError:
            kw[k] = v
    return name, kw


def make_variant(spec):
    name, kw = parse_variant(spec)
    return load_variant(name, **kw)


def window_stats(im, tile=512, overlap=128):
    """Windows the baseline detector runs on this mosaic (per model) and how many it skips as all black."""
    def starts(n, t, step):
        if n <= t:
            return [0]
        s = list(range(0, n - t + 1, step))
        if s[-1] != n - t:
            s.append(n - t)
        return s
    H, W = im.shape[:2]
    ov = min(overlap, tile // 2)
    coords = [(x0, y0) for y0 in starts(H, tile, tile - ov) for x0 in starts(W, tile, tile - ov)]
    black = sum(1 for x0, y0 in coords if im[y0:y0 + tile, x0:x0 + tile].max() == 0)
    return dict(windows=len(coords), black=black, run=len(coords) - black)

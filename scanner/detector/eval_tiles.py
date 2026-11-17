"""Compare trained-detector hits with the eval set's per-tile counts (scanner/eval/, read-only).

For each city and neighbourhood of the eval set, rebuild the 250 m zoom-19 window the eval set used, from
files already on disk (never fetches), run infer.Detector on it, and count hits inside each labelled 30 m
tile. Compares the count with the tile's n_water_tanks (and n_pools), on tiles with image_ok == yes.

The eval labels are silver labels (a model labelled crops, mostly low confidence), so this measures agreement
with those labels, not accuracy.

    .venv/bin/python -I scanner/detector/eval_tiles.py --check            # mosaics only, no model
    .venv/bin/python -I scanner/detector/eval_tiles.py --weights scanner/detector/runs/tanks028 \
        [--weights scanner/detector/runs/pools028] [--threshold 0.4] [--cities rio,sp] [--draw]

Baseline: the colour detector's candidates (scan.detect, candidates.csv, passes_filter) counted per tile the
same way (det_kind pool -> pool, tank -> water_tank). And for each candidate, whether a trained-detector hit lies
within 3 m, by the candidate's label: does the detector confirm real pools and reject tarps, roofs, shadows.

Writes scanner/detector/out/eval/<run names>/{tiles.csv, candidates.csv, summary.json, <city>_<nb>.jpg}
(gitignored).
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # import from scanner/eval without writing into it

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent / "eval"
sys.path.insert(0, str(HERE))  # -I drops the script's own folder
sys.path.insert(0, str(HERE.parent))
sys.path.append(str(EVAL))
import scan  # noqa: E402
import common  # noqa: E402  (window, esri_cached_mosaic)

R_M, Z = 250, 19

# Window centres, copied from each city's build.py (bh: images/windows.csv).
CENTRES = {
    "df": {"solnascente": (-15.8225, -48.1340), "ceilandia": (-15.8000, -48.1120),
           "lagosul": (-15.8600, -47.8650), "asasul": (-15.8115, -47.8985)},
    "recife": {"brasiliateimosa": (-8.0866, -34.8818), "iputinga": (-8.0380, -34.9330),
               "casaforte": (-8.0345, -34.9170), "boaviagem": (-8.1185, -34.8960)},
    "sp": {"paraisopolis": (-23.6145, -46.7275), "itaimpaulista": (-23.5005, -46.3995),
           "jdeuropa": (-23.5790, -46.6775), "republica": (-23.5440, -46.6420)},
    "rio": {"rocinha": (-22.9880, -43.2480), "iraja": (-22.8368, -43.3242),
            "barra": (-23.0095, -43.3115), "copacabana": (-22.9690, -43.1860)},
}


def bh_centres():
    with open(EVAL / "bh/images/windows.csv") as f:
        return {r["slug"]: (float(r["lat"]), float(r["lon"])) for r in csv.DictReader(f)}


def load_mosaic(city, nb, win):
    """BGR image on the window's pixel grid, and the share of non-black pixels."""
    img = EVAL / city / "images"
    if city in ("df", "recife", "sp"):
        p = img / (f"{nb}_mosaic.jpg" if city == "sp" else f"mosaic_{nb}.jpg")
        im = cv2.imread(str(p), cv2.IMREAD_COLOR)
        if im is None:
            sys.exit(f"missing {p}")
        if im.shape[:2] != (win["h"], win["w"]):
            sys.exit(f"{p}: {im.shape[1]}x{im.shape[0]} != window {win['w']}x{win['h']}")
    elif city == "rio":  # chunks cached by rio/build.py fetch()
        im = np.zeros((win["h"], win["w"], 3), np.uint8)
        for py in range(0, win["h"], 1024):
            for px in range(0, win["w"], 1024):
                cw, ch = min(1024, win["w"] - px), min(1024, win["h"] - py)
                p = img / "cache" / f"mosaico2024_{Z}_{win['ox'] + px}_{win['oy'] + py}_{cw}x{ch}.jpg"
                t = cv2.imread(str(p), cv2.IMREAD_COLOR)
                if t is not None:
                    im[py:py + ch, px:px + cw] = t[:ch, :cw]
    elif city == "bh":
        im, _ = common.esri_cached_mosaic(win)
    else:
        sys.exit(f"unknown city {city}")
    return im, float((im.max(axis=2) > 0).mean())


def read_tiles(city, name="tiles.csv"):
    with open(EVAL / city / name) as f:
        return list(csv.DictReader(f))


MATCH_M = 3.0  # a detector hit within this many metres of a colour-detector candidate confirms it


def pearson(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return None
    return round(float(np.corrcoef(a, b)[0, 1]), 3)


def spearman(a, b):
    from scipy.stats import rankdata  # average ranks for ties (counts are mostly 0)
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return None
    return pearson(rankdata(a), rankdata(b))


def agreement(rows, lab, det):
    y = [int(r[lab]) for r in rows]
    d = [r[det] for r in rows]
    tp = sum(1 for a, b in zip(y, d) if a > 0 and b > 0)
    fp = sum(1 for a, b in zip(y, d) if a == 0 and b > 0)
    fn = sum(1 for a, b in zip(y, d) if a > 0 and b == 0)
    return dict(tiles=len(rows), labelled=sum(y), detected=sum(d),
                mae=round(float(np.mean([abs(a - b) for a, b in zip(y, d)])), 2) if rows else None,
                pearson=pearson(y, d), spearman=spearman(y, d),
                tiles_with_label=tp + fn, tiles_with_hit=tp + fp,
                presence_recall=round(tp / (tp + fn), 3) if tp + fn else None,
                presence_precision=round(tp / (tp + fp), 3) if tp + fp else None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--weights", action="append", default=[])
    ap.add_argument("--threshold", type=float, default=0.4)
    ap.add_argument("--cities", default="bh,df,recife,rio,sp")
    ap.add_argument("--check", action="store_true", help="only rebuild the mosaics and map the tiles")
    ap.add_argument("--draw", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    if not a.check and not a.weights:
        ap.error("--weights is required unless --check")

    det = None
    if not a.check:
        from infer import Detector
        det = Detector(a.weights, threshold=a.threshold)
    name = "+".join(Path(w).name for w in a.weights) or "check"
    out = Path(a.out) if a.out else HERE / "out" / "eval" / name
    out.mkdir(parents=True, exist_ok=True)

    rows, crows = [], []
    for city in a.cities.split(","):
        centres = bh_centres() if city == "bh" else CENTRES[city]
        tiles = read_tiles(city)
        cands = read_tiles(city, "candidates.csv")
        for nb, (lat, lon) in centres.items():
            mine = [t for t in tiles if t["neighbourhood"] == nb]
            if not mine:
                continue
            win = common.window(lat, lon, R_M, Z)
            im, cov = load_mosaic(city, nb, win)
            hits = det.detect(im, win["ox"], win["oy"], Z, win["mpp"]) if det else []
            vis = im.copy() if a.draw else None
            outside = 0
            # colour-detector candidates (scan.detect) in window pixels: the baseline, and labels to confirm
            cc = []
            for c in cands:
                if c["neighbourhood"] != nb:
                    continue
                gx, gy = scan.global_px(float(c["lat"]), float(c["lon"]), Z)
                cc.append((c, gx - win["ox"], gy - win["oy"]))
            r_px = MATCH_M / win["mpp"]
            for c, x, y in cc:
                near = [h for h in hits if math.hypot(h["px"] - x, h["py"] - y) <= r_px]
                crows.append(dict(id=c["id"], city=city, neighbourhood=nb, det_kind=c["det_kind"],
                                  passes_filter=c["passes_filter"], label=c["label"],
                                  confidence=c["confidence"],
                                  hit_pool=int(any(h["kind"] == "pool" for h in near)),
                                  hit_water_tank=int(any(h["kind"] == "water_tank" for h in near))))
            for t in mine:
                gx, gy = scan.global_px(float(t["lat"]), float(t["lon"]), Z)
                cx, cy = gx - win["ox"], gy - win["oy"]
                half = float(t["size_m"]) / 2 / win["mpp"]
                if not (half <= cx <= win["w"] - half and half <= cy <= win["h"] - half):
                    outside += 1
                inside = [h for h in hits if abs(h["px"] - cx) <= half and abs(h["py"] - cy) <= half]
                base = [c for c, x, y in cc if c["passes_filter"] == "True"
                        and abs(x - cx) <= half and abs(y - cy) <= half]
                r = dict(id=t["id"], city=city, neighbourhood=nb, image_ok=t["image_ok"],
                         confidence=t["confidence"], n_water_tanks=int(t["n_water_tanks"] or 0),
                         n_pools=int(t["n_pools"] or 0),
                         det_water_tank=sum(h["kind"] == "water_tank" for h in inside),
                         det_pool=sum(h["kind"] == "pool" for h in inside),
                         max_score=max((h["score"] for h in inside), default=0.0),
                         base_water_tank=sum(c["det_kind"] == "tank" for c in base),
                         base_pool=sum(c["det_kind"] == "pool" for c in base))
                rows.append(r)
                if vis is not None:
                    p0, p1 = (int(cx - half), int(cy - half)), (int(cx + half), int(cy + half))
                    cv2.rectangle(vis, p0, p1, (255, 255, 255), 1)
                    cv2.putText(vis, f"{r['n_water_tanks']}/{r['det_water_tank']}", (p0[0] + 2, p0[1] + 12),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
            print(f"{city}/{nb}: {win['w']}x{win['h']} px, {win['mpp']:.3f} m/px, coverage {cov:.2f}, "
                  f"{len(mine)} tiles ({outside} off the window), {len(hits)} hits")
            if vis is not None:
                from infer import draw
                draw(vis, hits, out / f"{city}_{nb}.jpg", win["mpp"])

    with open(out / "tiles.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(out / "candidates.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(crows[0]))
        w.writeheader()
        w.writerows(crows)
    ok = [r for r in rows if r["image_ok"] == "yes"]
    summary = dict(weights=[Path(w).name for w in a.weights], threshold=a.threshold,
                   note="Agreement with silver labels (model-labelled, mostly low confidence), not accuracy.",
                   water_tank={}, pool={}, baseline_water_tank={}, baseline_pool={}, candidates={})
    for key, lab, d in (("water_tank", "n_water_tanks", "det_water_tank"), ("pool", "n_pools", "det_pool"),
                        ("baseline_water_tank", "n_water_tanks", "base_water_tank"),
                        ("baseline_pool", "n_pools", "base_pool")):
        for city in sorted({r["city"] for r in ok}) + ["all"]:
            sub = ok if city == "all" else [r for r in ok if r["city"] == city]
            summary[key][city] = agreement(sub, lab, d)
    # Of the colour-detector candidates, by their label: share a detector hit confirms (within MATCH_M)
    for city in sorted({r["city"] for r in crows}) + ["all"]:
        sub = crows if city == "all" else [r for r in crows if r["city"] == city]
        summary["candidates"][city] = {
            lab: dict(n=len(g), hit_pool=sum(r["hit_pool"] for r in g),
                      hit_water_tank=sum(r["hit_water_tank"] for r in g))
            for lab in sorted({r["label"] for r in sub}) for g in [[r for r in sub if r["label"] == lab]]}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"{'kind':19} {'city':7} {'tiles':>5} {'label':>5} {'det':>5} {'MAE':>5} {'rho':>6} "
          f"{'P(pres)':>7} {'R(pres)':>7}")
    for kind in ("water_tank", "baseline_water_tank", "pool", "baseline_pool"):
        for city, s in summary[kind].items():
            print(f"{kind:19} {city:7} {s['tiles']:5} {s['labelled']:5} {s['detected']:5} {s['mae']!s:>5} "
                  f"{s['spearman']!s:>6} {s['presence_precision']!s:>7} {s['presence_recall']!s:>7}")
    print("colour-detector candidates confirmed by a detector hit (label: n, pool hits, tank hits), all cities:")
    for lab, g in summary["candidates"].get("all", {}).items():
        print(f"  {lab:13} {g['n']:4} {g['hit_pool']:4} {g['hit_water_tank']:4}")
    print(f"written to {out}")


if __name__ == "__main__":
    main()

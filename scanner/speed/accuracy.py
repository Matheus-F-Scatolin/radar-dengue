"""Accuracy of a detector variant: agreement with the baseline on the saved mosaics, and the UFMG test split.

Run (repo root):
    .venv/bin/python -I scanner/speed/accuracy.py --variant NAME[:key=value,...] [--make-ref] [--skip-ufmg]
        [--locs ...]

(a) Agreement. The baseline's hits on each saved mosaic are stored once in out/ref/<loc>.json (made on first use,
    or again with --make-ref). Hits within the scan radius are compared per class: variant hits in descending
    score each take the nearest unmatched baseline hit of the same class within 3 m. recall_vs_base = matched /
    baseline hits, precision_vs_base = matched / variant hits, count_delta = variant - baseline, mean_abs_score_diff
    over matched pairs. Also given for the whole mosaic.
(b) UFMG test split (pools028 and tanks028 test, 512 px tiles at 0.28 m/px). Each tile goes to detect() as a mosaic
    (z=19, ox=oy=0, mpp=0.28); hits of the dataset's class become boxes again from px, py, w_m, h_m (px + 0.5,
    since infer.py truncates the centre). Precision and recall at IoU 0.5 over everything returned (the variant's
    threshold, 0.4 for the baseline) and AP50 (all-point interpolation) over the returned scores, per class.

Writes out/accuracy/<variant>.json. "Safe" (README): per class recall and precision vs the baseline >= 0.97 on the
mosaics, and UFMG precision and recall within 0.01 of the baseline's.
"""
import argparse
import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402

MATCH_M = 3.0
UFMG_SETS = {"pool": "pools028", "water_tank": "tanks028"}
UFMG_MPP = 0.28


def detect_on(v, m):
    return v.detect(m["im"], m["ox"], m["oy"], m["z"], m["mpp"], center=(m["lat"], m["lon"]), radius=m["radius"])


def make_refs(locs, force=False):
    todo = [n for n in locs if force or not (common.REF / f"{n}.json").exists()]
    if not todo:
        return
    print(f"baseline reference for {todo}", flush=True)
    v = common.make_variant("baseline")
    for n in todo:
        m = common.load_mosaic(n)
        common.mps_sync()
        t0 = time.perf_counter()
        hits = detect_on(v, m)
        common.mps_sync()
        common.dump(common.REF / f"{n}.json", dict(loc=n, made=dt.datetime.now().isoformat(timespec="seconds"),
                                                   seconds=round(time.perf_counter() - t0, 2),
                                                   windows=common.window_stats(m["im"]), hits=hits))
        print(f"  {n}: {len(hits)} hits", flush=True)
    common.free_variant(v)


def _xy_m(hits, lat0, lon0):
    if not hits:
        return np.zeros((0, 2))
    la = np.array([h["lat"] for h in hits])
    lo = np.array([h["lon"] for h in hits])
    return np.stack([(lo - lon0) * 111320 * math.cos(math.radians(lat0)), (la - lat0) * 110574], 1)


def agree(ref, var, lat, lon, radius=None):
    """Per-class agreement of var hits with ref hits (both lists of hit dicts)."""
    out = {}
    for c in common.CLASSES:
        R = [h for h in ref if h["kind"] == c]
        V = [h for h in var if h["kind"] == c]
        if radius is not None:
            dR = np.hypot(*_xy_m(R, lat, lon).T) if R else np.zeros(0)
            dV = np.hypot(*_xy_m(V, lat, lon).T) if V else np.zeros(0)
            Rin = [h for h, d in zip(R, dR) if d <= radius]
            Vin = [h for h, d in zip(V, dV) if d <= radius]
            # A pair straddling the circle still counts: match against hits just outside it too.
            Rpool = [h for h, d in zip(R, dR) if d <= radius + MATCH_M]
        else:
            Rin, Vin, Rpool = R, V, R
        pr, pv = _xy_m(Rpool, lat, lon), _xy_m(Vin, lat, lon)
        used = np.zeros(len(Rpool), bool)
        pairs = []
        for i in sorted(range(len(Vin)), key=lambda i: -Vin[i]["score"]):
            if not len(Rpool):
                break
            d = np.hypot(*(pr - pv[i]).T)
            d[used] = np.inf
            j = int(np.argmin(d))
            if d[j] <= MATCH_M:
                used[j] = True
                pairs.append((i, j, float(d[j])))
        rin_ids = {id(h) for h in Rin}
        matched_ref_in = sum(1 for _, j, _ in pairs if id(Rpool[j]) in rin_ids)
        nR, nV = len(Rin), len(Vin)
        out[c] = dict(base=nR, variant=nV, matched=len(pairs), matched_base=matched_ref_in, count_delta=nV - nR,
                      recall_vs_base=round(matched_ref_in / nR, 4) if nR else None,
                      precision_vs_base=round(len(pairs) / nV, 4) if nV else None,
                      mean_abs_score_diff=round(float(np.mean([abs(Vin[i]["score"] - Rpool[j]["score"])
                                                               for i, j, _ in pairs])), 4) if pairs else None,
                      mean_dist_m=round(float(np.mean([d for _, _, d in pairs])), 3) if pairs else None)
    return out


def pooled(per_loc):
    tot = {}
    for c in common.CLASSES:
        s = {k: sum(per_loc[n][c][k] for n in per_loc) for k in ("base", "variant", "matched", "matched_base")}
        tot[c] = dict(s, recall_vs_base=round(s["matched_base"] / s["base"], 4) if s["base"] else None,
                      precision_vs_base=round(s["matched"] / s["variant"], 4) if s["variant"] else None,
                      count_delta=s["variant"] - s["base"])
    return tot


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def ap_all_points(tp, scores, n_gt):
    if n_gt == 0 or not len(scores):
        return 0.0
    o = np.argsort(-np.asarray(scores), kind="stable")
    tp = np.asarray(tp, float)[o]
    ctp, cfp = np.cumsum(tp), np.cumsum(1 - tp)
    rec, prec = ctp / n_gt, ctp / np.maximum(ctp + cfp, 1e-9)
    mrec = np.concatenate([[0], rec, [rec[-1]]])
    mpre = np.concatenate([[1], prec, [0]])
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    idx = np.where(mrec[1:] != mrec[:-1])[0]
    return float(np.sum((mrec[idx + 1] - mrec[idx]) * mpre[idx + 1]))


def ufmg(v, limit=None):
    res = {}
    for c, ds in UFMG_SETS.items():
        d = common.UFMG_DATA / ds / "test"
        coco = json.loads((d / "_annotations.coco.json").read_text())
        cat = {k["id"]: k["name"] for k in coco["categories"]}
        gts = {}
        for a in coco["annotations"]:
            if cat[a["category_id"]] == c:
                x, y, w, h = a["bbox"]
                gts.setdefault(a["image_id"], []).append([x, y, x + w, y + h])
        tps, scores, n_gt, n_pred, secs = [], [], 0, 0, 0.0
        images = coco["images"][:limit] if limit else coco["images"]
        for img in images:
            im = cv2.imread(str(d / img["file_name"]))
            common.mps_sync()
            t0 = time.perf_counter()
            hits = v.detect(im, 0, 0, 19, UFMG_MPP, center=None, radius=None)
            common.mps_sync()
            secs += time.perf_counter() - t0
            preds = []
            for h in hits:
                if h["kind"] != c:
                    continue
                cx, cy = h["px"] + 0.5, h["py"] + 0.5
                w, hh = h["w_m"] / UFMG_MPP, h["h_m"] / UFMG_MPP
                preds.append(([cx - w / 2, cy - hh / 2, cx + w / 2, cy + hh / 2], h["score"]))
            g = gts.get(img["id"], [])
            n_gt += len(g)
            n_pred += len(preds)
            used = [False] * len(g)
            for box, s in sorted(preds, key=lambda p: -p[1]):
                best, bj = 0.5, -1
                for j, gb in enumerate(g):
                    if not used[j]:
                        u = iou(box, gb)
                        if u >= best:
                            best, bj = u, j
                if bj >= 0:
                    used[bj] = True
                tps.append(1 if bj >= 0 else 0)
                scores.append(s)
        tp = int(sum(tps))
        res[c] = dict(dataset=f"{ds}/test", images=len(images), gt=n_gt, pred=n_pred, tp=tp,
                      precision=round(tp / n_pred, 4) if n_pred else None, recall=round(tp / n_gt, 4) if n_gt else None,
                      ap50=round(ap_all_points(tps, scores, n_gt), 4), seconds=round(secs, 2),
                      ms_per_tile=round(1000 * secs / max(len(images), 1), 1))
        print(f"  UFMG {c}: {res[c]}", flush=True)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--make-ref", action="store_true", help="recompute the baseline reference hits")
    ap.add_argument("--skip-ufmg", action="store_true")
    ap.add_argument("--skip-agreement", action="store_true")
    ap.add_argument("--ufmg-limit", type=int, default=None, help="only the first N tiles per class (quick check)")
    ap.add_argument("--locs", nargs="*", default=None)
    ap.add_argument("--out", default=None, help="output JSON (default out/accuracy/<variant>.json)")
    a = ap.parse_args()
    locs = a.locs or common.saved_locations()
    if not a.skip_agreement:
        make_refs(locs, a.make_ref)
    rec = dict(variant=a.variant, made=dt.datetime.now().isoformat(timespec="seconds"), match_m=MATCH_M)
    t0 = time.perf_counter()
    v = common.make_variant(a.variant)
    rec["load_seconds"] = round(time.perf_counter() - t0, 2)
    if not a.skip_agreement:
        per_in, per_all, secs = {}, {}, {}
        for n in locs:
            ref = json.loads((common.REF / f"{n}.json").read_text())
            m = common.load_mosaic(n)
            common.mps_sync()
            t1 = time.perf_counter()
            hits = detect_on(v, m)
            common.mps_sync()
            secs[n] = round(time.perf_counter() - t1, 2)
            per_in[n] = agree(ref["hits"], hits, m["lat"], m["lon"], m["radius"])
            per_all[n] = agree(ref["hits"], hits, m["lat"], m["lon"], None)
            print(f"  {n}: {secs[n]} s " + "; ".join(
                f"{c} base {per_in[n][c]['base']} var {per_in[n][c]['variant']} R {per_in[n][c]['recall_vs_base']} "
                f"P {per_in[n][c]['precision_vs_base']}" for c in common.CLASSES), flush=True)
        rec["agreement_in_radius"] = dict(per_loc=per_in, pooled=pooled(per_in))
        rec["agreement_whole_mosaic"] = dict(per_loc=per_all, pooled=pooled(per_all))
        rec["seconds_per_loc_single_run"] = secs
        print(f"  pooled in radius: {rec['agreement_in_radius']['pooled']}", flush=True)
    if not a.skip_ufmg:
        rec["ufmg_test"] = ufmg(v, a.ufmg_limit)
        base_p = common.ACC / "baseline.json"
        if base_p.exists() and a.variant != "baseline":
            b = json.loads(base_p.read_text()).get("ufmg_test", {})
            rec["ufmg_delta_vs_baseline"] = {c: dict(
                precision=round(rec["ufmg_test"][c]["precision"] - b[c]["precision"], 4),
                recall=round(rec["ufmg_test"][c]["recall"] - b[c]["recall"], 4),
                ap50=round(rec["ufmg_test"][c]["ap50"] - b[c]["ap50"], 4)) for c in rec["ufmg_test"] if c in b}
    rec["safe"] = verdict(rec)
    rec["rss_peak_mb"] = common.peak_rss_mb()
    slug = a.variant.replace(":", "__").replace(",", "_").replace("=", "-").replace("/", "-")
    path = Path(a.out) if a.out else common.ACC / f"{slug}.json"
    common.dump(path, rec)
    print(f"safe: {rec['safe']}; written {path}")
    common.free_variant(v)


def verdict(rec):
    why = []
    ag = (rec.get("agreement_in_radius") or {}).get("pooled")
    if ag is None:
        why.append("no agreement run")
    else:
        for c, s in ag.items():
            for k in ("recall_vs_base", "precision_vs_base"):
                if s[k] is not None and s[k] < 0.97:
                    why.append(f"{c} {k} {s[k]}")
    d = rec.get("ufmg_delta_vs_baseline")
    if d is None and rec.get("variant") != "baseline":
        why.append("no UFMG comparison")
    for c, s in (d or {}).items():
        for k in ("precision", "recall"):
            if abs(s[k]) > 0.01:
                why.append(f"UFMG {c} {k} {s[k]:+.4f}")
    return dict(safe=not why, reasons=why)


if __name__ == "__main__":
    main()

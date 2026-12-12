"""The v1 image pipeline: colour blobs (pool cyan, tarp blue) and the crop classifier on them.

scan.py uses it through colour_sites() alone. At zoom 19 with the RF-DETR detectors loaded it only supplies tarps
(off by default); when the detectors cannot run (zoom 18, missing torch, rfdetr or weights) it supplies the pools and
tanks. Imports neither torch nor open_clip: the classifier loads them on first use, and a scan without them keeps
the colour rule.
"""
import math

import cv2
import numpy as np

from scan import HERE, dedupe, global_ll

# Pool colour check: mean blue minus red on the blob core, after a gray-world white balance of the whole
# mosaic (images from different sensors and seasons have different casts). Set on 94 hand-labelled hits
# in two images; see findings.md.
POOL_B_R = 80


def gray_world(im):
    """Per-channel gain (BGR) that makes the image's mean colour neutral."""
    valid = im.reshape(-1, 3)[::7].astype(float)
    valid = valid[valid.sum(1) > 0].mean(0)
    return valid.mean() / valid


def detect(im, ox, oy, z, mpp, gain=None):
    """Colour blobs: pool cyan and tarp blue. Thresholds from the Brumadinho run, areas in m2."""
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    b, g, r = [c.astype(np.int16) for c in cv2.split(im)]
    pool = ((h >= 84) & (h <= 104) & (s >= 35) & (v >= 105) & (b - r >= 25) & (g - r >= 15)).astype(np.uint8)
    blue = ((h > 104) & (h <= 125) & (s >= 60) & (v >= 70) & (b - r >= 35)).astype(np.uint8)
    px_area = mpp ** 2
    if gain is None:
        gain = gray_world(im)  # white balance; callers scanning many blocks pass one gain per image source
    out = []
    for mask, kind in ((pool, "pool"), (blue, "tarp")):
        m = cv2.morphologyEx(mask * 255, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        n, lab, st, cen = cv2.connectedComponentsWithStats(m)
        for i in range(1, n):
            x, y, w, hh, a = st[i]
            am = a * px_area
            if am < 2.5 or am > 2500 or max(w, hh) / max(1, min(w, hh)) > 6:
                continue
            cx, cy = cen[i]
            lat, lon = global_ll(ox + cx, oy + cy, z)
            o = dict(kind=kind, lat=round(lat, 6), lon=round(lon, 6), area_m2=round(am, 1),
                     px=int(cx), py=int(cy), fill=round(a / (w * hh), 2))
            if kind == "pool":
                # Grey-blue roofs, glass and solar panels pass the per-pixel hue test; pool water is
                # much bluer than red once the image cast is removed.
                R = max(1, int(math.sqrt(am) / mpp / 3))
                core = im[max(0, int(cy) - R):int(cy) + R + 1, max(0, int(cx) - R):int(cx) + R + 1].reshape(-1, 3) * gain
                o["b_r"] = int((core[:, 0] - core[:, 2]).mean())
                if am < 6:
                    o["kind"] = "tank"
            if kind == "tarp":
                # Shadows inside tree canopy and solar panels come out dark blue; real tarps and
                # painted roofs are brighter. In Brumadinho the four canopy false hits had mean V 73-95,
                # the rest 110+.
                o["v_mean"] = int(v[y:y + hh, x:x + w][lab[y:y + hh, x:x + w] == i].mean())
            out.append(o)
    return out


# Second stage: a crop classifier on every colour candidate (scanner/classifier/, README there).
# Trained on zoom-19 crops only; at zoom 18 (0.56 m/px) the scan keeps the colour rule, because the one
# coarse city in the eval set (Recife, 0.5 m native) did not transfer.
CLASS_TO_KIND = {"pool": "pool", "water_tank": "tank", "tarp": "tarp"}
_STAGE2 = None


def classifier_model():
    """classifier/stage2.py, loaded by path once per process. Raises if torch, open_clip or weights are missing."""
    global _STAGE2
    if _STAGE2 is None:
        import importlib.util
        import logging
        logging.getLogger("open_clip").setLevel(logging.ERROR)  # "initialized randomly" before weights load
        spec = importlib.util.spec_from_file_location("radar_stage2", HERE / "classifier" / "stage2.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _STAGE2 = mod.load()
    return _STAGE2


def classify_candidates(im, z, mpp, pools_all, tarps_all, log=print):
    """(kept sites, meta) from every pool/tank and tarp candidate, with no colour cuts. kept is None when the
    classifier cannot run; the caller then keeps the colour rule."""
    import time
    if z < 19:
        return None, dict(used=False, skipped=f"zoom {z}: classifier trained on zoom-19 crops only; colour rule used")
    t0 = time.monotonic()
    try:
        clf = classifier_model()
    except Exception as ex:
        return None, dict(used=False, error=repr(ex)[:300] + "; colour rule used")
    t_load = time.monotonic() - t0
    cands = dedupe(pools_all + tarps_all, 8)  # a blob can pass both hue tests: keep the larger hit
    res = clf.classify(im, [(o["px"], o["py"]) for o in cands], mpp) if cands else []
    kept, by_label, rule_keeps, agree = [], {}, 0, 0
    for o, (label, p, p_target) in zip(cands, res):
        o["det_kind"] = o["kind"]
        o["classifier"] = dict(label=label, p=p, p_target=p_target)
        by_label[label] = by_label.get(label, 0) + 1
        rule = o["b_r"] >= POOL_B_R if "b_r" in o else o["v_mean"] >= 100
        rule_keeps += rule
        agree += rule == (label in CLASS_TO_KIND)
        if label in CLASS_TO_KIND:
            o["kind"] = CLASS_TO_KIND[label]
            kept.append(o)
    info = dict(used=True, model_id=clf.model_id, device=clf.dev, candidates=len(cands), kept=len(kept),
                dropped=len(cands) - len(kept), by_label=by_label, colour_rule_would_keep=rule_keeps,
                agrees_with_colour_rule=agree, seconds=round(time.monotonic() - t0, 1),
                seconds_model_load=round(t_load, 1))
    log(f"classifier {clf.model_id}: kept {len(kept)} of {len(cands)} candidates {by_label} "
        f"(colour rule would keep {rule_keeps}), {info['seconds']} s")
    return kept, info


def colour_sites(im, ox, oy, z, mpp, skip_classifier=None, log=print):
    """The colour pipeline on a mosaic: (pools, tarps, dropped, meta).

    pools holds pools and tanks, tarps the tarp hits, both after the colour rule or, when it runs, the classifier.
    dropped: the candidates the classifier turned down (for gallery_dropped.jpg). meta: pools_dropped_not_cyan,
    tarps_dropped_dark and classifier, for the scan's meta. skip_classifier: None runs the classifier (it still
    skips itself below zoom 19 or without its model); a string skips it and is recorded as the reason."""
    meta = {}
    blobs = detect(im, ox, oy, z, mpp)
    pools_all = dedupe([o for o in blobs if o["kind"] in ("pool", "tank")], 8)
    pools = [o for o in pools_all if o["b_r"] >= POOL_B_R]
    meta["pools_dropped_not_cyan"] = len(pools_all) - len(pools)
    tarps_all = dedupe([o for o in blobs if o["kind"] == "tarp" and o["area_m2"] <= 150], 8)
    tarps = [o for o in tarps_all if o["v_mean"] >= 100]
    meta["tarps_dropped_dark"] = len(tarps_all) - len(tarps)
    dropped = []
    if skip_classifier is not None:
        meta["classifier"] = dict(used=False, skipped=skip_classifier)
        return pools, tarps, dropped, meta
    kept, meta["classifier"] = classify_candidates(im, z, mpp, pools_all, tarps_all, log)
    if kept is not None:
        pools = [o for o in kept if o["kind"] in ("pool", "tank")]
        tarps = [o for o in kept if o["kind"] == "tarp"]
        kept_ids = {id(o) for o in kept}
        dropped = [o for o in pools_all + tarps_all if "classifier" in o and id(o) not in kept_ids]
    else:
        log(f"classifier not used: {meta['classifier'].get('error') or meta['classifier'].get('skipped')}")
    return pools, tarps, dropped, meta

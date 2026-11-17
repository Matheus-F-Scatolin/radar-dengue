"""Second-stage crop classifier for the colour detector: logistic regression on frozen embeddings.

Labels are collapsed to four classes: pool, water_tank, tarp, not_a_target (everything else); `unsure` and
unlabelled rows are dropped. Evaluation is leave-one-city-out (train on the other cities, test on the held-out
one), so the numbers measure transfer to a city the model has not seen. The regularisation strength C is
chosen inside each training fold by an inner leave-one-city-out over the training cities (macro F1).

The baseline is the scanner's current rule, as common.candidates applies it: a candidate is kept when
`passes_filter` is True, and its class is its detector kind (pool -> pool, tank -> water_tank, tarp -> tarp).

Writes results.md (tables) and predictions.csv (one row per labelled candidate, held-out predictions).
Labels are model-made (silver) until a human audits a sample.

    .venv/bin/python scanner/classifier/train.py [--backbone dinov2 remoteclip] [--save [--ufmg]]

The five cities only: scanner/eval/bh_ufmg (UFMG, different imagery and gold labels) is never pooled with
them (SPEC.md). ufmg.py measures what adding its training split does; --save --ufmg adds it to the final model.
"""
import argparse
import csv
import math
import warnings
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import Normalizer, StandardScaler

warnings.filterwarnings("ignore", category=ConvergenceWarning)

HERE = Path(__file__).resolve().parent
EVAL = HERE.parent / "eval"
CACHE = HERE / "cache"
CLASSES = ["pool", "water_tank", "tarp", "not_a_target"]
TARGETS = CLASSES[:3]
RULE_KIND = {"pool": "pool", "tank": "water_tank", "tarp": "tarp"}
CS = [0.0003, 0.001, 0.003, 0.01, 0.03, 0.1, 1.0]


def collapse(label):
    return label if label in TARGETS else "not_a_target"


UFMG = "bh_ufmg"


def key(r):
    """Same as embed.key."""
    if not r.get("lat") and r.get("image"):
        return f"{r['id']}@{r['image']},{r['px']},{r['py']}"
    return f"{r['id']}@{r['lat']},{r['lon']}"


def load_rows():
    """Labelled candidates of the five cities (not bh_ufmg)."""
    rows = []
    for f in sorted(EVAL.glob("*/candidates.csv")):
        if f.parent.name == UFMG:
            continue
        for r in csv.DictReader(open(f)):
            if r["label"] in ("", "unsure"):
                continue
            r["y"] = collapse(r["label"])
            r["rule"] = RULE_KIND[r["det_kind"]] if r["passes_filter"] == "True" else "not_a_target"
            rows.append(r)
    return rows


def features(rows, backbone):
    z = np.load(CACHE / f"{backbone}.npz")
    idx = {k: i for i, k in enumerate(z["ids"])}
    keys = [key(r) for r in rows]
    missing = [k for k in keys if k not in idx]
    if missing:
        raise SystemExit(f"{len(missing)} candidates have no {backbone} embedding; run embed.py first")
    return z["X"][[idx[k] for k in keys]]


def model(C):
    return make_pipeline(Normalizer(), StandardScaler(),
                         LogisticRegression(C=C, class_weight="balanced", max_iter=5000))


def fit(C, X, y, extra=None):
    """Fit on (X, y) plus extra training rows (Xe, ye) if given; extra rows are never held out."""
    if extra is not None:
        X, y = np.vstack([X, extra[0]]), np.concatenate([y, extra[1]])
    return model(C).fit(X, y)


def pick_C(X, y, city, extra=None):
    cities = sorted(set(city))
    best, best_f = CS[0], -1
    for C in CS:
        pred = np.empty(len(y), dtype=object)
        for c in cities:
            te = city == c
            if len(set(y[~te])) < 2:
                continue
            pred[te] = fit(C, X[~te], y[~te], extra).predict(X[te])
        f = f1_score(y, pred.astype(str), labels=CLASSES, average="macro", zero_division=0)
        if f > best_f:
            best, best_f = C, f
    return best


def loco(X, y, city):
    """Held-out prediction for every row, plus the C chosen per held-out city."""
    pred = np.empty(len(y), dtype=object)
    chosen = {}
    for c in sorted(set(city)):
        te = city == c
        C = pick_C(X[~te], y[~te], city[~te])
        chosen[c] = C
        pred[te] = model(C).fit(X[~te], y[~te]).predict(X[te])
    return pred.astype(str), chosen


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def pr(y, pred, cls):
    """precision, recall and their counts for one class (or the set of target classes for 'any_target')."""
    if cls == "any_target":
        t, p = np.isin(y, TARGETS), np.isin(pred, TARGETS)
    else:
        t, p = y == cls, pred == cls
    tp = int((t & p).sum())
    return dict(tp=tp, n_pred=int(p.sum()), n_true=int(t.sum()))


def fmt(tp, n):
    return "–" if n == 0 else f"{tp / n:.2f} ({tp}/{n})"


def fmt_ci(tp, n):
    if n == 0:
        return "–"
    lo, hi = wilson(tp, n)
    return f"{tp / n:.2f} [{lo:.2f}, {hi:.2f}] ({tp}/{n})"


def table(y, city, preds, title):
    """One markdown table: per held-out city and pooled, per class, precision and recall of each method."""
    out = [f"### {title}", "",
           "| held-out city | class | n true | " + " | ".join(f"{m} precision | {m} recall" for m in preds) + " |",
           "|---|---|---:|" + "---:|---:|" * len(preds)]
    for c in sorted(set(city)) + ["all"]:
        m = np.ones(len(y), bool) if c == "all" else city == c
        for cls in ["any_target"] + CLASSES:
            cells = []
            for name, p in preds.items():
                s = pr(y[m], p[m], cls)
                f = fmt_ci if c == "all" else fmt
                cells += [f(s["tp"], s["n_pred"]), f(s["tp"], s["n_true"])]
            n_true = pr(y[m], y[m], cls)["n_true"]
            out.append(f"| {'**all**' if c == 'all' else c} | {cls} | {n_true} | " + " | ".join(cells) + " |")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", nargs="+", default=["dinov2", "remoteclip"])
    ap.add_argument("--save", action="store_true",
                    help="also fit RemoteCLIP + LR on every city and write model.json for scan.py")
    ap.add_argument("--ufmg", action="store_true", help="with --save: add the UFMG training split to the model")
    ap.add_argument("--out", type=Path, help="with --save: write here instead of model.json")
    a = ap.parse_args()
    rows = load_rows()
    y = np.array([r["y"] for r in rows])
    city = np.array([r["city"] for r in rows])
    rule = np.array([r["rule"] for r in rows])

    preds, chosen = {"rule": rule}, {}
    for b in a.backbone:
        preds[b], chosen[b] = loco(features(rows, b), y, city)

    n_fits = sum(len(CS) * (len(set(city)) - 1) + 1 for _ in a.backbone for _ in set(city)) + 5 * len(a.backbone)
    md = ["# Classifier results (generated by train.py)", "",
          "Silver labels (made by a Claude model from crops), not audited. Candidates only: recall is the share "
          "of detector candidates of that class that the method keeps, not the share of all objects on the "
          "ground (tiles measure what the detector misses). `unsure` dropped. Cells are precision or recall "
          "with (hits/n); the pooled rows add a 95% Wilson interval. 'any_target' = pool, water_tank or tarp "
          "versus not_a_target, i.e. the keep/drop decision.", "",
          "## Data", "",
          "| city | labelled (excl. unsure) | pool | water_tank | tarp | not_a_target | unsure dropped |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    unsure = Counter(r["city"] for f in EVAL.glob("*/candidates.csv") for r in csv.DictReader(open(f))
                     if r["label"] == "unsure")
    for c in sorted(set(city)) + ["all"]:
        m = np.ones(len(y), bool) if c == "all" else city == c
        cnt = Counter(y[m])
        md.append(f"| {c} | {m.sum()} | " + " | ".join(str(cnt[k]) for k in CLASSES)
                  + f" | {sum(unsure.values()) if c == 'all' else unsure[c]} |")
    md += ["", f"C chosen per held-out city (inner leave-one-city-out, macro F1, grid {CS}): "
           + "; ".join(f"{b}: " + ", ".join(f"{c} {v}" for c, v in ch.items()) for b, ch in chosen.items()),
           f"Model fits: {n_fits} (outer {len(set(city))} folds x {len(a.backbone)} backbones, each with an inner C "
           "search, plus the 5-fold mixed-city reference).", "",
           "The rule's per-class rows map detector kind `tank` to water_tank, but the scanner itself describes "
           "`tank` as 'open water tank or small pool'; many `tank` hits are small pools. Read the rule's pool and "
           "water_tank rows with that in mind; its any_target rows are unaffected.", ""]
    md += ["## Keep/drop summary (any_target), leave-one-city-out", "",
           "Unweighted mean over held-out cities next to the pooled value; Recife has 213 of the 322 "
           "not_a_target rows, so the pooled value leans on it.", "",
           "| method | " + " | ".join(f"{c} P / R" for c in sorted(set(city))) + " | mean P / R | pooled P / R |",
           "|---|" + "---:|" * (len(set(city)) + 2)]
    for name, p in preds.items():
        cells, Ps, Rs = [], [], []
        for c in sorted(set(city)):
            st = pr(y[city == c], p[city == c], "any_target")
            P = st["tp"] / st["n_pred"] if st["n_pred"] else float("nan")
            R = st["tp"] / st["n_true"]
            Ps.append(P), Rs.append(R)
            cells.append(f"{P:.2f} / {R:.2f}")
        st = pr(y, p, "any_target")
        md.append(f"| {name} | " + " | ".join(cells) + f" | {np.nanmean(Ps):.2f} / {np.mean(Rs):.2f} | "
                  f"{st['tp'] / st['n_pred']:.2f} / {st['tp'] / st['n_true']:.2f} |")
    md.append("")
    md.append(table(y, city, preds, "Leave-one-city-out: rule vs classifiers"))

    # reference: cities mixed (5-fold stratified, C fixed at the most chosen LOCO value), to show the cost of transfer
    md += ["## Reference: cities mixed (stratified 5-fold, seed 0)", "",
           "Not a transfer test: every fold has crops from every city. The gap to the table above is the cost "
           "of meeting a new city.", "", "| method | any_target P | any_target R | macro F1 (4 classes) |",
           "|---|---:|---:|---:|"]
    st = pr(y, rule, "any_target")
    md.append(f"| rule | {st['tp'] / st['n_pred']:.2f} | {st['tp'] / st['n_true']:.2f} | "
              f"{f1_score(y, rule, labels=CLASSES, average='macro', zero_division=0):.2f} |")
    for b in a.backbone:
        X = features(rows, b)
        C = Counter(chosen[b].values()).most_common(1)[0][0]
        p = np.empty(len(y), dtype=object)
        for tr, te in StratifiedKFold(5, shuffle=True, random_state=0).split(X, y):
            p[te] = model(C).fit(X[tr], y[tr]).predict(X[te])
        p = p.astype(str)
        st = pr(y, p, "any_target")
        md.append(f"| {b} (C={C}) | {st['tp'] / st['n_pred']:.2f} | {st['tp'] / st['n_true']:.2f} | "
                  f"{f1_score(y, p, labels=CLASSES, average='macro', zero_division=0):.2f} |")
    md.append("")
    md.append("Macro F1 (4 classes), leave-one-city-out pooled: " + ", ".join(
        f"{n} {f1_score(y, p, labels=CLASSES, average='macro', zero_division=0):.2f}" for n, p in preds.items()))
    md.append("")

    md += ["## Confusion matrices, all held-out cities pooled (rows true, columns predicted)", ""]
    for name, p in preds.items():
        md += [f"**{name}**", "", "| true \\ pred | " + " | ".join(CLASSES) + " |", "|---|" + "---:|" * 4]
        for t in CLASSES:
            md.append(f"| {t} | " + " | ".join(str(int(((y == t) & (p == q)).sum())) for q in CLASSES) + " |")
        md.append("")

    # where the not_a_target rows come from, and what each method does with them
    md += ["## not_a_target by original label: share kept (wrongly) by each method", "",
           "| original label | n | " + " | ".join(preds) + " |", "|---|---:|" + "---:|" * len(preds)]
    lab = np.array([r["label"] for r in rows])
    for l in sorted(set(lab[y == "not_a_target"])):
        m = lab == l
        md.append(f"| {l} | {m.sum()} | " + " | ".join(fmt(int(np.isin(p[m], TARGETS).sum()), int(m.sum()))
                                                     for p in preds.values()) + " |")
    md.append("")
    (HERE / "results.md").write_text("\n".join(md))

    with open(HERE / "predictions.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "city", "label", "y", "rule"] + list(preds)[1:])
        for i, r in enumerate(rows):
            w.writerow([r["id"], r["city"], r["label"], y[i], rule[i]] + [preds[b][i] for b in list(preds)[1:]])
    print((HERE / "results.md").read_text())
    if a.save:
        save_final(rows, y, city, ufmg=a.ufmg, path=a.out)


def ufmg_train(backbone="remoteclip", objects=True):
    """UFMG training-split rows as extra training data: labelled detector hits (pool, water_tank) and, if
    objects, the sampled annotated tank boxes. Returns (rows, X, y)."""
    import embed
    rows = [r for r in embed.ufmg_rows() if r["split"] == "train" and (objects or r["kind"] == "hit")]
    return rows, features(rows, backbone), np.array([r["label"] for r in rows])


def save_final(rows, y, city, backbone="remoteclip", ufmg=False, path=None):
    """Fit on all labelled candidates (C by leave-one-city-out over the five cities; UFMG train rows, if
    added, are always in training) and write model.json: the L2-normalise -> standardise ->
    logistic-regression weights. No image data."""
    import datetime as dt
    import json
    X = features(rows, backbone)
    extra, urows = None, []
    if ufmg:
        urows, Xe, ye = ufmg_train(backbone)
        extra = (Xe, ye)
    C = pick_C(X, y, city, extra)
    pipe = fit(C, X, y, extra)
    if ufmg:
        y = np.concatenate([y, extra[1]])
        city = np.concatenate([city, [UFMG] * len(urows)])
    sc, lr = pipe.named_steps["standardscaler"], pipe.named_steps["logisticregression"]
    r6 = lambda a: [round(float(v), 6) for v in np.ravel(a)]  # noqa: E731
    spec = dict(
        model_id=f"remoteclip-vitb32-lr-{dt.date.today():%Y%m%d}" + ("-ufmg" if ufmg else ""),
        backbone=dict(name="RemoteCLIP ViT-B-32", open_clip_arch="ViT-B-32", hf_repo="chendelong/RemoteCLIP",
                      hf_file="RemoteCLIP-ViT-B-32.pt", licence="Apache-2.0", output="encode_image, 512-d"),
        crop=dict(size_m=24, out_px=224, resize="cv2.INTER_CUBIC", pad="zeros", colour="RGB",
                  mean=[0.48145466, 0.4578275, 0.40821073], std=[0.26862954, 0.26130258, 0.27577711]),
        steps="x / ||x||  ->  (x - scaler_mean) / scaler_scale  ->  softmax(coef @ x + intercept)",
        classes=[str(c) for c in lr.classes_], C=C, class_weight="balanced",
        scaler_mean=r6(sc.mean_), scaler_scale=r6(sc.scale_),
        coef=[r6(row) for row in lr.coef_], intercept=r6(lr.intercept_),
        trained_on=dict(n=int(len(y)), per_class={k: int(v) for k, v in Counter(y).items()},
                        per_city={k: int(v) for k, v in Counter(city).items()}, zoom=19,
                        labels="cities: silver (Claude model), unaudited; unsure dropped"
                               + ("; bh_ufmg: UFMG human labels, train split, Google Earth imagery" if ufmg else "")),
    )
    if ufmg:
        spec["credit"] = "Trained in part on the UFMG BH-Pools/BH-WaterTanks dataset (imagery © Google Earth)"
    (path or HERE / "model.json").write_text(json.dumps(spec, indent=1))
    print(f"{(path or HERE / 'model.json').name}: {spec['model_id']}, C={C}, n={len(y)}, classes {spec['classes']}")


if __name__ == "__main__":
    main()

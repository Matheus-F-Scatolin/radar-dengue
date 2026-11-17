"""How far to trust the silver labels: model vs human agreement on the audited sample.

    python3 scanner/eval_review/agreement.py

Reads scanner/eval_review/audit.csv (latest audit per id). Stdlib only.

Candidates: a row agrees when the human picked the model's class. Rows the human marked `unsure` are left out of
the rates and counted apart; rows the model marked `unsure` are shown in their own table (what the human saw).
Rates come with n and a 95% Wilson interval. The sample oversamples low-confidence and unsure rows, so the raw
overall rate is pessimistic; the weighted line (1/p) estimates the rate over all labelled rows.

Tiles: per field, exact agreement and presence agreement (both zero or both above zero).
"""
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sampling as S  # noqa: E402


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def rate(k, n):
    if n == 0:
        return f"{'—':>6}  n=0"
    lo, hi = wilson(k, n)
    return f"{100 * k / n:5.0f}%  {k:>3}/{n:<3}  [{100 * lo:.0f}–{100 * hi:.0f}%]"


def table(title, groups, order=None):
    print(f"\n{title}")
    keys = order or sorted(groups)
    w = max([len(str(k)) for k in keys] + [8])
    for k in keys:
        a, n = groups.get(k, (0, 0))
        print(f"  {str(k):<{w}}  {rate(a, n)}")


def candidates(rows):
    print("=" * 72 + "\nCANDIDATES  (agree = human picked the model's class)")
    human_unsure = [r for r in rows if r["human_label"] == "unsure"]
    model_unsure = [r for r in rows if r["model_label"] == "unsure" and r["human_label"] != "unsure"]
    scored = [r for r in rows if r["human_label"] != "unsure" and r["model_label"] != "unsure"]
    print(f"audited {len(rows)}; scored {len(scored)}; human unsure {len(human_unsure)}; "
          f"model unsure (not scored) {len(model_unsure)}")
    if not scored:
        return
    ag = lambda r: r["human_label"] == r["model_label"]  # noqa: E731

    k = sum(ag(r) for r in scored)
    print(f"\nOverall, raw          {rate(k, len(scored))}")
    wsum = sum(1 / float(r["sample_p"]) for r in scored)
    wk = sum(1 / float(r["sample_p"]) for r in scored if ag(r))
    print(f"Overall, weighted 1/p {100 * wk / wsum:5.0f}%  (estimate over all labelled rows; no interval)")

    def grp(key):
        g = defaultdict(lambda: [0, 0])
        for r in scored:
            g[key(r)][0] += ag(r)
            g[key(r)][1] += 1
        return {k: tuple(v) for k, v in g.items()}

    order = [c for c in S.CLASSES if any(r["model_label"] == c for r in scored)]
    table("By model label  (share of the model's calls the human confirmed: silver precision)",
          grp(lambda r: r["model_label"]), order)
    horder = [c for c in S.CLASSES if any(r["human_label"] == c for r in scored)]
    table("By human label  (share of the human's class the model also called: silver recall in sample)",
          grp(lambda r: r["human_label"]), horder)
    table("By city", grp(lambda r: r["city"]))
    table("By model confidence", grp(lambda r: r["model_confidence"] or "?"),
          [c for c in ("high", "medium", "low", "?") if any((r["model_confidence"] or "?") == c for r in scored)])
    cg = grp(lambda r: (r["city"], r["model_label"]))
    print("\nBy city and model label")
    for (c, lab) in sorted(cg, key=lambda x: (x[0], S.CLASSES.index(x[1]) if x[1] in S.CLASSES else 99)):
        print(f"  {c:<8} {lab:<13} {rate(*cg[(c, lab)])}")

    conf = Counter((r["model_label"], r["human_label"]) for r in scored if not ag(r))
    if conf:
        print("\nDisagreements  (model -> human, count)")
        for (m, h), n in conf.most_common(15):
            print(f"  {m:<13} -> {h:<13} {n}")
    if model_unsure:
        print("\nModel said unsure; human said")
        for h, n in Counter(r["human_label"] for r in model_unsure).most_common():
            print(f"  {h:<13} {n}")


def tiles(rows):
    print("\n" + "=" * 72 + "\nTILES  (exact = same value; presence = both zero or both above zero)")
    print(f"audited {len(rows)}")
    if not rows:
        return
    parsed = [(S.parse_tile_label(r["model_label"]), S.parse_tile_label(r["human_label"]), r) for r in rows]
    names = [("pools", "Pools"), ("tanks", "Water tanks"), ("open", "Open tanks"), ("tarps", "Tarps"),
             ("water", "Other water"), ("img", "Image usable")]
    print(f"\n  {'field':<12}  {'exact':<30}  presence")
    for k, name in names:
        ex = [m.get(k) == h.get(k) for m, h, _ in parsed]
        if k in ("water", "img"):
            print(f"  {name:<12}  {rate(sum(ex), len(ex)):<30}")
            continue
        try:
            pr = [(int(m[k]) > 0) == (int(h[k]) > 0) for m, h, _ in parsed]
        except (KeyError, ValueError):
            pr = []
        print(f"  {name:<12}  {rate(sum(ex), len(ex)):<30}  {rate(sum(pr), len(pr))}")
    g = defaultdict(lambda: [0, 0])
    for m, h, r in parsed:
        g[r["city"]][0] += m == h
        g[r["city"]][1] += 1
    table("All fields exact, by city", {k: tuple(v) for k, v in g.items()})
    missed = Counter()
    for m, h, _ in parsed:
        for k in ("pools", "tanks", "tarps"):
            try:
                if int(h[k]) > int(m[k]):
                    missed[k] += int(h[k]) - int(m[k])
            except (KeyError, ValueError):
                pass
    if missed:
        print("\nObjects the human counted above the model: " + ", ".join(f"{k} +{v}" for k, v in missed.items()))


def main():
    audit = list(S.read_audit().values())
    if not audit:
        print(f"No audits yet in {S.AUDIT}. Run serve.py and label a few rows.")
        return
    rows_now = S.read_rows()
    smp = S.sample(rows_now, {})
    print(f"Labelled rows now: {len(rows_now)}; in sample: {len(smp)}; audited: {len(audit)} "
          f"(candidates {sum(r['kind'] == 'candidate' for r in audit)}, tiles {sum(r['kind'] == 'tile' for r in audit)})")
    current = {r["id"]: r["model_label"] for r in rows_now}
    stale = sum(1 for r in audit if r["id"] in current and current[r["id"]] != r["model_label"])
    if stale:
        print(f"Note: {stale} audited rows have since been relabelled by the model; scored against the label shown.")
    candidates([r for r in audit if r["kind"] == "candidate"])
    tiles([r for r in audit if r["kind"] == "tile"])


if __name__ == "__main__":
    main()

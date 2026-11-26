"""Summary of the A/B bench written by pipeline_concurrent.py.

    python3 scanner/speed/summarize_pipeline.py [out/pipeline.json]

Per location and mode: total wall time (median, range), the same without the Overpass wait, and the main stages.
"no_osm" is what the scan would take if Overpass answered instantly: for the sequential path the total minus the
osm_points call; for the concurrent modes the latest end among the other tracks plus the map and gallery drawing.
Checks are split into: equal, differs only because Overpass failed in one run and not the other (a network outcome,
not orchestration), and other differences. Adds a "summary" block to the JSON file and prints a table.
"""
import json
import statistics as st
import sys
from pathlib import Path

PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "out" / "pipeline.json"


def stage(r, name):
    return round(sum(c["seconds"] for c in r["calls"] if c["stage"] == name), 2)


def no_osm(r):
    if r["mode"] == "seq":
        return round(r["total_s"] - stage(r, "osm_points"), 2)
    tl = r["timeline"]
    ends = [v for k, v in tl.items() if k.endswith("_end") and not k.startswith(("osm", "scan_part"))]
    return round(max(ends) + stage(r, "draw_map") + stage(r, "draw_gallery"), 2)


def osm_failed(r):
    return isinstance(r.get("osm"), dict) and bool(r["osm"].get("error"))


def agg(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    return dict(median=round(st.median(xs), 1), min=round(min(xs), 1), max=round(max(xs), 1), n=len(xs))


def main():
    d = json.loads(PATH.read_text())
    runs = d["runs"]
    modes = list(d["modes"])
    rows, table = {}, []
    for r in runs:
        if r["mode"] == "seq":
            s2 = stage(r, "sentinel_water")
            ctx = stage(r, "context_context")
            heat = stage(r, "context_heat")
        else:
            s2 = stage(r, "sentinel_water_fast") or stage(r, "sentinel_water")
            ctx = stage(r, "context_concurrent") or stage(r, "context_context")
            heat = stage(r, "heat_parallel") or stage(r, "context_heat")
        x = dict(total=r["total_s"], no_osm=no_osm(r), osm=stage(r, "osm_points"), osm_failed=osm_failed(r),
                 detector=stage(r, "run_detector"), esri_metadata=stage(r, "esri_metadata"), s2=s2, context=ctx,
                 heat=heat, low_ground=stage(r, "context_low_ground"), built=stage(r, "context_built"),
                 ctx_error=r.get("context_error"), error=r.get("error"))
        rows.setdefault((r["loc"], r["mode"]), []).append(x)
    summary = dict(per_loc={}, overall={}, checks={})
    for (loc, mode), xs in sorted(rows.items()):
        s = {k: agg([x[k] for x in xs]) for k in ("total", "no_osm", "osm", "detector", "esri_metadata", "s2",
                                                   "context", "heat", "low_ground", "built")}
        s["osm_failures"] = sum(x["osm_failed"] for x in xs)
        s["context_errors"] = sum(bool(x["ctx_error"]) for x in xs)
        s["errors"] = sum(bool(x["error"]) for x in xs)
        summary["per_loc"].setdefault(loc, {})[mode] = s
    for mode in modes:
        xs = [x for (l, m), v in rows.items() if m == mode for x in v]
        summary["overall"][mode] = {k: agg([x[k] for x in xs]) for k in ("total", "no_osm", "osm", "detector",
                                                                          "s2", "context", "heat")}
        summary["overall"][mode]["osm_failures"] = sum(x["osm_failed"] for x in xs)
        summary["overall"][mode]["runs"] = len(xs)
    # paired ratios per location and round: seq / mode
    by = {(r["loc"], r["round"], r["mode"]): r for r in runs}
    for mode in modes:
        if mode == "seq":
            continue
        rt, rn = [], []
        for (loc, rnd, m), r in by.items():
            if m != mode or (loc, rnd, "seq") not in by:
                continue
            s = by[(loc, rnd, "seq")]
            rt.append(s["total_s"] / r["total_s"])
            rn.append(no_osm(s) / no_osm(r))
        summary["overall"][mode]["speedup_total"] = agg(rt)
        summary["overall"][mode]["speedup_no_osm"] = agg(rn)
    for c in d["checks"]:
        a = by.get((c["loc"], c["round"], "seq"))
        b = by.get((c["loc"], c["round"], c["mode"]))
        if c["equal"]:
            kind = "equal"
        elif a and b and osm_failed(a) != osm_failed(b):
            kind = "osm_outcome_only"
        else:
            kind = "other"
        summary["checks"].setdefault(c["mode"], {}).setdefault(kind, []).append(f"{c['loc']} r{c['round']}")
    d["summary"] = summary
    PATH.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    print(f"{'loc':16s} {'mode':5s} {'total med [min-max]':24s} {'no_osm med [min-max]':24s} osm_med det_med "
          f"s2_med ctx_med heat_med osmfail ctxerr")
    for loc, ms in summary["per_loc"].items():
        for mode, s in ms.items():
            t, n = s["total"], s["no_osm"]
            print(f"{loc:16s} {mode:5s} {t['median']:6.1f} [{t['min']:5.1f}-{t['max']:5.1f}]       "
                  f"{n['median']:6.1f} [{n['min']:5.1f}-{n['max']:5.1f}]       {s['osm']['median']:6.1f} "
                  f"{s['detector']['median']:6.1f} {s['s2']['median']:6.1f} {s['context']['median']:6.1f} "
                  f"{s['heat']['median']:6.1f} {s['osm_failures']:3d} {s['context_errors']:3d}")
    print(json.dumps(summary["overall"], indent=1))
    print(json.dumps(summary["checks"], indent=1))


if __name__ == "__main__":
    main()

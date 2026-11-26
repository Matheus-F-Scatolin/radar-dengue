"""Summarise out/final/e2e.json (e2e_final.py) for RESULTS.md.

Per mode: median and range of the total and of each timed stage (stage seconds are summed per run; in the best mode
stages overlap, so they add up to more than the total). Paired seq/best ratio per (location, round), and the
output checks.

Run (repo root): .venv/bin/python -I scanner/speed/summarize_e2e.py -> out/final/e2e_summary.json + text
"""
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

F = common.OUT / "final"


def rng(v):
    return dict(n=len(v), median=round(st.median(v), 2), min=round(min(v), 2), max=round(max(v), 2)) if v else None


def main():
    rec = json.loads((F / "e2e.json").read_text())
    runs = rec["runs"]
    out = dict(finished=rec.get("finished"), warm=rec["warm"], modes={}, pairs=[], checks={})
    for mode in ("seq", "best"):
        rs = [r for r in runs if r["mode"] == mode]
        ok = [r for r in rs if not r["error"]]
        stages = sorted({k for r in ok for k in r["stages"]})
        m = dict(runs=len(rs), errors=[(r["loc"], r["round"], r["error"]) for r in rs if r["error"]],
                 total=rng([r["total_s"] for r in ok]),
                 total_osm_ok=rng([r["total_s"] for r in ok if not _osm_failed(r)]),
                 stages={s: rng([r["stages"][s] for r in ok if s in r["stages"]]) for s in stages},
                 detector_meta_s=rng([r["detector_s"] for r in ok if r.get("detector_s") is not None]),
                 osm_failed=[(r["loc"], r["round"], str(r["osm"])[:80]) for r in rs if _osm_failed(r)],
                 context_errors=[(r["loc"], r["round"], r["context_error"]) for r in rs if r["context_error"]],
                 by_loc={})
        for r in ok:
            m["by_loc"].setdefault(r["loc"], []).append(r["total_s"])
        out["modes"][mode] = m
    t = {(r["loc"], r["round"], r["mode"]): r for r in runs if not r["error"]}
    for (loc, k, mode), r in t.items():
        if mode == "seq" and (loc, k, "best") in t:
            b = t[(loc, k, "best")]
            out["pairs"].append(dict(loc=loc, round=k, seq=r["total_s"], best=b["total_s"],
                                     speedup=round(r["total_s"] / b["total_s"], 2),
                                     osm_failed=[_osm_failed(r), _osm_failed(b)], first=b["position"] and "seq" or "best"))
    sp = [p["speedup"] for p in out["pairs"]]
    sp_ok = [p["speedup"] for p in out["pairs"] if not any(p["osm_failed"])]
    out["speedup"] = rng(sp)
    out["speedup_osm_ok"] = rng(sp_ok)
    ch = rec["checks"]
    out["checks"] = dict(n=len(ch), non_detector_equal=sum(c["non_detector_equal"] for c in ch),
                         strategic_equal=sum(c["strategic_equal"] for c in ch),
                         context_equal=sum(c["context_equal"] for c in ch),
                         detector_seq=sum(c["detector_seq"] for c in ch),
                         detector_best=sum(c["detector_best"] for c in ch),
                         detector_matched=sum(c["detector_matched"] for c in ch),
                         differing=[dict(loc=c["loc"], round=c["round"], nd=c["non_detector"], only_seq=c["only_seq"],
                                         only_best=c["only_best"], ctx=c["context_equal"], osm=c["osm"])
                                    for c in ch if not (c["non_detector_equal"] and c["context_equal"]
                                                        and c["strategic_equal"])])
    common.dump(F / "e2e_summary.json", out)
    print(json.dumps(out, indent=1, default=str))


def _osm_failed(r):
    o = r.get("osm")
    if o is None:
        return True
    if isinstance(o, dict):
        return bool(o.get("error"))
    return "error" in str(o).lower() or "fail" in str(o).lower()


if __name__ == "__main__":
    main()

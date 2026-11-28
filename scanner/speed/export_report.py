"""Gather the export track's raw records into one file, out/export.json.

Run (repo root): .venv/bin/python -I scanner/speed/export_report.py

Reads out/export/exports.jsonl (export_models.py), out/export/runtime_bench.jsonl (runtime_bench.py),
out/accuracy/export_*.json (accuracy.py) and every out/bench/*.json whose variants include an export_* variant
(bench_detector.py), and keeps the fields the notes quote.
"""
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402

EXPORT = common.OUT / "export"


def jsonl(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def main():
    exports = [{k: r.get(k) for k in ("run", "format", "name", "batch", "precision", "ane", "export_seconds",
                                      "size_mb", "error")} for r in jsonl(EXPORT / "exports.jsonl")]
    rb = []
    for r in jsonl(EXPORT / "runtime_bench.jsonl"):
        rb.append({k: r.get(k) for k in ("run", "artifact", "runtime", "units", "ep", "threads", "windows", "batch",
                                         "load_s", "artifact_first_call_s", "torch_mps_ms_per_window",
                                         "artifact_ms_per_window", "ratio_torch_over_artifact",
                                         "agreement_vs_torch", "providers", "error", "started")})
    acc = {}
    for f in sorted(glob.glob(str(common.OUT / "accuracy" / "export_*.json"))):
        d = json.loads(Path(f).read_text())
        acc[d["variant"]] = dict(load_seconds=d.get("load_seconds"), pooled=d["agreement_in_radius"]["pooled"],
                                 ufmg_test={c: {k: v[k] for k in ("precision", "recall", "ap50", "ms_per_tile")}
                                            for c, v in d["ufmg_test"].items()},
                                 ufmg_delta_vs_baseline=d.get("ufmg_delta_vs_baseline"), safe=d.get("safe"),
                                 seconds_per_loc_single_run=d.get("seconds_per_loc_single_run"))
    bench = []
    for f in sorted(glob.glob(str(common.OUT / "bench" / "*.json"))):
        d = json.loads(Path(f).read_text())
        if not any(str(v).startswith("export_") for v in d.get("variants", [])):
            continue
        bench.append(dict(file=Path(f).name, variants=d["variants"], mosaics=d.get("mosaics"),
                          repeats=d.get("repeats"), load=d.get("load"), warmup=d.get("warmup"),
                          summary=d.get("summary"), ratios_vs_first=d.get("ratios_vs_first"),
                          rss_peak_mb=d.get("rss_peak_mb"), started=d.get("started")))
    out = dict(exports=exports, runtime_bench=rb, accuracy=acc, bench=bench)
    common.dump(common.OUT / "export.json", out)
    print(f"{len(exports)} exports, {len(rb)} runtime benches, {len(acc)} accuracy runs, {len(bench)} benches")


if __name__ == "__main__":
    main()

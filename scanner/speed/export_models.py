"""Export the two product detectors (pools028, tanks028) to faster runtimes with rfdetr's own exporters.

Run (repo root), one export per process keeps memory low:
    .venv/bin/python -I scanner/speed/export_models.py --format onnx --batch 8 [--run pools028] [--dynamic]
    .venv/bin/python -I scanner/speed/export_models.py --format coreml --batch 8 --precision float16 [--ane]

Writes out/export/<run>/<name>.{onnx,mlpackage} and appends one record per export (seconds, size) to
out/export/exports.jsonl. The weights are the same checkpoints infer.Detector loads; nothing is retrained.
"""
import argparse
import datetime as dt
import json
import logging
import os
import shutil
import sys
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402

EXPORT = common.OUT / "export"


def artifact_name(fmt, batch, precision=None, ane=False, dynamic=False):
    if fmt == "onnx":
        return f"onnx_{'dyn' if dynamic else f'b{batch}'}"
    return f"coreml_{precision or 'float32'}{'_ane' if ane else ''}_b{batch}"


def size_mb(p):
    p = Path(p)
    if p.is_dir():
        return round(sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 2 ** 20, 1)
    return round(p.stat().st_size / 2 ** 20, 1)


def export_one(run_dir, fmt, batch, precision=None, ane=False, dynamic=False):
    import rfdetr
    logging.getLogger("rf-detr").setLevel(logging.WARNING)
    warnings.filterwarnings("ignore")
    name = artifact_name(fmt, batch, precision, ane, dynamic)
    out_dir = EXPORT / run_dir.name
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    # Export on the CPU: torch.export / ONNX tracing of the MPS model is not needed and the CPU copy is exact.
    model = rfdetr.from_checkpoint(str(run_dir / "checkpoint_best_total.pth"), device="cpu")
    t_load = time.perf_counter() - t0
    kw = dict(output_dir=str(out_dir), batch_size=batch, format=fmt, output_name=name, verbose=False)
    if fmt == "onnx":
        kw["dynamic_batch"] = dynamic
    elif fmt == "coreml":
        kw["coreml_precision"] = precision or "float32"
        kw["coreml_neural_engine"] = ane
    t1 = time.perf_counter()
    path = Path(model.export(**kw))
    t_exp = time.perf_counter() - t1
    rec = dict(run=run_dir.name, format=fmt, name=name, batch=None if dynamic else batch, precision=precision,
               ane=ane, path=str(path.relative_to(common.HERE)), export_seconds=round(t_exp, 1),
               load_seconds=round(t_load, 1), size_mb=size_mb(path), rss_peak_mb=common.peak_rss_mb(),
               made=dt.datetime.now().isoformat(timespec="seconds"),
               files=sorted(p.name for p in out_dir.iterdir()))
    with open(EXPORT / "exports.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(json.dumps(rec), flush=True)
    return rec


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--format", choices=["onnx", "coreml"], required=True)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--dynamic", action="store_true", help="ONNX only: dynamic batch axis")
    ap.add_argument("--precision", choices=["float32", "float16"], default=None, help="Core ML only")
    ap.add_argument("--ane", action="store_true", help="Core ML only: rfdetr's Neural Engine graph rewrite")
    ap.add_argument("--run", action="append", default=None, help="pools028 / tanks028 (default both)")
    a = ap.parse_args()
    runs = [r for r in common.DETECTOR_RUNS if a.run is None or r.name in a.run]
    for r in runs:
        try:
            export_one(r, a.format, a.batch, a.precision, a.ane, a.dynamic)
        except Exception as e:  # record failures too: they are results
            rec = dict(run=r.name, format=a.format, name=artifact_name(a.format, a.batch, a.precision, a.ane, a.dynamic),
                       error=f"{type(e).__name__}: {e}"[:2000], made=dt.datetime.now().isoformat(timespec="seconds"))
            EXPORT.mkdir(parents=True, exist_ok=True)
            with open(EXPORT / "exports.jsonl", "a") as f:
                f.write(json.dumps(rec) + "\n")
            print(json.dumps(rec), flush=True)
            raise


if __name__ == "__main__":
    main()

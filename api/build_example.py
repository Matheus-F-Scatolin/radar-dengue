"""Rebuild the demo's bundled example (Venda Nova, BH) with the same code the server uses for any point.

Run:  .venv/bin/python -I api/build_example.py
Writes demo/shared/: data.js (window.DEMO), aerial.jpg, heat.png, low.png, crops/. The example is a fixed,
public test point (scanner/README.md), not anyone's shared location, so it is not rounded.
"""
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402

LAT, LON, R = -19.8165, -43.9555, 500
PLACE = dict(name="Venda Nova", city="Belo Horizonte", state="MG")
OUT = server.DEMO / "shared"


def main():
    tmp = server.CACHE / "_example"
    shutil.rmtree(tmp, ignore_errors=True)
    job = server.Job("example", LAT, LON, R)
    job.on_log = lambda m: print(time.strftime("%H:%M:%S"), m, flush=True)
    server._place_cache[(LAT, LON)] = PLACE
    t0 = time.monotonic()
    data = server.build_scan(job, out=tmp)
    data.pop("key", None)
    shutil.rmtree(OUT / "crops", ignore_errors=True)
    shutil.copytree(tmp / "crops", OUT / "crops")
    for f in ("aerial.jpg", "heat.png", "low.png"):
        if (tmp / f).exists():
            shutil.copy2(tmp / f, OUT / f)
        elif (OUT / f).exists():
            (OUT / f).unlink()
    (OUT / "data.js").write_text("// Built by api/build_example.py. Do not edit by hand.\nwindow.DEMO = "
                                 + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"example: {len(data['sites'])} places {data['groups']} in {time.monotonic() - t0:.0f} s -> {OUT}")


if __name__ == "__main__":
    main()

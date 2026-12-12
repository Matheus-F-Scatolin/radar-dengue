"""Rebuild the demo's bundled example (Venda Nova, BH) with the same code the server uses for any point.

Run:  .venv/bin/python -I api/build_example.py
Writes demo/shared/: data.js (window.DEMO), aerial.jpg, aerial-entry.jpg, heat.png, low.png, crops/. The example
is a fixed, public test point (scanner/README.md), not anyone's shared location, so it is not rounded.
`--entry-only` writes aerial-entry.jpg from the aerial.jpg already there, and nothing else.
"""
import json
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server  # noqa: E402

LAT, LON, R = -19.8165, -43.9555, 500
PLACE = dict(name="Venda Nova", city="Belo Horizonte", state="MG")
OUT = server.DEMO / "shared"
# The start screen's copy of aerial.jpg (demo/app.js, setAerial): the screen shows the image under
# grayscale(.6) brightness(.55) blur(2px). This copy has the grayscale and brightness baked in (style.css then
# applies only the blur), and at 720 px under that blur it looks the same as the 2048 px image: ~76 KB, not 1.4 MB.
ENTRY_PX, ENTRY_Q = 720, 50


def write_entry_copy(src=OUT / "aerial.jpg", dst=OUT / "aerial-entry.jpg"):
    im = cv2.resize(cv2.imread(str(src)), (ENTRY_PX, ENTRY_PX), interpolation=cv2.INTER_AREA).astype(np.float32)
    g = np.array([0.0722, 0.7152, 0.2126], np.float32)   # luminance weights, BGR; CSS grayscale() uses these
    im = (0.4 * im + 0.6 * (im @ g)[..., None]) * 0.55     # grayscale(.6), then brightness(.55), in sRGB as CSS does
    cv2.imwrite(str(dst), np.clip(np.round(im), 0, 255).astype(np.uint8),
                [cv2.IMWRITE_JPEG_QUALITY, ENTRY_Q, cv2.IMWRITE_JPEG_OPTIMIZE, 1])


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
    write_entry_copy()
    (OUT / "data.js").write_text("// Built by api/build_example.py. Do not edit by hand.\nwindow.DEMO = "
                                 + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"example: {len(data['sites'])} places {data['groups']} in {time.monotonic() - t0:.0f} s -> {OUT}")


if __name__ == "__main__":
    if "--entry-only" in sys.argv[1:]:
        write_entry_copy()
    else:
        main()

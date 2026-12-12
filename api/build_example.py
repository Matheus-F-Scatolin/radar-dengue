"""Rebuild the demo's bundled example (Venda Nova, BH) with the same code the server uses for any point.

Run:  .venv/bin/python -I api/build_example.py
Writes demo/shared/: data.js (window.DEMO), aerial.jpg, aerial-entry.jpg, aerial-2k.jpg, heat.png, low.png, crops/.
The example is a fixed, public test point (scanner/README.md), not anyone's shared location, so it is not rounded.
`--copies-only` (or the older `--entry-only`) writes aerial-entry.jpg and aerial-2k.jpg from the aerial.jpg
already there, and nothing else. data.js carries "built", the day of the rebuild: the demo shows it as
"Exemplo salvo em <data>" while the example is open and dates the example's plan and reports with it.
After a rebuild, update the example's counts in demo/index.html (tests/test_demo_page.py checks them).
"""
import datetime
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
# The phones' copy, aerial-2k.jpg (demo/app.js, aerialUrl), as live scans have one. Live scans' aerial.jpg is
# 4096 px and their copy 2048 px; the example's aerial.jpg is 2048 px already, so its copy is 1536 px: 0.8 MB
# instead of 1.4 MB, 9 MB decoded instead of 16. Resized from aerial.jpg: no new imagery.
SMALL_PX, SMALL_Q = 1536, 82


def write_entry_copy(src=OUT / "aerial.jpg", dst=OUT / "aerial-entry.jpg"):
    im = cv2.resize(cv2.imread(str(src)), (ENTRY_PX, ENTRY_PX), interpolation=cv2.INTER_AREA).astype(np.float32)
    g = np.array([0.0722, 0.7152, 0.2126], np.float32)   # luminance weights, BGR; CSS grayscale() uses these
    im = (0.4 * im + 0.6 * (im @ g)[..., None]) * 0.55     # grayscale(.6), then brightness(.55), in sRGB as CSS does
    cv2.imwrite(str(dst), np.clip(np.round(im), 0, 255).astype(np.uint8),
                [cv2.IMWRITE_JPEG_QUALITY, ENTRY_Q, cv2.IMWRITE_JPEG_OPTIMIZE, 1])


def write_small_copy(src=OUT / "aerial.jpg", dst=OUT / "aerial-2k.jpg"):
    im = cv2.imread(str(src))
    if im.shape[0] > SMALL_PX:
        im = cv2.resize(im, (SMALL_PX, SMALL_PX), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(dst), im, [cv2.IMWRITE_JPEG_QUALITY, SMALL_Q, cv2.IMWRITE_JPEG_OPTIMIZE, 1])


def main():
    tmp = server.CACHE / "_example"
    shutil.rmtree(tmp, ignore_errors=True)
    job = server.Job("example", LAT, LON, R)
    job.on_log = lambda m: print(time.strftime("%H:%M:%S"), m, flush=True)
    server._place_cache[(LAT, LON)] = PLACE
    t0 = time.monotonic()
    data = server.build_scan(job, out=tmp)
    data.pop("key", None)
    data = {"built": datetime.date.today().isoformat(), **data}
    shutil.rmtree(OUT / "crops", ignore_errors=True)
    shutil.copytree(tmp / "crops", OUT / "crops")
    for f in ("aerial.jpg", "heat.png", "low.png"):
        if (tmp / f).exists():
            shutil.copy2(tmp / f, OUT / f)
        elif (OUT / f).exists():
            (OUT / f).unlink()
    write_entry_copy()
    write_small_copy()
    (OUT / "data.js").write_text("// Built by api/build_example.py. Do not edit by hand.\nwindow.DEMO = "
                                 + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"example: {len(data['sites'])} places {data['groups']} in {time.monotonic() - t0:.0f} s -> {OUT}")


if __name__ == "__main__":
    if "--copies-only" in sys.argv[1:] or "--entry-only" in sys.argv[1:]:
        write_entry_copy()
        write_small_copy()
    else:
        main()

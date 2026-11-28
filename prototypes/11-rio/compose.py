"""Prototype 11 ("Rio"): joins the rendered shots into rio.mp4, poster.jpg and film.json.

  python3 rio.py compose            the film, from frames/
  python3 rio.py preview            (after rendering previews) preview.mp4, from frames_preview/

A shot with a clay pass opens on it, then a slanted line wipes across and leaves the final render behind.
film.json holds when each shot starts and ends, in seconds; index.html times its copy from it.
Needs ffmpeg on the PATH.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sequence as SEQ  # noqa: E402

PREVIEW = "--preview" in sys.argv
FR = HERE / ("frames_preview" if PREVIEW else "frames")
STEP = 4 if PREVIEW else 1
POSTER = ("ring", 90)


def ease(t):
    return t * t * (3 - 2 * t)


def frame(shot, k):
    final = cv2.imread(str(FR / "final" / shot["name"] / f"{k:04d}.png"))
    hold = shot["clay"]
    if PREVIEW or not hold or k > hold + SEQ.WIPE or final is None:
        return final
    clay = cv2.imread(str(FR / "clay" / shot["name"] / f"{k:04d}.png"))
    if clay is None:
        return final
    if k <= hold:
        return clay
    h, w = final.shape[:2]
    t = ease((k - hold) / (SEQ.WIPE + 1))
    slant = 0.18 * h
    edge = -slant + (w + 2 * slant) * t
    d = np.arange(w)[None, :] + (np.arange(h)[:, None] / h - 0.5) * slant * 2 - edge
    m = np.clip(0.5 - d / 3.0, 0, 1)[..., None]                       # final on the left of the line
    glow = np.exp(-(d / 5.0) ** 2)[..., None] * 255 + np.exp(-(np.abs(d) / 60.0))[..., None] * 60
    return np.clip(final * m + clay * (1 - m) + glow, 0, 255).astype(np.uint8)


def main():
    out = HERE / ("preview.mp4" if PREVIEW else "rio.mp4")
    ff, done, missing, meta, t0 = None, 0, [], [], 0.0
    for shot in SEQ.SHOTS:
        got = 0
        for k in range(1, shot["frames"] + 1, STEP):
            img = frame(shot, k)
            if img is None:
                missing.append((shot["name"], k))
                continue
            if ff is None:
                h, w = img.shape[:2]
                ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}",
                                       "-r", str(SEQ.FPS / STEP), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "23",
                                       "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
            ff.stdin.write(img.tobytes())
            got += 1
            if not PREVIEW and (shot["name"], k) == POSTER:
                cv2.imwrite(str(HERE / "poster.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
        dur = got * STEP / SEQ.FPS
        meta.append({"name": shot["name"], "start": round(t0, 3), "end": round(t0 + dur, 3)})
        t0 += dur
        done += got
    if ff is None:
        sys.exit("no frames found in " + str(FR))
    ff.stdin.close()
    ff.wait()
    if not PREVIEW:
        (HERE / "film.json").write_text(json.dumps({"fps": SEQ.FPS, "duration": round(t0, 3), "shots": meta}, indent=1))
    print("frames:", done, "missing:", len(missing), missing[:5], "->", out.name, round(out.stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()

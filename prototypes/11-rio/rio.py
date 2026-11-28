#!/usr/bin/env python3
"""Prototype 11 ("Rio"): the one command for the film. Run it with any Python 3, from anywhere.

  python3 rio.py data                    download the relief and the map (prep.py; about a minute, then cached)
  python3 rio.py textures                download the CC0 textures (get_textures.py)
  python3 rio.py world                   build world.blend from scene/*.py (about 20 s)
  python3 rio.py film                    lay the shots on it: rio.blend (seconds)
  python3 rio.py still <shot> <frame>    render one frame of a shot and print where it is
  python3 rio.py preview [shot ...]      quick animatic: preview.mp4
  python3 rio.py render [shot ...]       render what changed, final and clay pass
  python3 rio.py compose                 rio.mp4, poster.jpg, film.json
  python3 rio.py all                     world, film, render, compose
  python3 rio.py open                    open rio.blend in Blender

The usual loops:
  a shot's flight or camera   edit shots/<name>.py        -> film, still <name> 60, then render <name>, compose
  the film's order or length  edit sequence.py            -> film, render, compose
  how the world looks         edit scene/<part>.py        -> world, film, still ..., then render, compose
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
PY = str(HERE.parents[1] / ".venv" / "bin" / "python")
QUIET = ("frame ", "shot ", "saved", "buildings", "trees", "near trees", "cars", "christ", "boats", "Traceback", "  File", "Error")


def blender(script, *args, blend=None, factory=False):
    cmd = [BLENDER, "-b"] + ([str(HERE / blend)] if blend else []) + (["--factory-startup"] if factory else []) + ["--python", str(HERE / script)]
    if args:
        cmd += ["--", *args]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    failed = False
    for line in p.stdout:
        if line.startswith(QUIET) or "Error" in line.split(":")[0]:
            print(line, end="", flush=True)
            failed = failed or line.startswith("Traceback")
    if p.wait() or failed:
        sys.exit(f"{script} failed")


def venv(script, *args):
    subprocess.run([PY, "-I", str(HERE / script), *args], check=True)


def render(shots, preview=False):
    extra = (["--shots", ",".join(shots)] if shots else []) + (["--preview"] if preview else [])
    blender("render.py", "--pass", "final", *extra, blend="rio.blend")
    if not preview:
        blender("render.py", "--pass", "clay", *extra, blend="rio.blend")


def main():
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else "help"), sys.argv[2:]
    if cmd == "data":
        venv("prep.py")
    elif cmd == "textures":
        venv("get_textures.py")
    elif cmd == "world":
        blender("build_world.py", factory=True)
    elif cmd == "film":
        blender("build_film.py", blend="world.blend")
    elif cmd == "still":
        shot, k = args[0], args[1]
        blender("render.py", "--pass", args[2] if len(args) > 2 else "final", "--shots", shot, "--frames", k, "--preview", blend="rio.blend")
        print(HERE / "frames_preview" / (args[2] if len(args) > 2 else "final") / shot / f"{int(k):04d}.png")
    elif cmd == "preview":
        render(args, preview=True)
        venv("compose.py", "--preview")
    elif cmd == "render":
        render(args)
    elif cmd == "compose":
        venv("compose.py")
    elif cmd == "all":
        blender("build_world.py", factory=True)
        blender("build_film.py", blend="world.blend")
        render([])
        venv("compose.py")
    elif cmd == "open":
        subprocess.run(["open", "-a", "Blender", str(HERE / "rio.blend")], check=True)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

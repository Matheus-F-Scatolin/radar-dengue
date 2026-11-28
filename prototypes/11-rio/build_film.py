"""Prototype 11 ("Rio"): lays the shots of sequence.py onto world.blend and saves rio.blend.

  python3 rio.py film         (or: Blender -b world.blend --python build_film.py)

Each shot is shots/<name>.py with `animate(rig)` (see shots/rig.py). This step takes seconds: change a shot,
run it, look at a still (`python3 rio.py still <shot> <frame>`).
"""
import importlib
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
if not bpy.data.filepath.endswith("world.blend"):
    bpy.ops.wm.open_mainfile(filepath=str(HERE / "world.blend"))

from scene import common  # noqa: E402
from shots.rig import Rig  # noqa: E402
import sequence as SEQ  # noqa: E402

scene = common.scene
# what the rig expects on the mosquito: a focus target, each wing's folded pose, two ghost fans a wing
focus = bpy.data.objects.new("Focus", None)
common.C_HERO.objects.link(focus)
for w in (bpy.data.objects["WingL"], bpy.data.objects["WingR"]):
    w.rotation_mode = "ZYX"
    w["rest"] = list(w.rotation_euler)
    for k in (1, 2):
        g = w.copy()
        common.C_HERO.objects.link(g)
        g["wing"], g["phase"] = w.name, k

Rig.place = staticmethod(common.place)
scene.frame_start, scene.frame_end = 1, SEQ.total()
for s in SEQ.SHOTS:
    first, last = SEQ.spans()[s["name"]]
    rig = Rig(s["name"], first, s["frames"])
    importlib.import_module("shots." + s["name"]).animate(rig)
    assert rig.cam is not None, f"shot {s['name']} made no camera"
    print("shot", s["name"], first, last, flush=True)
scene.camera = scene.timeline_markers[SEQ.SHOTS[0]["name"]].camera
common.C_LABELS.hide_render = True
bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "rio.blend"))
print("saved rio.blend", flush=True)

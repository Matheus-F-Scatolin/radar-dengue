"""Prototype 11 ("Rio"): renders shots of rio.blend with EEVEE, as the final pass or the clay pass.

  python3 rio.py render [shot ...]        every shot, or the ones named: final pass and clay pass
  python3 rio.py preview [shot ...]       quarter of the frames at half size, for a quick animatic
  python3 rio.py still <shot> <frame>     one frame of a shot (frames inside a shot count from 1)

Direct: Blender -b rio.blend --python render.py -- --pass final|clay [--shots a,b] [--frames 1,40] [--preview]

Frames land in frames/<pass>/<shot>/NNNN.png. Each folder keeps a stamp of what it was rendered from (the shot's
file, the rig, the world's modules, the settings): when any of that changes the folder is rendered again, and
otherwise existing frames are kept, so a stopped render can be started again.
The clay pass swaps every material for grey clay, lights the scene like a studio and shows the labels.
"""
import hashlib
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sequence as SEQ  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def opt(name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


PASS = opt("--pass", "final")
PREVIEW = "--preview" in argv
ONLY = opt("--frames")
names = [s for s in (opt("--shots") or "").split(",") if s] or [s["name"] for s in SEQ.SHOTS]
RES = (SEQ.RES[0] // 2, SEQ.RES[1] // 2) if PREVIEW else SEQ.RES
SAMPLES = 8 if PREVIEW else (SEQ.CLAY_SAMPLES if PASS == "clay" else SEQ.SAMPLES)
STEP = 4 if PREVIEW else 1
ROOT = HERE / ("frames_preview" if PREVIEW else "frames") / PASS

scene = bpy.context.scene
r = scene.render
r.engine = "BLENDER_EEVEE"
r.resolution_x, r.resolution_y, r.resolution_percentage = RES[0], RES[1], 100
r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGB"
e = scene.eevee
e.taa_render_samples = SAMPLES
e.use_raytracing, e.ray_tracing_method = True, "SCREEN"
e.use_shadows, e.use_fast_gi = True, True
r.use_motion_blur = False
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
labels = bpy.data.collections["Labels"]
sun = bpy.data.objects["Sun"]


def stamp(shot):
    h = hashlib.sha1(repr((shot, RES, SAMPLES, PASS)).encode())
    files = [HERE / "shots" / f"{shot['name']}.py", HERE / "shots" / "rig.py", HERE / "render.py", HERE / "build_world.py",
             HERE / "build_film.py", HERE / "data" / "terrain.npz", HERE / "data" / "osm.json"] + sorted((HERE / "scene").glob("*.py"))
    for f in files:
        h.update(f.read_bytes())
    h.update(repr((SEQ.FPS, SEQ.SUN_AZ_DEG, SEQ.SUN_EL_DEG, SEQ.MOSQ, SEQ.PLACES)).encode())
    return h.hexdigest()


if PASS == "clay":
    clay = bpy.data.materials.new("Clay")
    clay.use_nodes = True
    b = clay.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = (0.50, 0.50, 0.50, 1), 0.85
    keep = {o.name for o in labels.all_objects}
    for o in bpy.data.objects:
        if o.name in keep or o.type not in ("MESH", "CURVE"):
            continue
        if not o.data.materials:
            o.data.materials.append(clay)
        for i in range(len(o.data.materials)):
            o.data.materials[i] = clay
        if o.type == "LIGHT" and o is not sun:
            o.hide_render = True
    for o in bpy.data.objects:
        if o.type == "LIGHT" and o is not sun:
            o.hide_render = True
    labels.hide_render = False
    w = scene.world.node_tree
    w.nodes.clear()
    bg1, bg2 = w.nodes.new("ShaderNodeBackground"), w.nodes.new("ShaderNodeBackground")
    bg1.inputs[0].default_value, bg1.inputs[1].default_value = (0.75, 0.75, 0.78, 1), 0.7      # what lights the clay
    bg2.inputs[0].default_value, bg2.inputs[1].default_value = (0.055, 0.055, 0.06, 1), 1.0    # what the camera sees
    lp, mx, out = w.nodes.new("ShaderNodeLightPath"), w.nodes.new("ShaderNodeMixShader"), w.nodes.new("ShaderNodeOutputWorld")
    w.links.new(lp.outputs["Is Camera Ray"], mx.inputs[0])
    w.links.new(bg1.outputs[0], mx.inputs[1])
    w.links.new(bg2.outputs[0], mx.inputs[2])
    w.links.new(mx.outputs[0], out.inputs[0])
    sun.data.energy, sun.data.color = 1.3, (1, 1, 1)
    sun.rotation_euler = (0.75, 0.0, 2.2)
    scene.view_settings.view_transform, scene.view_settings.look = "Standard", "None"
    for cam in bpy.data.cameras:
        cam.dof.use_dof = False


def place_labels(shot, cam):
    cm = cam.matrix_world
    right, up = cm.to_3x3() @ Vector((1, 0, 0)), cm.to_3x3() @ Vector((0, 1, 0))
    half = math.tan(cam.data.angle / 2)
    for o in labels.objects:
        if "shot" not in o:
            continue
        if o["shot"] != shot:
            o.scale = (0, 0, 0)
            continue
        a = bpy.data.objects[o["follow"]].matrix_world.translation.copy() if "follow" in o else Vector(o["anchor"])
        s = (a - cm.translation).length * half * 0.021        # one size on screen, whatever the distance
        o.rotation_mode = "QUATERNION"
        o.rotation_quaternion = cm.to_quaternion()
        o.location = a + (right * 1.2 + up * 2.0) * s
        o.scale = (s, s, s)


spans = SEQ.spans()
for shot in SEQ.SHOTS:
    name = shot["name"]
    if name not in names:
        continue
    count = shot["frames"] if PASS == "final" else (shot["clay"] + SEQ.WIPE if shot["clay"] else 0)
    if PREVIEW and PASS == "clay":
        count = 0
    if not count:
        continue
    out = ROOT / name
    out.mkdir(parents=True, exist_ok=True)
    st = stamp(shot)
    mark = out / "stamp.txt"
    if not mark.exists() or mark.read_text() != st:
        for p in out.glob("*.png"):
            p.unlink()
        mark.write_text(st)
    for c in SEQ.ONLY_IN_SHOT:
        bpy.data.collections[c].hide_render = PASS == "clay" or c not in shot.get("show", [])
    local = [int(v) for v in ONLY.split(",")] if ONLY else list(range(1, count + 1, STEP))
    cam = scene.timeline_markers[name].camera
    for k in local:
        path = out / f"{k:04d}.png"
        if path.exists() and not ONLY:
            continue
        scene.frame_set(spans[name][0] + k - 1)
        scene.camera = cam
        if PASS == "clay":
            place_labels(name, cam)
            bpy.context.view_layer.update()
        r.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        print("frame", name, k, flush=True)

"""Runs INSIDE Blender: a design preview from real meshes. Stills and a video of the machine running.

Usage: blender -b --factory-startup -P render_motion.py -- scene.json outdir
scene: parts [{id, stl, colour, pose, inlay: [[colour, stl]]}], frames [{id: 4x4}], stills {name: {frame, azim, elev, only?, scale?}},
       video: bool, res, samples, backdrop
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

scene_file, outdir = (Path(x) for x in sys.argv[sys.argv.index("--") + 1:][:2])
spec = json.loads(scene_file.read_text(encoding="utf8"))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
U = 0.1                                            # Blender units per millimetre


def linear(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*[x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c], 1.0)


mats = {}


def material(colour, rough=0.5):
    if (colour, rough) not in mats:
        m = bpy.data.materials.new(colour)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = linear(colour)
        b.inputs["Roughness"].default_value = rough
        mats[colour, rough] = m
    return mats[colour, rough]


def load(stl, colour, lift=0.0):
    bpy.ops.wm.stl_import(filepath=stl)
    o = bpy.context.object
    o.data.materials.clear()
    o.data.materials.append(material(colour))
    return o


S = Matrix.Scale(U, 4)
obs = {}
for p in spec["parts"]:
    obs[p["id"]] = [(load(p["stl"], p["colour"]), Matrix(p["pose"]), 0.0)]
    for c, stl in p.get("inlay", []):
        # an inlay is flush with the surface; lift it by a hair so that the renderer shows it
        obs[p["id"]].append((load(stl, c), Matrix(p["pose"]) @ Matrix.Translation((0, 0, -0.15)), 0.0))


def pose(frame):
    for pid, items in obs.items():
        d = Matrix(frame[pid]) if pid in frame else Matrix.Identity(4)
        for o, home, _ in items:
            o.matrix_world = S @ d @ home


pose(spec["frames"][0])
bpy.context.view_layer.update()


def corners(ids=None):
    return [o.matrix_world @ Vector(c) for k, items in obs.items() if not ids or k in ids for o, _, _ in items[:1] for c in o.bound_box]


pts = corners()
lo, hi = Vector(map(min, *pts)), Vector(map(max, *pts))
mid, size = (lo + hi) / 2, max(hi - lo)
bpy.ops.mesh.primitive_plane_add(size=size * 60, location=(mid.x, mid.y, lo.z - 0.02))
bpy.context.object.data.materials.append(material(spec.get("floor", "#d9c7a8"), 0.8))
floor = bpy.context.object
wall = None
if spec.get("backdrop", True):
    bpy.ops.mesh.primitive_plane_add(size=size * 60, location=(mid.x, hi.y + size * 0.35, mid.z), rotation=(math.pi / 2, 0, 0))
    wall = bpy.context.object
    wall.data.materials.append(material(spec.get("wall", "#b9c9cf"), 0.9))
for loc, e, sz in (((-0.5, -1.3, 1.2), 9.0, 0.6), ((0.9, -1.4, 0.4), 4.0, 1.0)):
    la = bpy.data.lights.new("a", "AREA")
    la.size, la.energy = size * sz, e * size * size
    o = bpy.data.objects.new("a", la)
    o.location = mid + Vector(loc) * size
    o.rotation_euler = (mid - o.location).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(o)
w = bpy.data.worlds.new("w")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.4
sc.world = w
cam = bpy.data.cameras.new("c")
cam.lens, cam.clip_end = 60, size * 100
co = bpy.data.objects.new("c", cam)
sc.collection.objects.link(co)
sc.camera = co
sc.render.engine = "BLENDER_EEVEE"
sc.eevee.taa_render_samples = spec.get("samples", 16)
sc.view_settings.view_transform = "Standard"
sc.view_settings.exposure = 0.55
sc.render.resolution_x, sc.render.resolution_y = spec["res"]


def aim(azim, elev, ids=None, pad=1.1):
    a, e = math.radians(azim), math.radians(elev)
    back = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
    co.rotation_euler = back.to_track_quat("Z", "Y").to_euler()
    bpy.context.view_layer.update()
    q = corners(ids)
    c = sum(q, Vector()) / len(q)
    loc, _ = co.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), [x for p in q for x in c + (p - c) * pad])
    co.location = loc


def shot(path):
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


outdir.mkdir(parents=True, exist_ok=True)
for name, s in spec.get("stills", {}).items():
    pose(spec["frames"][s.get("frame", 0)])
    ids = set(s.get("only", []))
    for k, items in obs.items():
        for o, _, _ in items:
            o.hide_render = bool(ids) and k not in ids
    floor.hide_render = bool(ids)
    if wall:
        wall.hide_render = math.sin(math.radians(s.get("azim", -104))) > 0
    aim(s.get("azim", -104), s.get("elev", 12), set(s.get("focus", [])) or ids, 1.25 if s.get("focus") else 1.1)
    shot(outdir / f"{name}.png")
for items in obs.values():
    for o, _, _ in items:
        o.hide_render = False
floor.hide_render = False
if wall:
    wall.hide_render = False
if spec.get("video"):
    v = spec["video"]
    sc.render.resolution_x, sc.render.resolution_y = v.get("res", [960, 540])
    sc.eevee.taa_render_samples = v.get("samples", 8)
    pose(spec["frames"][0])
    aim(v.get("azim", -104), v.get("elev", 12), None, 1.12)
    (outdir / "frames").mkdir(exist_ok=True)
    for i, f in enumerate(v["order"]):
        pose(spec["frames"][f])
        shot(outdir / "frames" / f"{i:05d}.png")

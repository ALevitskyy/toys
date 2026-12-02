"""Runs INSIDE Blender (5.1): builds the scene, renders step frames and stills, saves the .blend.

Usage: blender -b --factory-startup -P render_scene.py -- scene.json outdir
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

scene_file, outdir = (Path(x) for x in sys.argv[sys.argv.index("--") + 1:][:2])
spec = json.loads(scene_file.read_text(encoding="utf8"))
mode = spec.get("mode", "full")
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = "METRIC"
sc.unit_settings.scale_length = 0.001
sc.unit_settings.length_unit = "MILLIMETERS"


def linear(hex_):
    c = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*[x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c], 1.0)


def material(name, colour):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = linear(colour)
    b.inputs["Roughness"].default_value = 0.45
    m.diffuse_color = linear(colour)
    return m


obs, lo, hi = {}, Vector((1e9,) * 3), Vector((-1e9,) * 3)
for p in spec["parts"]:
    bpy.ops.wm.stl_import(filepath=p["stl"])
    o = bpy.context.object
    o.name = p["id"]
    o.data.name = p["id"]
    o.data.materials.clear()
    o.data.materials.append(material(p["id"], p["colour"]))
    o.matrix_world = Matrix(p["pose"])
    o["toy_part_id"], o["toy_mesh_hash"] = p["id"], p["hash"]
    obs[p["id"]] = o
    bpy.context.view_layer.update()
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        lo, hi = Vector(map(min, lo, w)), Vector(map(max, hi, w))
sc["toy_spec"] = json.dumps({k: spec[k] for k in ("toy", "template", "params")})
bpy.ops.wm.save_as_mainfile(filepath=str(outdir / "toy.blend"), compress=True)     # clean file for editing
if mode == "blend":
    sys.exit(0)

size = max(hi - lo)
centre = (lo + hi) / 2
bpy.ops.mesh.primitive_plane_add(size=size * 60, location=(centre.x, centre.y, lo.z - 0.2))
floor = bpy.context.object
floor.name = "floor"
floor.data.materials.append(material("floor", "#f2efe9"))
for loc, energy, sz in (((1.2, -1.6, 2.2), 5.0, 1.6), ((-2.0, -0.8, 1.6), 2.2, 2.4), ((0.2, 2.0, 1.8), 1.6, 2.0)):
    light = bpy.data.lights.new("area", "AREA")
    light.size = size * sz
    light.energy = energy * size * size * 5.2
    lo_ = bpy.data.objects.new("area", light)
    lo_.location = centre + Vector(loc) * size
    lo_.rotation_euler = (centre - lo_.location).to_track_quat("-Z", "Y").to_euler()
    sc.collection.objects.link(lo_)
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.93, 1, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.35
sc.world = world
cam = bpy.data.cameras.new("cam")
cam.clip_end, cam.clip_start = size * 100, size * 0.01
cam.lens = 60
co = bpy.data.objects.new("cam", cam)
sc.collection.objects.link(co)
sc.camera = co
sc.render.engine = "BLENDER_EEVEE"
sc.eevee.taa_render_samples = spec.get("samples", 12)
sc.view_settings.view_transform = "Standard"
sc.view_settings.exposure = 0.45
sc.render.resolution_x, sc.render.resolution_y = spec["res"]
sc.render.image_settings.file_format = "PNG"
home = {k: o.matrix_world.copy() for k, o in obs.items()}


def corners(o, m):
    return [m @ Vector(c) for c in o.bound_box]


def frame(points, azim=-62, elev=32, pad=1.12):
    a, e = math.radians(azim), math.radians(elev)
    co.rotation_euler = (Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))).to_track_quat("Z", "Y").to_euler()
    mid = sum(points, Vector()) / len(points)
    pts = [mid + (p - mid) * pad for p in points]
    bpy.context.view_layer.update()
    loc, _ = co.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), [x for p in pts for x in p])
    co.location = loc


def route(step):
    """Waypoints from outside to the final pose. Long first approaches are shortened so they stay in view."""
    pts, pos = [Vector((0, 0, 0))], Vector((0, 0, 0))
    segs = [Vector(s) for s in step["removal"] if not isinstance(s, dict)]      # small turns are not animated
    for i, s in enumerate(segs):
        last = i == len(segs) - 1
        pos = pos + (s if not last or s.length < size * 0.9 else s.normalized() * size * 0.9)
        pts.append(pos.copy())
    return pts[::-1]


def along(pts, t):
    t = t * t * (3 - 2 * t)
    lens = [(b - a).length for a, b in zip(pts, pts[1:])]
    d = t * sum(lens)
    for a, b, n in zip(pts, pts[1:], lens):
        if d <= n or n == lens[-1] and b is pts[-1]:
            return a.lerp(b, min(1, d / n) if n else 1)
        d -= n
    return pts[-1]


def drop_floor(points):
    floor.location.z = min([lo.z] + [p.z for p in points]) - 0.2


def render(path):
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def place(pid, off):
    obs[pid].matrix_world = Matrix.Translation(off) @ home[pid]


final = [c for k, o in obs.items() for c in corners(o, home[k])]
(outdir / "frames").mkdir(parents=True, exist_ok=True)
# exploded and finished stills
shown, offset = [], {}
for s in spec["steps"]:
    r = route(s)
    d = (r[-2] if len(r) > 1 else Vector((0, 0, 0)))
    offset[s["part"]] = d
pts = []
rank = {}
for s in spec["steps"]:
    d = offset[s["part"]]
    key = tuple(round(x, 2) for x in d.normalized()) if d.length else (0, 0, 0)
    rank[key] = rank.get(key, 0)
    base = obs[s["part"]]
    off = d.normalized() * (size * 0.25 + rank[key] * size * 0.16) if d.length else d
    overlap = any(abs((home[s["part"]].translation - home[q].translation).x) < 8 and abs(
        (home[s["part"]].translation - home[q].translation).y) < 8 for q in shown if offset[q].length)
    rank[key] += 1 if overlap else 0
    place(s["part"], off)
    shown.append(s["part"])
    bpy.context.view_layer.update()
    pts += corners(base, base.matrix_world)
frame(pts)
drop_floor(pts)
render(outdir / "exploded.png")
for k in obs:
    obs[k].matrix_world = home[k]
frame(final)
drop_floor(final)
render(outdir / "finished.png")
if mode == "full":
    n, hold = spec["frames_per_step"], spec["hold"]
    index, timeline = 0, []
    for o in obs.values():
        o.hide_render = True
    done = []
    for i, s in enumerate(spec["steps"]):
        pid = s["part"]
        obs[pid].hide_render = False
        r = route(s)
        view = [c for q in done + [pid] for c in corners(obs[q], home[q])]
        view += [c + p for p in r for c in corners(obs[pid], home[pid])]
        frame(view + final)
        drop_floor(view)
        for f in range(n if len(r) > 1 else 1):
            place(pid, along(r, (f + 1) / n) if len(r) > 1 else Vector((0, 0, 0)))
            render(outdir / "frames" / f"{index:05d}.png")
            timeline.append([index, i, 1])
            index += 1
        obs[pid].matrix_world = home[pid]
        timeline[-1][2] += hold
        done.append(pid)
    turn = spec["turntable"]
    drop_floor(final)
    for f in range(turn):
        frame(final, azim=-62 + 360 * f / turn, pad=1.2)
        render(outdir / "frames" / f"{index:05d}.png")
        timeline.append([index, len(spec["steps"]), 1])
        index += 1
    (outdir / "timeline.json").write_text(json.dumps(timeline))

"""Runs INSIDE Blender: four views of the open file, for visual review. Usage: blender -b x.blend -P shots.py -- outdir"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

out = Path(sys.argv[sys.argv.index("--") + 1])
out.mkdir(parents=True, exist_ok=True)
sc = bpy.context.scene
bpy.context.view_layer.update()
obs = [o for o in sc.objects if o.type == "MESH" and o.name != "floor"]
pts = [o.matrix_world @ Vector(c) for o in obs for c in o.bound_box]
size = max((max(p[i] for p in pts) - min(p[i] for p in pts)) for i in range(3))
cam = bpy.data.cameras.new("shot")
cam.clip_end = size * 100
co = bpy.data.objects.new("shot", cam)
sc.collection.objects.link(co)
sc.camera = co
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"
sc.display.shading.color_type = "MATERIAL"
sc.display.shading.show_cavity = True
sc.display.shading.show_shadows = True
sc.render.film_transparent = False
sc.render.resolution_x, sc.render.resolution_y = 800, 600
sc.render.image_settings.file_format = "PNG"
mid = sum(pts, Vector()) / len(pts)
for name, az, el in (("iso", -60, 30), ("front", -90, 2), ("top", -90, 89), ("back", 120, 30)):
    a, e = math.radians(az), math.radians(el)
    co.rotation_euler = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e))).to_track_quat("Z", "Y").to_euler()
    bpy.context.view_layer.update()
    fit = [x for p in pts for x in (mid + (p - mid) * 1.15)]
    co.location, _ = co.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), fit)
    sc.render.filepath = str(out / f"{name}.png")
    bpy.ops.render.render(write_still=True)

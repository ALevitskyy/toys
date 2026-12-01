"""Runs INSIDE Blender: dumps what the user may have edited. Usage: blender -b toy.blend -P extract.py -- outdir"""
import json
import sys
from pathlib import Path

import bpy

out = Path(sys.argv[sys.argv.index("--") + 1])
out.mkdir(parents=True, exist_ok=True)
deps = bpy.context.evaluated_depsgraph_get()
parts = []


def srgb(c):
    v = [12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055 for x in c[:3]]
    return "#" + "".join(f"{round(255 * min(1, max(0, x))):02x}" for x in v)


for i, o in enumerate(x for x in bpy.data.objects if x.type == "MESH" and x.name != "floor"):
    ev = o.evaluated_get(deps)              # modifiers applied
    me = ev.to_mesh()
    me.calc_loop_triangles()
    loc, rot, scale = o.matrix_world.decompose()
    verts = [[v.co.x * scale.x, v.co.y * scale.y, v.co.z * scale.z] for v in me.vertices]
    faces = [list(t.vertices) for t in me.loop_triangles]
    ev.to_mesh_clear()
    rigid = rot.to_matrix().to_4x4()
    rigid.translation = loc
    m = o.active_material
    colour = None
    if m:
        bsdf = m.node_tree.nodes.get("Principled BSDF") if m.node_tree else None
        colour = srgb(bsdf.inputs["Base Color"].default_value if bsdf else m.diffuse_color)
    (out / f"{i}.json").write_text(json.dumps({"v": verts, "f": faces}))
    parts.append({"file": f"{i}.json", "id": o.get("toy_part_id"), "name": o.name, "pose": [list(r) for r in rigid],
                  "scale": list(scale), "colour": colour, "hash": o.get("toy_mesh_hash")})
spec = bpy.context.scene.get("toy_spec")
params = {k[2:]: (v.to_list() if hasattr(v, "to_list") else v) for k, v in bpy.context.scene.items() if k.startswith("p_")}
(out / "extract.json").write_text(json.dumps({"spec": json.loads(spec) if spec else None, "params": params, "parts": parts}))

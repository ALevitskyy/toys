"""Blender 5.1 side panel (press N, tab "Toys"). Started by `toys blender <slug>`; nothing is installed."""
import json
import os
import subprocess
from pathlib import Path

import bpy

PY = os.environ.get("TOYS_PYTHON", "python")
MARK = "toy_issue"


def spec():
    raw = bpy.context.scene.get("toy_spec")
    return json.loads(raw) if raw else None


def toys(*args):
    r = subprocess.run([PY, "-m", "toys.cli", *args], capture_output=True, text=True, encoding="utf8",
                       env={**os.environ, "PYTHONIOENCODING": "utf8"})
    return r.returncode, r.stdout + r.stderr


def load_params():
    s = spec()
    if not s:
        return
    for k, v in s["params"].items():
        if isinstance(v, (int, float, str)) and f"p_{k}" not in bpy.context.scene:
            bpy.context.scene[f"p_{k}"] = v


class TOYS_OT_base:
    bl_options = {"REGISTER"}

    def call(self, *args):
        bpy.ops.wm.save_mainfile()
        code, text = toys(*args)
        t = bpy.data.texts.get("Toys report") or bpy.data.texts.new("Toys report")
        t.clear()
        t.write(text)
        self.report({"INFO"} if code == 0 else {"ERROR"}, "Done" if code == 0 else "See 'Toys report' in the text editor")
        return code


class TOYS_OT_rebuild(TOYS_OT_base, bpy.types.Operator):
    """Rebuild from the sliders. Discards mesh edits"""
    bl_idname, bl_label = "toys.rebuild", "Rebuild from sliders"

    def execute(self, ctx):
        s = spec()
        if self.call("import", s["toy"], "--mode", "params") == 0:
            bpy.ops.wm.open_mainfile(filepath=bpy.data.filepath)
        return {"FINISHED"}


class TOYS_OT_check(TOYS_OT_base, bpy.types.Operator):
    """Check the toy as it is now, including mesh edits, and mark problems"""
    bl_idname, bl_label = "toys.check", "Run checks"

    def execute(self, ctx):
        s = spec()
        self.call("import", s["toy"], "--mode", "diff")
        for o in [o for o in bpy.data.objects if o.name.startswith(MARK)]:
            bpy.data.objects.remove(o)
        rep = Path(bpy.data.filepath).parent / "edit" / "report.json"
        if rep.exists():
            for r in json.loads(rep.read_text(encoding="utf8"))["results"]:
                if r["status"] in ("fail", "unknown", "warn") and r.get("location"):
                    e = bpy.data.objects.new(f"{MARK} {r['check']} {r['subject']}", None)
                    e.empty_display_type, e.empty_display_size, e.show_name = "SPHERE", 4, True
                    part = bpy.data.objects.get(r["subject"])
                    loc = bpy.context.scene.cursor.location.copy()
                    loc.xyz = r["location"]
                    e.location = part.matrix_world @ loc if part and r["check"].startswith(("PR", "SF")) else loc
                    ctx.scene.collection.objects.link(e)
        return {"FINISHED"}


class TOYS_OT_send(TOYS_OT_base, bpy.types.Operator):
    """Write a description of your edits and before/after pictures for the LLM to re-create"""
    bl_idname, bl_label = "toys.send", "Prepare for the LLM"

    def execute(self, ctx):
        self.call("import", spec()["toy"], "--mode", "llm")
        return {"FINISHED"}


class TOYS_OT_freeze(TOYS_OT_base, bpy.types.Operator):
    """Keep your edited meshes as they are. They stop being parametric"""
    bl_idname, bl_label = "toys.freeze", "Keep my mesh (freeze)"

    def execute(self, ctx):
        self.call("import", spec()["toy"], "--mode", "freeze")
        return {"FINISHED"}


class TOYS_PT_panel(bpy.types.Panel):
    bl_label, bl_space_type, bl_region_type, bl_category = "Toys", "VIEW_3D", "UI", "Toys"

    def draw(self, ctx):
        s = spec()
        col = self.layout.column()
        if not s:
            col.label(text="Not a toy file")
            return
        col.label(text=s["toy"])
        for k in s["params"]:
            if f"p_{k}" in ctx.scene:
                col.prop(ctx.scene, f'["p_{k}"]', text=k.replace("_", " "))
        for op in (TOYS_OT_rebuild, TOYS_OT_check, TOYS_OT_send, TOYS_OT_freeze):
            col.operator(op.bl_idname)


CLASSES = (TOYS_OT_rebuild, TOYS_OT_check, TOYS_OT_send, TOYS_OT_freeze, TOYS_PT_panel)


@bpy.app.handlers.persistent
def _loaded(*_):
    load_params()


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.app.handlers.load_post.append(_loaded)
    load_params()


if __name__ == "__main__":
    register()

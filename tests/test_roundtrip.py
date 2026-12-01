"""Blender round trip: every kind of edit comes back, and bad edits are refused."""
import numpy as np
import pytest

from toys import blender, pipeline, roundtrip

pytestmark = pytest.mark.skipif(not blender.available(), reason="Blender 5.1 not installed")

EDITS = {
    "untouched": "",
    "move": "o=bpy.data.objects['ring_4']; o.location.z += 7",
    "stretch": "o=bpy.data.objects['ring_1']\nfor v in o.data.vertices:\n    if v.co.z > 11: v.co.z += 5",
    "colour": "bpy.data.materials['ring_2'].node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value=(0,1,0,1)",
    "slider": "bpy.context.scene['p_rings'] = 3",
    "hole": "import bmesh\no=bpy.data.objects['ring_3']; b=bmesh.new(); b.from_mesh(o.data); b.faces.ensure_lookup_table()\n"
            "bmesh.ops.delete(b, geom=[b.faces[0]], context='FACES'); b.to_mesh(o.data)",
    "unit": "bpy.data.objects['ring_3'].scale=(1000,1000,1000)",
    "shrink": "bpy.data.objects['ring_4'].scale=(0.3,0.3,0.3)",
    "extra": "bpy.ops.mesh.primitive_cube_add(size=10)",
    "deleted": "bpy.data.objects.remove(bpy.data.objects['ring_2'])",
}


@pytest.fixture(scope="module")
def toy(tmp_path_factory):
    root = tmp_path_factory.mktemp("toys")
    b = pipeline.build("ring-stacker", {}, "t", out_root=root)
    roundtrip.save_blend(b)
    return root, (b.dir / "toy.blend").read_bytes()


def edit(toy, code, tmp_path):
    root, pristine = toy
    blend = root / "t" / "toy.blend"
    blend.write_bytes(pristine)
    (root / "t" / "frozen.json").unlink(missing_ok=True)
    f = tmp_path / "edit.py"
    f.write_text("import bpy\n" + code + "\nbpy.ops.wm.save_mainfile()\n", encoding="utf8")
    import subprocess
    subprocess.run([str(blender.BLENDER), "-b", "--factory-startup", "--python-exit-code", "1", str(blend), "-P", str(f)],
                   check=True, capture_output=True)
    return root


def run(toy, name, tmp_path, mode="diff"):
    return roundtrip.import_edit("t", mode, edit(toy, EDITS[name], tmp_path))


def test_untouched_file_reports_nothing(toy, tmp_path):
    d, b = run(toy, "untouched", tmp_path)
    assert d.empty, d


def test_move(toy, tmp_path):
    d, b = run(toy, "move", tmp_path)
    assert d.moved == {"ring_4": {"distance_mm": 7.0, "angle_deg": 0.0}} and not d.reshaped


def test_stretch_is_measured(toy, tmp_path):
    d, b = run(toy, "stretch", tmp_path)
    r = d.reshaped["ring_1"]
    assert abs(r["new_size"][2] - r["old_size"][2] - 5) < 0.01 and r["added_mm3"] > 1000 and r["removed_mm3"] < 1
    assert b.report.verdict == "fail"                      # it now collides with ring_2, and the checks see that


def test_colour(toy, tmp_path):
    d, _ = run(toy, "colour", tmp_path)
    assert d.recoloured["ring_2"]["to"] == "#00ff00"


def test_slider_rebuilds(toy, tmp_path):
    d, b = run(toy, "slider", tmp_path, "params")
    assert d.params["rings"] == {"from": 4, "to": 3} and len(b.assembly.parts) == 4
    pipeline.build("ring-stacker", {}, "t", out_root=toy[0])


@pytest.mark.parametrize("name,why", [("hole", "not closed"), ("unit", "unit mistake")])
def test_bad_edits_are_refused(toy, tmp_path, name, why):
    d, _ = run(toy, name, tmp_path)
    assert any(why in r for r in d.rejected)


@pytest.mark.parametrize("name", ["extra", "deleted"])
def test_structural_edits_cannot_be_frozen(toy, tmp_path, name):
    d, _ = run(toy, name, tmp_path, "freeze")
    assert d.rejected and not (toy[0] / "t" / "frozen.json").exists()


def test_shrinking_a_part_in_blender_triggers_the_choking_check(toy, tmp_path):
    d, b = run(toy, "shrink", tmp_path)
    assert any(r.check == "SF1" and r.subject == "ring_4" and r.status == "fail" for r in b.report.results)


def test_freeze_survives_reload_and_reexpression_must_match(toy, tmp_path):
    d, b = run(toy, "stretch", tmp_path, "freeze")
    again = roundtrip.load("t", toy[0])
    assert abs(again.assembly.part("ring_1").mesh.extents[2] - 27) < 0.01
    plain = pipeline.TEMPLATES["ring-stacker"]
    assert not roundtrip.matches("t", plain.build(plain.Params()), root=toy[0])["accepted"]
    assert roundtrip.matches("t", again.assembly, root=toy[0])["accepted"]
    assert np.isfinite(again.assembly.part("ring_1").mesh.volume)

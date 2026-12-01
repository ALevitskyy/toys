"""Deliberately broken toys. Each must be caught by the check named beside it."""
import numpy as np
import pytest
import trimesh
from build123d import Align, Box, Cone, Cylinder, Pos, Sphere
from shapely.geometry import Point, box

from toys import checks
from toys.geom import from_manifold, manifold, prism, text_sketch, to_polygon, xform
from toys.models import Assembly, FitMatrix, Part, Series, Step

MIN = (Align.CENTER, Align.CENTER, Align.MIN)


def toy(*parts, steps=None, **kw):
    return Assembly("bad", list(parts), steps or [Step(p.id, [(0, 0, 80)]) for p in parts], 6, **kw)


def failures(a):
    return {r.check for r in checks.run(a, "test", {})[0].results if r.status in ("fail", "unknown")}


def block(pid="block", s=(70, 70, 20), **kw):
    return Part(pid, Box(*s, align=MIN), **kw)


def open_mesh():
    m = trimesh.creation.box((70, 70, 20))
    m.apply_translation([0, 0, 10])
    return trimesh.Trimesh(m.vertices, m.faces[:-1], process=False)


def inverted():
    m = trimesh.creation.box((70, 70, 20))
    m.apply_translation([0, 0, 10])
    m.invert()
    return m


def two_bodies():   # the glyph YI as drawn: a stem plus two loose dots
    return from_manifold(prism(to_polygon(text_sketch("Ї", 64)), 14))


def trapped():
    peg = Cylinder(8, 40, align=MIN) + Pos(0, 0, 0) * Cylinder(40, 10, align=MIN)
    host = Pos(0, 0, 25) * Box(110, 110, 80)
    host -= Pos(0, 0, -1) * Cylinder(40.4, 11.4, align=MIN) + Cylinder(8.4, 100, align=MIN)
    host += Pos(0, 0, -15) * Box(110, 110, 14.6, align=MIN)
    return toy(Part("host", Pos(0, 0, 15) * host, pose=xform(z=-15)), Part("peg", peg),
               steps=[Step("host", []), Step("peg", [(0, 0, 120)])])


BAD = {
    "small cube": ("SF1", lambda: toy(block(s=(20, 20, 20)))),
    "thin rod that slips in lengthwise": ("SF1", lambda: toy(block(s=(52, 14, 14)))),
    "loose dots on a letter": ("SF1", lambda: toy(Part("yi", None, mesh_override=two_bodies()))),
    "letter in three pieces": ("PR1c", lambda: toy(Part("yi", None, mesh_override=two_bodies()))),
    "ball too small": ("SF2", lambda: toy(Part("ball", Pos(0, 0, 21) * Sphere(21.2), is_ball=True, supports_ok=True))),
    "undeclared small ball": ("SF2", lambda: toy(Part("ball", Pos(0, 0, 21) * Sphere(21.2), supports_ok=True))),
    "open mesh": ("PR1", lambda: toy(Part("open", None, mesh_override=open_mesh()))),
    "inside-out mesh": ("PR1", lambda: toy(Part("inv", None, mesh_override=inverted()))),
    "too big for the bed": ("PR2", lambda: toy(block(s=(260, 80, 20)))),
    "paper-thin wall": ("PR3", lambda: toy(Part("thin", Box(70, 70, 10, align=MIN) + Box(0.6, 60, 40, align=MIN)))),
    "mushroom overhang": ("PR4", lambda: toy(Part("m", Cylinder(15, 40, align=MIN)
                                                  + Pos(0, 0, 40) * Cylinder(40, 10, align=MIN)))),
    "ball without supports": ("PR4", lambda: toy(Part("b", Pos(0, 0, 27) * Sphere(27.3)
                                                      - Box(99, 99, 9, align=(Align.CENTER, Align.CENTER, Align.MAX))))),
    "hook starting in mid-air": ("PR4", lambda: toy(Part("h", Box(70, 70, 10, align=MIN) + Pos(30, 0, 0) * Box(
        10, 30, 60, align=MIN) + Pos(0, 0, 50) * Box(60, 20, 10, align=MIN) + Pos(-25, 0, 35) * Box(8, 8, 20, align=MIN)))),
    "top-heavy": ("PR5", lambda: toy(Part("t", Cylinder(4, 5, align=MIN) + Pos(0, 0, 5) * Cone(
        4, 35, 31, align=MIN)))),
    "needle": ("SF5", lambda: toy(Part("n", Box(70, 70, 10, align=MIN) + Pos(0, 0, 10) * Cone(6, 0.05, 60, align=MIN)))),
    "overlapping parts": ("AS1", lambda: toy(block("a"), block("b", pose=xform(60, 0, 0)))),
    "fused clearance": ("AS1", lambda: toy(block("a"), block("b", pose=xform(70.01, 0, 0)))),
    "part missing from plan": ("AS2", lambda: toy(block("a"), block("b", pose=xform(90)), steps=[Step("a", [])])),
    "part placed twice": ("AS2", lambda: toy(block("a"), steps=[Step("a", []), Step("a", [(0, 0, 9)])])),
    "peg trapped in a cavity": ("AS3", trapped),
    "path through another part": ("AS3", lambda: toy(block("a"), block("b", pose=xform(90)),
                                                     steps=[Step("a", []), Step("b", [(-200, 0, 0)])])),
    "lid that slides off": ("AS5", lambda: toy(block("a"), block("b", pose=xform(z=20.1)),
                                               steps=[Step("a", []), Step("b", [(0, 0, 50)], held=1.0)])),
    "piece fits the wrong hole": ("MO1", lambda: toy(
        block("base", (90, 90, 10)), block("peg", (40, 40, 62), pose=xform(90)),
        fit=FitMatrix(["base", "peg"], [np.array([[-30, -30], [30, -30], [30, 30], [-30, 30]]) * 1.0] * 2))),
    "series varies in two things": ("MO2", lambda: toy(block(), series=Series([{"d": 90, "h": 20}, {"d": 80, "h": 18}], "d", 5))),
    "uneven series": ("MO3", lambda: toy(block(), series=Series([{"d": 90}, {"d": 80}, {"d": 65}], "d", 5))),
}


@pytest.mark.parametrize("name", BAD)
def test_bad_toy_is_caught(name):
    check, make = BAD[name]
    found = failures(make())
    assert check in found, f"{name}: expected {check}, got {sorted(found)}"


def test_good_block_passes():
    assert failures(toy(block())) == set()


def test_bridge_is_allowed_but_ledge_is_not():
    prof = checks.profile()
    legs = box(-20, -10, -5, 10).union(box(3, -10, 20, 10))
    bridge = prism(legs, 12, edge=0) + prism(box(-20, -10, 20, 10), 6, edge=0).translate((0, 0, 11))
    ledge = prism(box(-20, -10, 5, 10), 12, edge=0) + prism(box(-20, -10, 13, 10), 6, edge=0).translate((0, 0, 11))
    for solid, want in ((bridge, "pass"), (ledge, "fail")):
        p = Part("x", None, mesh_override=from_manifold(solid))
        assert checks.overhangs(p, manifold(p.mesh), prof["print"]).status == want


def test_profile_change_voids_report(tmp_path, monkeypatch):
    before = checks.profile_hash()
    p = tmp_path / "p.toml"
    p.write_text(checks.PROFILE_PATH.read_text(encoding="utf8").replace("44.45", "40.0"), encoding="utf8")
    monkeypatch.setattr(checks, "PROFILE_PATH", p)
    assert checks.profile_hash() != before


def test_travel_does_not_tunnel_through_a_thin_wall():
    a = manifold(trimesh.creation.box((10, 10, 10)))
    wall = manifold(trimesh.creation.box((0.05, 50, 50))).translate((30, 0, 0))
    assert 24.9 < checks.travel(a, [wall], (1, 0, 0), 100) < 25.0
    assert checks.travel(a, [wall], (-1, 0, 0), 100) == 100


def test_round_peg_passes_a_larger_round_hole():
    from toys import fit
    a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    ring = np.c_[np.cos(a), np.sin(a)]
    peg = trimesh.creation.cylinder(radius=20, height=60).vertices
    assert fit.cannot_pass(peg, ring * 21)[0] is False
    assert fit.cannot_pass(peg, ring * 18)[0] is True
    assert Point(0, 0).buffer(1).area < np.pi


def test_round_things_are_recognised_and_others_are_not():
    ball, egg = trimesh.creation.icosphere(3, 20), trimesh.creation.icosphere(3, 20)
    egg.apply_scale((1, 1, 1.5))
    lopsided = trimesh.creation.icosphere(3, 20)
    lopsided.vertices[:, :2] *= (1 + 0.15 * lopsided.vertices[:, 2:] / 20)
    for m in (ball, egg, lopsided):
        assert checks.looks_round(m)
    prism_ = trimesh.creation.cylinder(radius=30, height=55, sections=3)
    for m in (trimesh.creation.box((50, 50, 50)), trimesh.creation.cylinder(radius=26, height=52, sections=64), prism_,
              trimesh.creation.cylinder(radius=35, height=14, sections=64)):
        assert not checks.looks_round(m)


@pytest.mark.parametrize("d,want", [(3, "pass"), (9, "warn"), (20, "pass")])
def test_finger_trap_holes(d, want):
    p = Part("plate", Box(80, 80, 20, align=MIN) - Pos(0, 0, -1) * Cylinder(d / 2, 30, align=MIN))
    rep = checks.run(toy(p), "test", {})[0]
    assert next(r for r in rep.results if r.check == "SF6").status == want


@pytest.mark.parametrize("name", BAD)
def test_bad_toy_gets_a_failing_verdict(name):
    """The verdict is what people read and what every later stage gates on."""
    assert checks.run(BAD[name][1](), "test", {})[0].verdict == "fail"


def test_unknown_is_not_a_pass(monkeypatch):
    real = checks.check_pedagogy
    monkeypatch.setattr(checks, "check_pedagogy", lambda a, p: real(a, p) + [checks.R("X", "toy", "unknown", "C", "undecided")])
    assert checks.run(toy(block()), "test", {})[0].verdict == "fail"


def test_choking_is_checked_even_when_the_mesh_is_broken():
    m = trimesh.creation.box((20, 20, 20))
    rep = checks.run(toy(Part("x", None, mesh_override=trimesh.Trimesh(m.vertices, m.faces[:-1], process=False))), "test", {})[0]
    assert any(r.check == "SF1" and r.status == "fail" for r in rep.results)


def test_stalactite_between_two_walls_is_an_island():
    """Hidden from the bridge rule, because it hangs inside a gap that could legally be bridged."""
    walls = prism(box(-20, -20, -4, 20).union(box(4, -20, 20, 20)), 30, edge=0)
    roof = prism(box(-20, -20, 20, 20), 6, edge=0).translate((0, 0, 29))
    stalactite = prism(box(-1, -10, 1, 10), 15, edge=0).translate((0, 0, 15))
    prof = checks.profile()
    for solid, want in ((walls + roof, "pass"), (walls + roof + stalactite, "fail")):
        p = Part("x", None, mesh_override=from_manifold(solid))
        assert checks.overhangs(p, manifold(p.mesh), prof["print"]).status == want


def test_overlap_volume_is_reported_for_a_part_inside_another():
    rep = checks.run(toy(block("a", (90, 90, 60)), block("b", (70, 70, 20), pose=xform(z=20))), "test", {})[0]
    hit = [r for r in rep.results if r.check == "AS1" and "overlap" in r.explanation]
    assert hit and abs(hit[0].measured - 70 * 70 * 20) < 1

"""Gear name wall: mechanism, economy, specifications. Each check is shown to fail when it should."""
import numpy as np
import pytest
import trimesh
from shapely.geometry import box

from toys import economy, mechanism, spec
from toys.geom import manifold
from toys.models import Assembly, Part, Step
from toys.templates import gear_name_wall as g
from toys.templates import wall_art


@pytest.fixture(scope="module")
def wall():
    return g.GearNameWall().build(g.Params())


def part(pid, m):
    return Part(pid, None, mesh_override=m, source="mesh")


def test_name_limits():
    with pytest.raises(ValueError):
        g.Params(name="Alexandra")
    with pytest.raises(ValueError):
        g.Params(name="a1")
    with pytest.raises(ValueError):
        g.Params(font="comic")
    assert g.Params(name="Юлія").name == "Юлія"


@pytest.mark.parametrize("font", wall_art.FONTS)
def test_letters_keep_their_holes(font):
    """Overlapping strokes of variable fonts once filled in the holes of B."""
    for ch, holes in (("B", 2), ("A", 1), ("O", 1), ("I", 0), ("Ф", 2)):
        p = wall_art.glyph(font, ch)
        assert p.is_valid and sum(len(q.interiors) for q in getattr(p, "geoms", [p])) == holes, (font, ch)
    for ch in "ІЇҐЄабвїé":
        assert wall_art.has_glyph(font, ch)


@pytest.mark.parametrize("style", ["solid", "sticker", "pattern"])
def test_artwork_stays_on_the_panel_and_does_not_overlap(style):
    area = box(-wall_art.W / 2, -wall_art.H / 2, wall_art.W / 2, wall_art.H / 2).buffer(0.01)
    for kind, rows in wall_art.faces("Юлія", "nunito", style, False, 6).items():
        assert len(rows) == 6
        for items in rows:
            for i, (_, p) in enumerate(items):
                assert area.contains(p), kind
                assert all(p.intersection(q).area < 0.5 for _, q in items[i + 1:]), kind


def test_parts_are_sound_and_unique(wall):
    assert len(wall.parts) == len({p.id for p in wall.parts}) == 50
    for p in wall.parts:
        assert p.mesh.is_watertight and manifold(p.mesh).status().name == "NoError", p.id
        for _, m in p.inlay:
            over = manifold(m) - manifold(p.mesh)
            assert over.volume() < 0.05, f"inlay sticks out of {p.id}"


def test_drive_and_lock_everywhere():
    gear, shaft = g.station()
    for th in range(0, 360, 10):
        a, b = mechanism.free_play(gear, shaft, th, g.prism_angle)
        assert 0 <= a < 4 and 0 <= b < 4, th


def test_a_missing_lock_is_noticed():
    gear, shaft = g.station()
    no_ring = gear - g.ey(g.disc(40), g.WEB1 + 0.1, 5)
    a, b = mechanism.free_play(no_ring, shaft, 180, g.prism_angle)
    assert a == b == 20.0                                  # spins freely


def test_a_wrong_motion_law_jams():
    gear, shaft = g.station()
    assert mechanism.free_play(gear, shaft, 180, lambda th: 60.0) == (-1.0, -1.0)


def test_odd_gears_mirror_even_ones(wall):
    ps = wall.mechanism.poses(2.0)
    n = (ps["name_2"] @ wall.part("name_2").pose)[:3, 2]
    assert np.allclose(n, [0, 1, 0])


def test_turning_gap_finds_contact():
    a, b = manifold(trimesh.creation.box((10, 10, 10))), manifold(trimesh.creation.box((10, 10, 10)))
    still = lambda u: np.eye(4)
    slide = lambda u: trimesh.transformations.translation_matrix((30 - 25 * u, 0, 0))
    gap, u, n = mechanism.turning_gap(a, b, still, slide, 0, 1, 25.0)
    assert gap < 0.02 and 0.75 < u <= 0.81 and n > 5
    gap, _, _ = mechanism.turning_gap(a, b, still, slide, 0, 0.5, 25.0)
    assert gap >= 4                                        # reach of the query


def test_sampled_collision_is_found(wall):
    """A block put where the letters turn. This is how the heart that hit the prisms was found."""
    m = trimesh.creation.box((6, 6, 20))
    m.apply_translation((g.gx(2) + 18, -31, 60))
    hits, n = mechanism._sample({"prism_3": manifold(wall.part("prism_3").placed), "name_3": manifold(wall.part("name_3").placed),
                                 "block": manifold(m)}, wall.mechanism)
    assert n == 144 and any("block" in pair for pair in hits)


def test_support_angle():
    ang, *_ = mechanism.support_angle([part("cube", trimesh.creation.box((20, 20, 20)))])
    assert abs(ang - 45) < 0.1
    ang, *_ = mechanism.support_angle([part("tower", trimesh.creation.box((20, 20, 200)))])
    assert ang < 6


def test_strength_estimate_warns_when_pushed_hard(wall):
    soft = {r.subject: r.status for r in g.strength(wall, push=5)}
    hard = {r.subject: r.status for r in g.strength(wall, push=60)}
    assert soft["letter drive teeth"] == "pass" and hard["letter drive teeth"] == "warn" and hard["front gear teeth"] == "warn"


# ---- economy -----------------------------------------------------------------------------------------
def test_a_big_solid_block_with_dense_infill_should_be_hollow(monkeypatch):
    p = part("block", trimesh.creation.box((120, 120, 120)))
    assert economy.estimate(p)["cavity_gain"] > 5           # large: worth it even at 10% infill
    q = part("small", trimesh.creation.box((25, 25, 25)))
    assert economy.estimate(q)["cavity_gain"] <= 0          # small: the walls of a cavity weigh more than they save
    a = Assembly("x", [p], [Step("block", [])], 36)
    res, _ = economy.check(a)
    assert any(r.check == "EC2" and r.status == "warn" for r in res)


def test_estimate_agrees_with_the_slicer_on_the_wall(wall):
    import json

    from toys import OUT
    f = OUT / "gear-name-wall-isabel" / "print" / "plan.json"
    if not f.exists():
        pytest.skip("not sliced")
    jobs = json.loads(f.read_text(encoding="utf8"))
    total = sum(j["model_grams"] for j in jobs)
    est = sum(economy.estimate(wall.part(p))["grams"] for j in jobs for p in j["parts"])
    assert 0.8 < est / total < 1.35


def job(name, grams, use, ok=True):
    return {"job": name, "ok": ok, "error": "", "grams": grams, "model_grams": grams * 0.9, "hours": 1, "plates": 1, "changes": 0, "use": use}


def test_plan_totals():
    white = "#f4f2ec"
    ok = spec.plan_results({"jobs": [job("a", 100, {white: 100})]}, {"white": 200})
    assert all(r.status == "pass" for r in ok)
    short = spec.plan_results({"jobs": [job("a", 300, {white: 300})]}, {"white": 200})
    assert any(r.check == "EC4" and r.status == "warn" for r in short)
    for plan in ({"jobs": []}, {"jobs": [job("a", 1, {white: 1}), job("b", 1, {}, ok=False)]}):
        assert any(r.status == "unknown" for r in spec.plan_results(plan, {"white": 200})), "totals over nothing must not pass"


# ---- Lean --------------------------------------------------------------------------------------------
lean_only = pytest.mark.skipif(not __import__("toys.lean", fromlist=["x"]).available(), reason="Lean not installed")


@lean_only
def test_specs_proved(wall, tmp_path):
    plan = {"jobs": [job("a", 300, {"#f4f2ec": 300.0})]}
    res = spec.prove(wall, tmp_path, plan, {"white": 1000})
    assert [r.level for r in res] == ["P"] * 6 and all(r.status == "pass" for r in res)


@lean_only
def test_false_specs_are_rejected(wall, tmp_path, monkeypatch):
    import dataclasses
    m = dataclasses.replace(wall.mechanism, gears=((12, 11), (36, 24)))
    bad = dataclasses.replace(wall, mechanism=m)
    monkeypatch.setattr(spec, "TILT", 60.0)
    plan = {"jobs": [job("a", 300, {"#f4f2ec": 300.0, "#f08a24": 5.0})]}
    monkeypatch.setattr(spec, "balance_data", lambda a, tilt=60.0, f=spec.balance_data: f(a, 60.0))
    res = {r.subject: r.status for r in spec.prove(bad, tmp_path, plan, {"white": 200})}
    assert res == {"balanced": "fail", "ratio": "fail", "order": "pass", "scenes": "pass", "loadable": "fail", "budget": "fail"}

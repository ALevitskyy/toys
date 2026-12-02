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
    with pytest.raises(ValueError):
        g.Params(theme="disco")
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
    assert len(wall.parts) == len({p.id for p in wall.parts}) == 69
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


def test_nothing_that_turns_reaches_the_floor(wall):
    floor = min(p.placed.bounds[0, 2] for p in wall.parts)
    for pid, x, z, need in wall.mechanism.spins:
        low = z - mechanism.radius(wall.part(pid), x, z) - floor
        assert low >= need, (pid, low)
        m = wall.part(pid).placed                     # the bound really covers every sampled angle
        for a in range(0, 360, 7):
            q = m.copy()
            q.apply_transform(g.Ry(a, (x, 0, z)))
            assert q.bounds[0, 2] >= z - mechanism.radius(wall.part(pid), x, z) - 1e-6
    assert {q for q, *_ in wall.mechanism.spins} == {p for p in wall.mechanism.poses(0.5) if p.startswith(("gear", "middle", "crank"))}


@pytest.mark.parametrize("theme", g.THEMES)
def test_every_theme_builds_sound_parts_in_owned_colours(theme):
    a = g.GearNameWall().build(g.Params(theme=theme))
    allowed = {spec.NAMES[c] for p in a.parts for c in [p.colour, *(c for c, _ in p.inlay)]}
    th = g.THEMES[theme]()
    assert th.gears[0] != th.gears[1], "neighbouring gears turn opposite ways: give them different colours"
    assert th.wheel not in (th.apron, th.crank), "the middle wheel must show against the landscape and not merge with the crank"
    from toys import dossier
    assert max(dossier.facts(a)["grams_by_colour"].values()) <= 920, "keep every colour about 10% under a 1 kg spool"
    assert len(allowed) <= 4 and allowed <= {"white", "black", "orange", "blue", "green"}
    for p in a.parts:
        if p.id.startswith(("cap", "crest", "apron", "gear")):
            assert p.mesh.is_watertight and p.mesh.body_count == 1, p.id
            for _, m in p.inlay:
                assert (manifold(m) - manifold(p.mesh)).volume() < 0.05, p.id
    for k in range(6):                                  # caps fit one way only: no other turn brings the posts into the holes
        ang = sorted(g.THEMES[theme]().posts)
        gaps = [(b - a_) % 360 for a_, b in zip(ang, ang[1:] + ang[:1])]
        assert gaps not in (gaps[1:] + gaps[:1], gaps[2:] + gaps[:2])


def test_caps_come_upright_with_the_name(wall):
    for u in (0, 6, 12, 18):
        assert np.allclose(wall.mechanism.poses(u)["cap_3"], np.eye(4), atol=1e-9)
    assert not np.allclose(wall.mechanism.poses(3)["cap_3"], np.eye(4), atol=0.1)


def test_art_is_not_cut_by_seams_or_hidden_by_feet():
    """Learned from the critic: a sliced moon or flower looks like a print fault."""
    for name, make in g.THEMES.items():
        th = make()
        area = {"crest": th.crest_shape}
        for c, poly in th.crest_art:
            for q in getattr(poly, "geoms", [poly]):
                if q.is_empty:
                    continue
                assert q.difference(area["crest"].buffer(-1.39)).area < 0.03 * q.area, (name, "crest art leaves its outline", q.centroid.coords[0])
                assert q.bounds[0] > 1.5 or q.bounds[2] < -1.5, (name, "crest art on the seam", q.centroid.coords[0])
        for c, poly in th.apron_art:
            for q in getattr(poly, "geoms", [poly]):
                if not q.is_empty:
                    assert not (max(abs(q.bounds[0]), abs(q.bounds[2])) > 168 and q.bounds[1] < g.FOOT1), (name, "apron art behind a foot", q.centroid.coords[0])
                    tops = [th.apron_top(x) for x in np.linspace(q.bounds[0], q.bounds[2], 9)]
                    assert q.bounds[3] < max(min(tops), -44 if abs(q.centroid.x) < 90 else -999) - 1.2 or th.apron_extra is not None, (name, "apron art cut by the hill line", q.centroid.coords[0])


@pytest.mark.parametrize("theme", g.THEMES)
def test_caps_cannot_meet_and_their_turning_shows(theme):
    from shapely import affinity, set_precision
    from shapely.geometry import Point
    from shapely.ops import unary_union
    th = g.THEMES[theme]()
    outlines = [unary_union([th.cap_outline(k), Point(0, 0).buffer(20.6), *(Point(x, z).buffer(3.9) for x, z in g.posts(th.posts))]) for k in range(6)]
    reach = [max(np.hypot(*np.array(o.exterior.coords).T)) for o in outlines]
    for a, b in zip(reach, reach[1:]):
        assert a + b < 72 - 0.8, (theme, reach)
    for k, o in enumerate(outlines):
        own = th.cap_outline(k).union(Point(0, 0).buffer(20.6))
        assert o.difference(own.buffer(0.15)).area < 1.0, (theme, k, "a fastener pokes out of the outline")
        seen, above = {}, Point(0, 0).buffer(0.01)
        for c, p in ((c, set_precision(p, 0.001)) for c, p in reversed(th.cap_art(k))):      # what is visible of every colour
            seen[c] = set_precision(unary_union([seen.get(c, Point(0, 0).buffer(0.01)), p.difference(above)]), 0.001)
            above = set_precision(above.union(p), 0.001)
        shape = sum(p.symmetric_difference(affinity.rotate(p, 60, (0, 0))).area for p in [*seen.values(), o])
        assert shape > 60, (theme, k, "looks the same after a turn")


def test_panels_fit_only_their_own_face():
    c = 0.2
    body = {e: g.prism(c, e) for e in (True, False)}
    for even, s in ((True, 1), (False, -1)):
        for kind, a in (("pattern", 0), ("name", -120 * s), ("caterpillar", 120 * s)):
            for other, d in g.SHIFT.items():
                over = (body[even] ^ g.panel_blank(c, d).rotate((0, 0, a))).volume()
                assert (over < 1e-3) == (other == kind), (even, kind, other, over)


# ---- robustness ----------------------------------------------------------------------------------------
def test_every_load_bound_holds(wall):
    bad = [(b.subject, b.worst(), b.limit) for b in g.robust_bounds(wall).bounds if not b.ok()]
    assert not bad


def test_a_stiff_clutch_spring_no_longer_protects_the_letters(wall):
    import dataclasses
    stiff = {b.subject: b.ok() for b in g.robust_bounds(wall, dataclasses.replace(g.CLUTCH, t=4.5)).bounds}
    assert not stiff["letter drive teeth"]
    deep = {b.subject: b.ok() for b in g.robust_bounds(wall, dataclasses.replace(g.CLUTCH, depth=5.0, t=4.0)).bounds}
    assert not deep["clutch arm strain"]
    soft = {b.subject: b.ok() for b in g.robust_bounds(wall, dataclasses.replace(g.CLUTCH, t=1.6)).bounds}
    assert not soft["clutch holds"], "a limp spring slips while the letters are merely turning"


def test_the_bound_is_the_worst_corner():
    from toys.robust import F, Bound
    b = Bound("RB1", "x", "x", 2.0, [F(1, 3, "a")], [F(2, 4, "b")], 10)
    assert b.worst() == 3.0
    lo = Bound("RB1", "x", "x", 2.0, [F(1, 3, "a")], [F(2, 4, "b")], 0.4, most=False)
    assert lo.worst() == 0.5 and lo.ok()


def test_clutch_bumps_sit_in_their_notches(wall):
    gap = manifold(wall.part("clutch_spring").placed).min_gap(manifold(wall.part("middle_wheel").placed), 2.0)
    assert 0.08 <= gap <= 0.2
    turned = manifold(wall.part("clutch_spring").placed).transform(g.Ry(10, (g.COMP[0], 0, g.COMP[1]))[:3])
    assert (turned ^ manifold(wall.part("middle_wheel").placed)).volume() > 1, "turned by hand, the bumps must ride up the notches"


def test_snaps_hold_and_go_in_only_when_flexed(wall):
    from toys import checks
    pin, squeezed = g.pin_world("pin_foot_left"), g.pin_world("pin_foot_left", squeezed=True)
    chassis = manifold(wall.part("chassis_left").placed)
    assert checks.travel(pin, [chassis], np.array([-1.0, 0, 0]), 90) < 1.0, "barbs must catch behind the wall"
    assert checks.travel(squeezed, [chassis], np.array([-1.0, 0, 0]), 90) == 90
    cap, gear = manifold(wall.part("cap_3").placed), manifold(wall.part("gear_3").placed)
    assert checks.travel(cap, [gear], np.array([0, -1.0, 0]), 60) < 1.0, "a straight pull must not take a cap off"
    assert checks.turn_travel(cap, [gear], (g.gx(2), 0, 0), (0, 1, 0), g.SNAP_TURN) < 0.5, "the latch stops the cap turning out of its lock"


def test_a_part_without_its_pins_is_found_loose(wall):
    from toys import robust
    keep = [p for p in wall.parts if not p.id.startswith("pin_beam")]
    a = Assembly("x", keep, [Step(p.id, []) for p in keep], 36)
    mans = {p.id: manifold(p.placed) for p in keep}
    held = robust.holders(a, mans, only={"crest_left", "crest_right"})
    assert any(h is None for h in held.values())
    held = robust.holders(wall, {p.id: manifold(p.placed) for p in wall.parts}, only={"crest_left", "crest_right", "cap_1", "pin_foot_middle", "foot_middle"})
    assert all(h is not None for h in held.values()), held


# ---- economy -----------------------------------------------------------------------------------------
def test_a_big_solid_block_with_dense_infill_should_be_hollow(monkeypatch):
    p = part("block", trimesh.creation.box((120, 120, 120)))
    assert economy.estimate(p)["cavity_gain"] > 5           # large: worth it even at 10% infill
    q = part("small", trimesh.creation.box((25, 25, 25)))
    assert economy.estimate(q)["cavity_gain"] <= 0          # small: the walls of a cavity weigh more than they save
    a = Assembly("x", [p], [Step("block", [])], 36)
    res, _ = economy.check(a)
    assert any(r.check == "EC2" and r.status == "warn" for r in res)


@pytest.mark.skipif(not __import__("toys.slicer", fromlist=["x"]).available(), reason="Bambu Studio not installed")
@pytest.mark.parametrize("ids,cls", [(["gear_1", "gear_2", "middle_wheel"], "strong"), (["foot_left", "prism_1"], "light")])
def test_estimate_agrees_with_the_slicer(wall, tmp_path, ids, cls):
    ps = [wall.part(i) for i in ids]
    r = economy.slice_job(ps, tmp_path / "x.gcode.3mf", tmp_path / "w", cls, "Bambu PLA Basic @BBL X1C")
    assert r["ok"], r["error"]
    est = sum(economy.estimate(p)["grams"] for p in ps)
    assert 0.75 < est / r["model_grams"] < 1.35, (est, r["model_grams"])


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
    assert [r.level for r in res] == ["P"] * 8 and all(r.status == "pass" for r in res)


@lean_only
def test_robust_claims_are_proved_and_false_ones_rejected(wall, tmp_path):
    import copy
    from toys import robust
    from toys.robust import F, Bound
    a = copy.copy(wall)
    rb = robust.Robust(err=0.075)
    rb.bounds = [Bound("RB1", "fine", "fine", 6, [F(0, 10, "F"), F(0, 5, "L")], [F(9, 11, "b"), F(3, 4, "h"), F(3, 4, "h")], 5.0),
                 Bound("RB1", "too weak", "too weak", 6, [F(0, 10, "F"), F(0, 5, "L")], [F(9, 11, "b"), F(3, 4, "h"), F(3, 4, "h")], 3.0)]
    rb.fits = [("ok", 0.3, 0.02, ""), ("tight", 0.1, 0.02, "")]
    a.robust = rb
    res = {r.subject: r.status for r in spec.prove(a, tmp_path, None, {"white": 1000}) if r.check.startswith("RB")}
    assert res == {"fine": "pass", "too weak": "fail", "fits under printing error": "fail"}


@lean_only
def test_false_specs_are_rejected(wall, tmp_path, monkeypatch):
    import dataclasses
    m = dataclasses.replace(wall.mechanism, gears=((12, 11), (36, 24)))
    bad = dataclasses.replace(wall, mechanism=m)
    monkeypatch.setattr(spec, "TILT", 60.0)
    plan = {"jobs": [job("a", 300, {"#f4f2ec": 300.0, "#f08a24": 5.0})]}
    monkeypatch.setattr(spec, "balance_data", lambda a, tilt=60.0, f=spec.balance_data: f(a, 60.0))
    res = {r.subject: r.status for r in spec.prove(bad, tmp_path, plan, {"white": 200})}
    assert res == {"stays": "pass", "balanced": "fail", "ratio": "fail", "order": "pass", "scenes": "pass", "spins": "pass", "loadable": "fail",
                   "budget": "fail"}


@lean_only
def test_turn_checker_accepts_a_free_turn_and_rejects_a_blocked_one(tmp_path):
    import subprocess
    from toys import lean, motion
    lean.build()
    box = lambda c, s: motion.to_um(trimesh.creation.box((s, s, s), trimesh.transformations.translation_matrix(c)))
    mover = box((30, 0, 0), 4)                               # turns about the y axis by up to 5 degrees: moves toward -z
    clear, hit = box((30, 0, 8), 4), box((30, 0, -4), 4)
    r = motion.turn_params(0, 0, 5.0)
    assert motion.search_turn(mover, hit, r) is None
    c = motion.search_turn(mover, clear, r)
    assert c is not None
    good, bad = tmp_path / "good.motion", tmp_path / "bad.motion"
    good.write_text(c.text(), encoding="ascii")
    head = c.text().split("\n")
    h = head[0].split()
    h[3] = str(int(h[3]) * 4)                                # claims a bigger turn than its corners cover
    bad.write_text("\n".join([" ".join(h), *head[1:]]), encoding="ascii")
    exe = lean.LEAN_DIR / ".lake" / "build" / "bin" / f"motioncheck{lean.EXE}"
    out = subprocess.run([str(exe), str(good), str(bad)], capture_output=True, text=True).stdout
    assert f"ACCEPT {good}" in out and f"REJECT {bad}" in out

"""All checks. Every result carries its confidence level (see PLAN.md section 3)."""
from __future__ import annotations

import hashlib
import tomllib

import numpy as np
import trimesh
from manifold3d import JoinType
from shapely import maximum_inscribed_circle
from shapely.geometry import MultiPoint, Point, Polygon

from . import ROOT, certificate, fit
from .geom import manifold, mesh_hash
from .models import Assembly, CheckResult, Part, Report

PROFILE_PATH = ROOT / "profiles" / "us-household.toml"

NOT_CHECKED = [
    "ASTM F963-23 clauses not encoded (the text was not available): projections 4.8, holes and clearance 4.18, "
    "teethers 4.22, rattles 4.23, nearly spherical ends 4.32, hemispherical objects 4.36.",
    "Breakage strength and layer adhesion (SF9): geometry cannot establish it. Use the physical tests.",
    "Material chemistry and hygiene: filament composition, saliva migration, bacteria in layer lines.",
    "AS6 hand force and AS7 wrong insertion.",
]
PHYSICAL_TESTS = [
    "Inspect every part: no strings, blobs, sharp seams or loose layers. Sand where needed.",
    "Drop each part 10 times from 1.37 m onto a hard floor (up to 18 months; 4 times from 0.92 m for 18-36 months).",
    "Pull every attached feature with 44.5 N (67 N for 18-36 months) for 10 s; twist with 0.23 N m (0.34 N m).",
    "Press each part with 89 N (111 N for 18-36 months) through a 28.6 mm disc for 10 s.",
    "After all of that: no cracks, no fragments, nothing that fits a 31.7 mm cylinder. Discard the toy if in doubt.",
    "Not a teether: printed layers harbour bacteria and PLA is brittle. Prefer PETG, wash often, supervise mouthing.",
    "Re-inspect weekly; discard at the first crack.",
]


def profile() -> dict:
    return tomllib.loads(PROFILE_PATH.read_text(encoding="utf8"))


def profile_hash() -> str:
    return hashlib.sha256(PROFILE_PATH.read_bytes()).hexdigest()


def assembly_hash(a: Assembly) -> str:
    h = hashlib.sha256()
    for p in a.parts:
        h.update(p.id.encode() + mesh_hash(p.mesh).encode() + np.round(p.pose, 6).tobytes())
        for colour, m in p.inlay:
            h.update(colour.encode() + mesh_hash(m).encode())
    return h.hexdigest()


def R(check, subject, ok, level, text, **kw) -> CheckResult:
    status = ok if isinstance(ok, str) else ("pass" if ok else "fail")
    return CheckResult(check=check, subject=subject, status=status, level=level, explanation=text, **kw)


# ---- printability ------------------------------------------------------------------------------
def sections(m: trimesh.Trimesh, n: int = 10):
    lo, hi = m.bounds[:, 2]
    for z in np.linspace(lo, hi, n + 2)[1:-1] + 0.013:
        s = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        if s is not None:
            s, t = s.to_2D(to_2D=trimesh.transformations.translation_matrix([0, 0, -z]))
            for poly in s.polygons_full:
                yield z, poly


def overhangs(p: Part, man, c: dict) -> CheckResult:
    """Layer by layer, like the printer. Over any millimetre of height a part may grow outward by a millimetre
    (45 degrees, so engraved strokes 1 mm deep are fine), or bridge a gap supported on BOTH sides (the
    morphological closing of the layer below). An outward ledge is not a bridge, so a sphere or a mushroom
    is reported as needing supports. Anything starting in mid-air is an island and always fails."""
    h, half, back = c["layer"], c["bridge"] / 2, 5
    slope, layers = np.tan(np.radians(c["overhang_deg"])), []
    worst, total, where, bridged = 0.0, 0.0, None, 0.0
    for z in np.arange(h / 2, man.bounding_box()[5], h):
        layer = man.slice(float(z))
        if layers and layer.area() > 0:
            ref = layers[-back] if len(layers) >= back else layers[0]
            dz = h * min(back, len(layers))
            free = layer - ref.offset(dz * slope + 0.1, JoinType.Round)
            if free.area() > 0.05:
                closed = layers[-1].offset(half, JoinType.Miter).offset(-half - 0.01, JoinType.Miter)
                left = (free - closed).offset(-0.04, JoinType.Round)
                bridged = max(bridged, free.area() - left.area())
            else:
                left = None
            near = layers[-1].offset(h * slope + 0.1, JoinType.Round)
            bad = [comp for comp in layer.decompose() if comp.area() > 0.1 and (comp ^ near).area() < 1e-6]
            amount = (left.area() if left is not None and left.area() > 0.1 else 0.0) + sum(b.area() for b in bad)
            if amount:
                total += amount
                if amount > worst:
                    worst = amount
                    ring = max((bad[0] if bad else left).to_polygons(), key=len)
                    where = (*map(float, np.mean(ring, axis=0)), float(z))
        layers.append(layer)
    if total > 1.0:
        return R("PR4", p.id, "warn" if p.supports_ok else "fail", "C",
                 ("needs supports (allowed for this part)" if p.supports_ok else "cannot print without supports")
                 + f"; worst layer has {worst:.1f} mm2 in mid-air", measured=total, limit=1.0, location=where)
    return R("PR4", p.id, True, "C", f"every layer rests on the one below or bridges under {c['bridge']:.0f} mm "
             f"(largest bridge {bridged:.1f} mm2)", measured=total, limit=1.0)


def check_print(p: Part, prof: dict) -> list[CheckResult]:
    m, out, c = p.mesh, [], prof["print"]
    ok = m.is_watertight and m.is_winding_consistent and m.volume > 0
    out.append(R("PR1", p.id, bool(ok), "C", "closed, consistently oriented surface" if ok else "mesh is open or inverted",
                 suggestion=None if ok else "Rebuild the part; a boolean probably failed."))
    man = manifold(m)
    good = man.status().name == "NoError" and abs(man.volume() - m.volume) < 1e-3 * max(1, m.volume)
    out.append(R("PR1b", p.id, good, "C", "accepted as a manifold solid with matching volume" if good
                 else f"not a clean solid ({man.status().name})"))
    if not (ok and good):
        return out                    # nothing below is meaningful on a broken mesh
    out.append(R("PR1c", p.id, m.body_count == 1, "C", f"{m.body_count} connected piece(s)",
                 measured=m.body_count, limit=1,
                 suggestion=None if m.body_count == 1 else "Join the pieces, or make them separate parts."))
    bed, mg = prof["printer"]["bed"], prof["printer"]["bed_margin"]
    fits = all(e <= b - (2 * mg if i < 2 else mg) for i, (e, b) in enumerate(zip(m.extents, bed)))
    fits = fits or (m.extents[0] <= bed[1] - 2 * mg and m.extents[1] <= bed[0] - 2 * mg and m.extents[2] <= bed[2] - mg)
    out.append(R("PR2", p.id, bool(fits), "C", "size " + " x ".join(f"{e:.1f}" for e in m.extents) + " mm",
                 measured=float(m.extents.max()), limit=bed[0] - 2 * mg))
    r, worst, where = c["min_feature"] / 2, 0.0, None
    for z, poly in sections(m):
        left = poly.difference(poly.buffer(-r).buffer(r * 1.15))
        for g in getattr(left, "geoms", [left]):
            if g.area > worst:
                worst, where = g.area, (g.centroid.x, g.centroid.y, float(z))
    out.append(R("PR3", p.id, "pass" if worst < 1.5 else "fail", "C",
                 f"largest area thinner than {c['min_feature']} mm in 10 slices: {worst:.2f} mm2", measured=worst, limit=1.5,
                 location=where if worst >= 1.5 else None))
    out.append(overhangs(p, man, c))
    low = m.vertices[m.vertices[:, 2] < m.bounds[0, 2] + 0.05][:, :2]
    base = (np.abs(m.triangles[:, :, 2] - m.bounds[0, 2]) < 0.05).all(1)
    contact, hull = float(m.area_faces[base].sum()), MultiPoint(low).convex_hull
    stable = hull.contains(Point(*m.center_mass[:2]))
    need = 0 if p.supports_ok else c["min_bed_area"]
    out.append(R("PR5", p.id, bool(stable and contact >= need), "C",
                 f"bed contact {contact:.0f} mm2, centre of mass {'over' if stable else 'NOT over'} it",
                 measured=contact, limit=need))
    return out


# ---- safety --------------------------------------------------------------------------------------
def certificates(a: Assembly) -> dict[str, certificate.Certificate | None]:
    """One entry per connected body, so a loose dot cannot hide behind a large part."""
    out, cache = {}, {}
    for p in a.parts:
        h = mesh_hash(p.mesh)
        if h not in cache:
            bodies = p.mesh.split(only_watertight=False)
            cache[h] = [certificate.search(b) for b in (bodies if len(bodies) else [p.mesh])]
        for i, c in enumerate(cache[h]):
            out[p.id if len(cache[h]) == 1 else f"{p.id}#{i + 1}"] = c
    return out


def looks_round(m: trimesh.Trimesh) -> bool:
    """Spherical, ovoid or ellipsoidal, as 16 CFR 1500.18(a)(17) defines a ball: in coordinates where the
    bounding box is a cube, no hull corner sticks out past the sphere and most of the sphere is filled."""
    hull = m.convex_hull
    half = hull.extents / 2
    far = float(np.linalg.norm((hull.vertices - hull.bounds.mean(0)) / half, axis=1).max())
    filled = float(hull.volume / (4 / 3 * np.pi * np.prod(half)))
    return far < 1.2 and filled > 0.85 and half.max() / half.min() < 2.5


def solid_fraction(m: trimesh.Trimesh, pts: np.ndarray, r: float = 0.8, n: int = 80) -> np.ndarray:
    k = np.arange(n) + 0.5
    phi, th = np.arccos(1 - 2 * k / n), np.pi * (1 + 5**0.5) * k
    ball = np.c_[np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)] * (r * (k / n * 7919 % 1) ** (1 / 3))[:, None]
    q = (pts[:, None, :] + ball[None]).reshape(-1, 3)
    return m.contains(q).reshape(len(pts), n).mean(1)


def check_choking(certs) -> list[CheckResult]:
    """Runs on every toy, even one that fails everything else."""
    out = []
    for pid, c in certs.items():
        out.append(R("SF1", pid, c is not None, "C",
                     f"cannot fit the small-parts cylinder in any position, even 3% undersized ({c.leaves}-leaf certificate)"
                     if c else "may fit the small-parts cylinder: choking hazard",
                     suggestion=None if c else "Enlarge the part, or join it to another."))
    allok = all(c is not None for c in certs.values())
    out.append(R("SF3", "every partial assembly", allok, "C",
                 "each partial assembly contains a part that cannot fit, so neither can the assembly"
                 if allok else "some part is a hazard on its own"))
    return out


def finger_traps(m: trimesh.Trimesh, lo: float = 5.0, hi: float = 13.0, deep: float = 8.0) -> list:
    """Vertical holes 5 to 13 mm wide and at least `deep` mm long: wide enough for a small finger to enter,
    narrow enough to hold it. (Our own rule; the ASTM clause could not be read.)"""
    zs = np.arange(m.bounds[0, 2] + 1.0, m.bounds[1, 2] - 0.5, 2.0)
    runs: list[list] = []
    for z in zs:
        s = m.section(plane_origin=[0, 0, z + 0.013], plane_normal=[0, 0, 1])
        if s is None:
            continue
        s, _ = s.to_2D(to_2D=trimesh.transformations.translation_matrix([0, 0, -z]))
        for poly in s.polygons_full:
            for ring in poly.interiors:
                c = maximum_inscribed_circle(Polygon(ring), tolerance=0.1)
                d = 2 * c.length
                if lo <= d <= hi:
                    x, y = c.coords[0]
                    for r in runs:
                        if abs(r[0] - x) + abs(r[1] - y) < 3 and z - r[3] < 2.5:
                            r[3] = z
                            break
                    else:
                        runs.append([x, y, z, z, d])
    return [(r[4], r[3] - r[2] + 2, (float(r[0]), float(r[1]), float((r[2] + r[3]) / 2))) for r in runs if r[3] - r[2] + 2 >= deep]


def check_safety(a: Assembly, prof: dict, certs) -> list[CheckResult]:
    out, s = check_choking(certs), prof["safety"]
    for p in a.parts:
        m = p.mesh
        if p.is_ball or looks_round(m):          # never rely on the design declaring its balls
            hull = m.convex_hull
            c = (hull.bounds[0] + hull.bounds[1]) / 2
            d = 2 * float(np.abs(((hull.triangles[:, 0] - c) * hull.face_normals).sum(1)).min()) * certificate.MARGIN
            out.append(R("SF2", p.id, d > s["small_ball_hole"], "C",
                         f"contains a ball of {d:.1f} mm, so it cannot pass a {s['small_ball_hole']} mm hole", measured=d,
                         limit=s["small_ball_hole"]))
        rng = np.random.default_rng(0)
        conv = m.face_adjacency_convex & (m.face_adjacency_angles > np.radians(55))
        e = m.face_adjacency_edges[conv]
        if len(e):
            pts = m.vertices[e].mean(1)
            length = np.linalg.norm(m.vertices[e[:, 0]] - m.vertices[e[:, 1]], axis=1)
            idx = rng.choice(len(pts), size=min(150, len(pts)), replace=False, p=length / length.sum())
            frac = solid_fraction(m, pts[idx])
            bad = frac < s["edge_fill_min"]
            share = float(bad.mean())
            out.append(R("SF4", p.id, "pass" if share < 0.05 else "warn", "C",
                         f"{share:.0%} of sampled edges are square rather than eased", measured=share, limit=0.05,
                         location=tuple(map(float, pts[idx][int(frac.argmin())])) if share >= 0.05 else None,
                         suggestion="Ease with sandpaper; hidden edges inside sockets are harmless." if share >= 0.05 else None))
        else:
            out.append(R("SF4", p.id, True, "C", "no edges sharper than 125 degrees"))
        trap = finger_traps(m)
        out.append(R("SF6", p.id, "pass" if not trap else "warn", "C",
                     "no deep holes between 5 and 13 mm" if not trap else
                     f"a hole about {trap[0][0]:.1f} mm wide and at least {trap[0][1]:.0f} mm deep could trap a finger",
                     location=trap[0][2] if trap else None))
        hv = m.convex_hull.vertices
        hv = hv[rng.choice(len(hv), size=min(120, len(hv)), replace=False)]
        f = float(solid_fraction(m, hv).min())
        out.append(R("SF5", p.id, f >= s["point_fill_fail"], "C",
                     f"sharpest outer corner fills {f:.0%} of a small ball (a raw cube corner is 12%)", measured=f,
                     limit=s["point_fill_fail"]))
    out.append(R("SF8", "toy", True, "C", "printed parts only: no magnets, batteries, cords or metal"))
    return out


# ---- assembly ------------------------------------------------------------------------------------
REACH = 4.0   # gap queries look this far; larger values are much slower and change nothing


def _box_gap(a, b) -> float:
    lo = np.maximum(np.array(a[:3]) - np.array(b[3:]), np.array(b[:3]) - np.array(a[3:]))
    return float(np.linalg.norm(np.maximum(lo, 0)))


def travel(mover, others, d, dist: float, eps: float = 0.02) -> float:
    """Distance `mover` can move along unit d. Moving by less than the current gap cannot cause contact,
    so stepping by the gap leaves nothing unchecked between steps."""
    d, t = np.asarray(d, float), 0.0
    boxes = [o.bounding_box() for o in others]
    bound = [0.0] * len(others)            # proven lower bound on the gap to each obstacle
    while t < dist:
        here = None
        for k, o in enumerate(others):
            if bound[k] < eps * 2:
                if here is None:
                    here = mover.translate((d * t).tolist())
                g = _box_gap(here.bounding_box(), boxes[k])
                bound[k] = max(g, here.min_gap(o, REACH)) if g < REACH else g
                if bound[k] < eps:
                    return t
        step = min(min(bound, default=dist) * 0.999, dist - t)
        t += max(step, 1e-6)
        bound = [b - step for b in bound]
    return dist


def turn_travel(mover, others, centre, axis, degrees: float, eps: float = 0.02) -> float:
    """Degrees `mover` can turn about the axis before touching `others`. No point moves further than r * angle, so turning
    by gap / r cannot cause contact."""
    c, ax = np.asarray(centre, float), np.asarray(axis, float) / np.linalg.norm(axis)
    lo, hi = np.array(mover.bounding_box()[:3]), np.array(mover.bounding_box()[3:])
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - c
    r = max(float(np.linalg.norm(v - np.dot(v, ax) * ax)) for v in corners)
    t, sign = 0.0, np.sign(degrees)
    while t < abs(degrees):
        rot = trimesh.transformations.rotation_matrix(np.radians(sign * t), ax, c)[:3]
        here = mover.transform(rot)
        g = min((here.min_gap(o, REACH) for o in others), default=REACH)
        if g < eps:
            return t
        t += max(np.degrees(0.999 * g / r), 1e-4)
    return abs(degrees)


def _segment(mover, others, seg, pos):
    """Moves `mover` (already at `pos`) along one removal segment. Returns (completed, new pos or the point it stopped,
    the transform after the segment)."""
    if isinstance(seg[0], str):                        # ("turn", centre, axis, degrees)
        _, centre, axis, deg = seg
        got = turn_travel(mover, others, centre, axis, deg)
        rot = trimesh.transformations.rotation_matrix(np.radians(deg), np.asarray(axis, float), np.asarray(centre, float))
        return got >= abs(deg) - 1e-6, pos, rot
    seg = np.array(seg, float)
    n = np.linalg.norm(seg)
    got = travel(mover, others, seg / n, n)
    if got < n - 1e-6:
        return False, pos + seg / n * got, None
    m = np.eye(4)
    m[:3, 3] = seg
    return True, pos + seg, m


def check_assembly(a: Assembly, prof: dict) -> list[CheckResult]:
    out, lim = [], prof["assembly"]
    mans = {p.id: manifold(p.placed) for p in a.parts}
    order = [s.part for s in a.steps]
    ok = sorted(order) == sorted(mans) and len(set(order)) == len(order)
    out.append(R("AS2", "plan", ok, "C", "every part is placed exactly once" if ok else "plan misses or repeats a part"))
    if not ok:
        return out
    ids = list(mans)
    worst = (1e9, "", "")
    for i, x in enumerate(ids):
        for y in ids[i + 1:]:
            over = (mans[x] ^ mans[y]).volume()
            if over > 1e-3:
                out.append(R("AS1", f"{x} / {y}", False, "C", f"parts overlap by {over:.2f} mm3", measured=over, limit=0))
            g = mans[x].min_gap(mans[y], REACH)
            worst = min(worst, (g, x, y))
    if len(ids) > 1:
        out.append(R("AS1", "all pairs", worst[0] >= lim["min_gap"], "C",
                     f"smallest gap {worst[0]:.3f} mm ({worst[1]} / {worst[2]})", measured=worst[0], limit=lim["min_gap"]))
    placed: list[str] = []
    for s in a.steps:
        others = [mans[q] if q not in s.flex else manifold(s.flex[q].placed) for q in placed]
        if placed:
            mover = manifold(s.flex[s.part].placed) if s.part in s.flex else mans[s.part]
            pos, fine, blocked = np.zeros(3), True, None
            for seg in s.removal:
                ok_, pos, m = _segment(mover, others, seg, pos)
                if not ok_:
                    fine, blocked = False, pos
                    break
                mover = mover.transform(m[:3])
            free = fine and bool(s.removal)
            how = f" with {', '.join(sorted(s.flex))} flexed as while snapping" if s.flex else ""
            out.append(R("AS3", s.part, free, "C", ("insertion path is collision-free" if free else "insertion path is blocked") + how,
                         location=tuple(map(float, blocked)) if blocked is not None else None))
            if s.held is not None and s.removal and not isinstance(s.removal[0][0], str):
                d = np.array(s.removal[0], float)
                d /= np.linalg.norm(d)
                u = np.cross(d, [1, 0, 0] if abs(d[0]) < 0.9 else [0, 1, 0])
                u /= np.linalg.norm(u)
                w = np.cross(d, u)
                far = max(travel(mans[s.part], others, np.cos(t) * u + np.sin(t) * w, s.held + 1)
                          for t in np.arange(8) * np.pi / 4)
                out.append(R("AS5", s.part, far <= s.held, "C", f"moves at most {far:.2f} mm sideways", measured=far, limit=s.held))
        placed.append(s.part)
        ground = min(mans[q].bounding_box()[2] for q in placed)
        lift = mans[s.part].bounding_box()[2] - ground
        drop = min(lift, travel(mans[s.part], others, (0, 0, -1), min(lift, 5.0) + 0.01)) if others and lift > 0.01 else 0.0
        out.append(R("AS4", s.part, "pass" if drop <= lim["max_ground_gap"] else "warn", "S",
                     f"rests after settling {drop:.2f} mm", measured=drop, limit=lim["max_ground_gap"]))
    return out


# ---- Montessori ------------------------------------------------------------------------------------
def check_pedagogy(a: Assembly, prof: dict) -> list[CheckResult]:
    out = []
    if a.fit:
        for i, pid in enumerate(a.fit.pieces):
            v = np.array(certificate.support_vertices(a.part(pid).mesh, 120)) / 1000 / certificate.MARGIN
            for j, hole in enumerate(a.fit.holes):
                if i != j:
                    ok, slack, n = fit.cannot_pass(v, hole)
                    out.append(R("MO1", f"{pid} / hole {j + 1}", True if ok else "fail" if slack >= 0 else "unknown", "C",
                                 f"cannot pass straight through in any orientation; at best {-slack:.2f} mm too big ({n} cells)"
                                 if ok else f"may pass through the wrong hole (slack {slack:.2f} mm)", measured=slack, limit=0.0))
    if a.series:
        s = a.series
        varying = [k for k in s.items[0] if len({round(i[k], 6) for i in s.items}) > 1]
        out.append(R("MO2", "series", varying == [s.varies], "C", f"varies only in: {', '.join(varying) or 'nothing'}"))
        steps = -np.diff([i[s.varies] for i in s.items])
        ok = np.ptp(steps) < 1e-6 and steps.min() >= s.min_step
        out.append(R("MO3", "series", bool(ok), "C", f"steps {steps.min():.1f} to {steps.max():.1f} mm", measured=float(steps.min()),
                     limit=s.min_step))
    m = prof["montessori"]
    for p in a.parts:
        if p.id != a.steps[0].part:
            small, size = float(p.mesh.extents.min()), sorted(p.mesh.extents)
            ok = m["grasp_min"] <= small <= m["grasp_max_small_side"]
            out.append(R("MO4", p.id, "pass" if ok else "warn", "H", f"smallest side {small:.0f} mm, largest {size[-1]:.0f} mm"))
    return out


def run(a: Assembly, template: str, params: dict) -> tuple[Report, dict]:
    prof = profile()
    certs = certificates(a)
    res = [r for p in a.parts for r in check_print(p, prof)]
    if all(r.status != "fail" for r in res if r.check in ("PR1", "PR1b")):
        res += check_safety(a, prof, certs) + check_assembly(a, prof) + check_pedagogy(a, prof)
        if a.mechanism:
            from . import mechanism
            res += mechanism.check(a)
            if getattr(a.mechanism, "robust", None):
                from . import robust
                a.robust = a.mechanism.robust(a, res)
                res += robust.results(a.robust)
    else:
        res += check_choking(certs)
        res.append(R("GATE", "toy", False, "C", "later checks skipped: a mesh is not a valid solid"))
    verdict = "pass" if all(r.status in ("pass", "warn") for r in res) else "fail"
    return Report(toy=a.name, template=template, params=params, assembly_hash=assembly_hash(a), profile_hash=profile_hash(),
                  verdict=verdict, results=res, not_checked=NOT_CHECKED, physical_tests=PHYSICAL_TESTS), certs

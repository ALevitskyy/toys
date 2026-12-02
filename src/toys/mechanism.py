"""Checks for machines that turn."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np


@dataclass
class Mechanism:
    """poses(u): for every moving part, its displacement from the assembled pose after u steps."""
    poses: Callable[[float], dict[str, np.ndarray]]
    steps: int
    scenes: int
    pairs: list = field(default_factory=list)      # (part, part, from, to, speed bound, what): checked without gaps
    station: tuple | None = None                   # (gear, shaft, law) for the drive-and-lock check
    max_play: float = 4.0                          # degrees
    shows: list = field(default_factory=list)      # (text, steps, parts that must face the viewer)
    min_tilt: float = 15.0
    gears: tuple | None = None                     # tooth counts (drivers, driven) from the crank to the last stage
    spins: list = field(default_factory=list)      # (part, axis x, axis z, required distance from the floor) about y
    estimates: Callable | None = None              # rough figures, level H
    robust: Callable | None = None                 # (assembly, results) -> robust.Robust: loads, clutch, fits, retention


def free_play(gear, shaft, theta: float, law: Callable[[float], float], span: float = 20.0, res: float = 0.05) -> tuple[float, float]:
    """How far (degrees) the shaft can turn each way from its prescribed angle before it touches the gear.
    (-1, -1): they overlap at the prescribed angle. `span`: nothing stops it within that angle."""
    g = gear.rotate((0, theta, 0))
    base = law(theta)

    def hit(d):
        return (g ^ shaft.rotate((0, 0, base + d))).volume() > 1e-4
    if hit(0):
        return -1.0, -1.0
    out = []
    for s in (1, -1):
        lo, d = 0.0, 0.25
        while d < span and not hit(s * d):
            lo, d = d, d * 1.5
        if d >= span:
            out.append(span)
            continue
        while d - lo > res:
            mid = (lo + d) / 2
            lo, d = (lo, mid) if hit(s * mid) else (mid, d)
        out.append(lo)
    return out[0], out[1]


def turning_gap(a, b, pa, pb, u0: float, u1: float, speed: float, floor: float = 0.02, reach: float = 4.0):
    """Smallest gap between two moving solids over [u0, u1]. `speed` bounds how fast (mm per unit of u) any point of
    one moves relative to the other, so advancing u by gap/speed cannot skip a contact. Returns (gap, u, evaluations)."""
    u, worst, n = u0, (1e9, u0), 0
    while True:
        g = a.transform(pa(u)[:3]).min_gap(b.transform(pb(u)[:3]), reach)
        n += 1
        worst = min(worst, (g, u))
        if g < floor:
            return g, u, n
        if u >= u1:
            return worst[0], worst[1], n
        u = min(u + max(0.9 * g / speed, 1e-5), u1)


def support_angle(parts):
    """Smallest tilt (degrees) that moves the centre of mass over an edge of the footprint, its direction, the centre
    of mass, its height and the volume. All parts are taken as equally dense."""
    from shapely.geometry import LineString, MultiPoint, Point
    vol = np.array([p.mesh.volume for p in parts])
    com = sum(v * p.placed.center_mass for v, p in zip(vol, parts)) / vol.sum()
    zmin = min(p.placed.bounds[0, 2] for p in parts)
    pts = np.vstack([p.placed.vertices[p.placed.vertices[:, 2] < zmin + 0.05][:, :2] for p in parts])
    hull = MultiPoint(pts).convex_hull
    h, c, best = com[2] - zmin, Point(*com[:2]), (90.0, "")
    ring = list(hull.exterior.coords)
    for p, q in zip(ring, ring[1:]):
        e = LineString([p, q])
        d = e.distance(c) * (1 if hull.contains(c) else -1)
        mid = np.array(e.interpolate(e.project(c)).coords[0]) - com[:2]
        way = ("right" if mid[0] > 0 else "left") if abs(mid[0]) > abs(mid[1]) else ("back" if mid[1] > 0 else "front")
        best = min(best, (float(np.degrees(np.arctan2(d, h))), way))
    return best[0], best[1], com, float(h), float(vol.sum())


def radius(p, ax: float, az: float) -> float:
    """Distance of the farthest point of a part from an axis parallel to y."""
    v = p.placed.vertices
    return float(np.hypot(v[:, 0] - ax, v[:, 2] - az).max())


def _sample(mans: dict, m: Mechanism):
    """Overlapping pairs in evenly spaced positions, skipping pairs that never move."""
    moving, ids, hits = set(m.poses(0.5)), list(mans), {}
    samples = np.arange(0, m.steps * m.scenes, 1 / 8) + 1 / 16
    for u in samples:
        ps = m.poses(u)
        now = {k: (v.transform(ps[k][:3]) if k in ps else v) for k, v in mans.items()}
        boxes = {k: v.bounding_box() for k, v in now.items()}
        for i, x in enumerate(ids):
            for y in ids[i + 1:]:
                if (x not in moving and y not in moving) or (x in ps and y in ps and np.array_equal(ps[x], ps[y])):
                    continue               # at rest, or moving as one body
                p, q = boxes[x], boxes[y]
                if any(p[k] > q[k + 3] or q[k] > p[k + 3] for k in range(3)):
                    continue
                over = (now[x] ^ now[y]).volume()
                if over > 1e-3:
                    hits.setdefault((x, y), (over, u))
    return hits, len(samples)


def check(a) -> list:
    from .checks import R
    from .geom import manifold
    m, out, still = a.mechanism, [], np.eye(4)
    mans = {p.id: manifold(p.placed) for p in a.parts}

    def pose(pid):
        return lambda u: m.poses(u).get(pid, still)
    for x, y, u0, u1, speed, what in m.pairs:
        g, u, n = turning_gap(mans[x], mans[y], pose(x), pose(y), u0, u1, speed)
        ok = g >= 0.02
        out.append(R("ME1", f"{x} / {y}", ok, "C", f"{what}: never closer than {g:.2f} mm ({n} positions, spaced so that none "
                     "in between can touch)" if ok else f"{what}: they touch at step {u:.2f}", measured=g, limit=0.02))
    hits, n = _sample(mans, m)
    text = "; ".join(f"{x} / {y} overlap by {o:.2f} mm3 at step {u:.2f}" for (x, y), (o, u) in list(hits.items())[:4])
    out.append(R("ME2", "whole machine", not hits, "S", text or f"no two of the {len(mans)} parts overlap in {n} sampled positions",
                 measured=max((o for o, _ in hits.values()), default=0.0), limit=0.0))
    if m.station:
        gear, shaft, law = m.station
        plays = [free_play(gear, shaft, float(t), law) for t in np.arange(0, 360, 2.0)]
        lo, hi = min(min(p) for p in plays), max(max(p) for p in plays)
        out.append(R("ME3", "drive and lock", lo >= 0 and hi <= m.max_play, "S",
                     f"in all 180 sampled gear positions the letter is driven or blocked; it can wobble at most {hi:.1f} degrees",
                     measured=hi, limit=m.max_play))
    for text, u, front in m.shows:
        ps = m.poses(u)
        ok = all(np.allclose((ps[q] @ a.part(q).pose)[:3, 2], [0, 1, 0], atol=1e-6) for q in front)   # faces print downward
        out.append(R("ME4", text, ok, "C", f"after {u:g} turns of the crank {'they are all' if ok else 'not all are'} in front"))
    floor = min(p.placed.bounds[0, 2] for p in a.parts)
    for pid, ax, az, need in m.spins:
        low = az - radius(a.part(pid), ax, az) - floor
        out.append(R("ME8", pid, low >= need, "C", f"its lowest point in any position is {low:.1f} mm above the floor (needs {need:g} mm"
                     + (", room for knuckles)" if need >= 20 else ")"), measured=low, limit=need))
    ang, way, _, h, _ = support_angle(a.parts)
    out.append(R("ME5", "balance", ang >= m.min_tilt, "C", f"stands until tilted {ang:.0f} degrees (weakest: {way}); centre of mass "
                 f"{h:.0f} mm above the floor, all parts taken as equally dense", measured=ang, limit=m.min_tilt))
    return out + list(m.estimates(a) if m.estimates else [])

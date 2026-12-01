"""Gear name wall: turn the crank and the letters of a name appear one by one.

World frame (assembled): x right, y back, z up; the gear centres are at z = 0 and the prism axes at y = 0.
Every part is planned for printing without supports except the crank arm, and is too big for the small-parts cylinder.

Mechanism. Six equal gears mesh in a row. Each has, on its back, a ring that blocks its prism from turning and a toothed
gap in that ring that turns the prism by 120 degrees. The gap of gear k comes round one sixth of a turn after the gap
of gear k-1. The back of the gear is *generated*: the prism's foot, slightly enlarged, is swept through its prescribed
motion and cut out of a blank, so drive and lock fit each other by construction. `mechanism.py` then checks it.
"""
from __future__ import annotations

import functools
import math
from typing import Literal

import numpy as np
import trimesh
from manifold3d import CrossSection, FillRule, OpType
from manifold3d import Manifold as M
from pydantic import Field, field_validator
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from ..geom import from_manifold
from ..models import Assembly, Part, Step, StrictParams
from ..names import clean_name
from . import wall_art

N, PITCH = 6, 72.0
IN = 18.2                                   # prism axis to the visible face
PANEL, RAIL = 1.8, 3.0                      # panel thickness, height of its dovetail rail
BODY_IN = IN - PANEL - 0.15
Z0, Z1 = 40.0, 124.0                        # prism body
TEETH, MOD = 24, 3.0                        # front gears
PT, PM = 15, 1.7                            # prism pinion
MOVE, SLOT = 54.0, 60.0                     # a prism turns during 54 of the 60 degrees that belong to it
LOCK = 5.0                                  # inner radius of the locking triangle
WEB0, WEB1 = -24.8, -14.8                   # front gears, front and back of the disc
RING = -LOCK - 0.25                         # back of the locking ring
CRANK = (0.0, -math.sqrt(54.7**2 - 12**2))    # crank axis (x, z)
COMP = (-48.0, CRANK[1])                    # intermediate wheel
BACK0, BACK1 = 37.5, 42.0
FLOOR, XL, SEAM, ZTOP = -106.0, 230.0, 18.0, 138.4
PIN, WALL = 8.0, 6.0
BEAM_PINS = (-144, -72, 72, 144)
TURNS_PER_LETTER = 1.0

SCHEMES = {                                 # frame, gear a, gear b, accent, ink, paper, letter paper, letter ink
    "orange-blue": ("white", "orange", "blue", "black", "black", "white", "orange", "black"),
    "blue-green": ("white", "blue", "green", "black", "black", "white", "blue", "white"),
    "orange-green": ("white", "orange", "green", "black", "black", "white", "green", "white"),
    "calm-blue": ("white", "blue", "white", "black", "black", "white", "blue", "white"),
}
COLOURS = {"white": "#f4f2ec", "black": "#1b1b1d", "orange": "#f08a24", "blue": "#2467b3", "green": "#3f9b57"}


class Params(StrictParams):
    name: str = Field("Isabel", description="Up to 6 letters, Latin or Cyrillic; shorter names get hearts at the ends")
    font: str = Field("nunito", description="Lettering: " + ", ".join(wall_art.FONTS))
    letter_style: Literal["solid", "sticker", "pattern"] = Field("sticker", description="How the letter panels are drawn")
    scheme: Literal["orange-blue", "blue-green", "orange-green", "calm-blue"] = Field("orange-blue", description="Spool colours")
    clearance: float = Field(0.2, ge=0.12, le=0.45, description="Gap per side between sliding parts (mm)")
    lowercase: bool = Field(False, description="First letter capital, the rest small")

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        v = clean_name(v, extra="")
        if not 1 <= len(v) <= N:
            raise ValueError(f"the wall has {N} places, so the name must have 1 to {N} letters")
        return v

    @field_validator("font")
    @classmethod
    def _font(cls, v):
        if v not in wall_art.FONTS:
            raise ValueError("unknown font; choose from " + ", ".join(wall_art.FONTS))
        return v


# ---- solids in the world frame ------------------------------------------------------------------
def _cs(poly) -> CrossSection:
    rings = []
    for g in getattr(poly, "geoms", [poly]):
        rings += [np.array(g.exterior.coords)[:-1]] + [np.array(h.coords)[:-1] for h in g.interiors]
    return CrossSection(rings, FillRule.EvenOdd)


def _rot(m, axis):
    mats = {"y": [[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0]], "x": [[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0]]}
    return m.transform(np.array(mats[axis], float))


def ez(poly, z0, z1):
    return M.extrude(_cs(poly), z1 - z0).translate((0, 0, z0))


def ey(poly, y0, y1):
    """Outline in (x, z), from y0 to y1."""
    return _rot(M.extrude(_cs(poly), y1 - y0), "y").translate((0, y1, 0))


def ex(poly, x0, x1):
    """Outline in (y, z), from x0 to x1."""
    return _rot(M.extrude(_cs(poly), x1 - x0), "x").translate((x0, 0, 0))


def cube(x0, x1, y0, y1, z0, z1):
    return M.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def disc(r, x=0.0, z=0.0, seg=24):
    return Point(x, z).buffer(r, quad_segs=seg)


def ycone(r0, r1, y0, y1, x, z):
    """Frustum along y: radius r0 at y0 and r1 at y1."""
    return _rot(M.cylinder(y1 - y0, r1, r0, 96), "y").translate((x, y1, z))


def union(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = out + m
    return out


def eased_x(poly, x0, x1, e=1.2):
    """Extrusion along x whose two end faces have chamfered outlines."""
    small = poly.buffer(-e, join_style="mitre")
    return ex(poly, x0 + e, x1 - e).hull() + M.batch_hull([ex(small, x0, x1), ex(poly, x0 + e, x1 - e)])


# ---- gears ----------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def gear_outline(teeth: int, mod: float, shift: float = 0.0, backlash: float = 0.25) -> Polygon:
    """Involute gear, generated by rolling a rack cutter. Tooth 0 points along +x."""
    rp, a20 = teeth * mod / 2, math.tan(math.radians(20))
    tip, half = 1.25 * mod - shift * mod, math.pi * mod / 4 + backlash / 2
    hi = 1.6 * mod + shift * mod
    cut = Polygon([(rp - tip, -(half - (tip) * a20) - 0), (rp - tip, half - tip * a20), (rp + hi, half + hi * a20), (rp + hi, -half - hi * a20)])
    if shift:
        half2 = half - 0.0
        cut = Polygon([(rp - tip, half2 - tip * a20), (rp + hi, half2 + hi * a20), (rp + hi, -half2 - hi * a20), (rp - tip, -half2 + tip * a20)])
    reach = 2.6 * mod
    spaces = [affinity.rotate(affinity.translate(cut, 0, s), -s / rp, (0, 0), use_radians=True) for s in np.linspace(-reach, reach, 41)]
    space = unary_union(spaces)
    blank = disc(rp + mod * (1 + shift), seg=64)
    for i in range(teeth):
        blank = blank.difference(affinity.rotate(space, (i + 0.5) * 360 / teeth, (0, 0)))
    blank = blank.simplify(0.01)
    return max(getattr(blank, "geoms", [blank]), key=lambda g: g.area)


def tri(inr: float) -> Polygon:
    """Triangle with a flat side toward -y."""
    r = 2 * inr
    return Polygon([(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in (-150, -30, 90)])


def prism_angle(theta: float) -> float:
    """Prescribed motion (degrees) of an even prism; its gear is at `theta` degrees past the start of the slot."""
    turn = math.floor(theta / 360)
    t = theta - 360 * turn
    d = min(max((t - (SLOT - MOVE) / 2) / MOVE, 0), 1)
    return 120 * (turn + d)


def foot(grow: float = 0.0):
    """The part of the prism that the gear drives and blocks."""
    pin = affinity.rotate(gear_outline(PT, PM), -90, (0, 0))
    t = tri(LOCK)
    if grow:
        pin, t = pin.buffer(grow, join_style="round", quad_segs=2), tri(LOCK + grow)
    return ez(pin, 25.5 - (0.3 if grow else 0), Z0 + (0.01 if not grow else 3)) + ez(t, 15.2 - (0.5 if grow else 0), 26.0)


@functools.lru_cache(maxsize=None)
def gear_back(grow: float):
    """Generated drive-and-lock ring of an even gear centred on the y axis, at the start of its slot."""
    rp = PT * PM / 2
    tip = -(rp - 1.05 * PM + 0.25)
    # toothed sector: only where the pinion can be while it turns (the gear turns from 12 o'clock towards +x)
    sector = Polygon([(0, 0)] + [(80 * math.cos(a), 80 * math.sin(a)) for a in np.radians(np.linspace(64, 176, 24))])
    ring = disc(24, seg=24).difference(disc(14.9, seg=24))
    teeth = disc(32.3, seg=32).difference(disc(23.5, seg=32)).intersection(sector)
    blank = ey(ring, WEB1 - 0.01, RING) + ey(teeth, WEB1 - 0.01, tip)
    f, cuts = foot(grow), []
    for th in np.arange(-40, 100.01, 1.0):                # undo the gear's own rotation: the foot seen from the gear
        cuts.append(f.rotate((0, 0, min(prism_angle(th), 120) if th > 0 else 0)).rotate((0, -th, 0)))
    for i in range(0, len(cuts), 24):
        blank = (blank - M.batch_boolean(cuts[i:i + 24], OpType.Add)).simplify(0.01)
    keep = [b for b in blank.decompose() if b.volume() > 8 and b.bounding_box()[1] <= WEB1 + 0.001]
    return union(*keep).simplify(0.03)


# ---- parts -------------------------------------------------------------------------------------------
PRINT = {                                   # world -> print rotations
    "front_down": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float),     # world +y becomes up
    "back_down": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float),      # world -y becomes up
    "up": np.eye(3),
    "flip": np.diag([1.0, -1.0, -1.0]),
    "side": np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float),            # world +x becomes up
}


def part(pid, man, how, colour, world=None, **kw) -> Part:
    """`man` is in the world frame (or in a local one that `world` maps to it)."""
    m = from_manifold(man)
    t = np.eye(4)
    t[:3, :3] = PRINT[how]
    m.apply_transform(t)
    lo, hi = m.bounds
    shift = np.eye(4)
    shift[:3, 3] = (-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])
    m.apply_transform(shift)
    pose = np.linalg.inv(shift @ t)
    if world is not None:
        pose = world @ pose
    return Part(pid, None, colour, pose, mesh_override=m, source="mesh", **kw)


def gx(k: int) -> float:
    return (k - (N - 1) / 2) * PITCH


def Rz(a, at=(0, 0, 0)):
    return trimesh.transformations.rotation_matrix(math.radians(a), (0, 0, 1), at)


def Ry(a, at=(0, 0, 0)):
    return trimesh.transformations.rotation_matrix(math.radians(a), (0, 1, 0), at)


def T(x=0.0, y=0.0, z=0.0):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def spool_holes():
    return unary_union([disc(5.2, 20.5 * math.cos(a), 20.5 * math.sin(a)) for a in np.arange(6) * math.pi / 3 + math.pi / 6])


def gear(even: bool, grow: float):
    """Front gear centred on the y axis at the start of its slot. Odd gears are mirror images, half a tooth round."""
    outline = affinity.rotate(gear_outline(TEETH, MOD, 0.0), 0 if even else 7.5, (0, 0))
    web = outline.difference(disc(6.5 + 0.3))
    e = 0.8
    small = web.buffer(-e, join_style="round", quad_segs=3)
    g = ey(web, WEB0 + e, WEB1) + ey(small, WEB0, WEB1) + ey(web.buffer(-e / 2, quad_segs=3), WEB0 + e / 2, WEB1)
    b = gear_back(grow)
    g = g + (b if even else b.mirror((1, 0, 0)))
    # timing arrow: a shallow dot near the rim that must point up when the toy is put together
    return (g - ey(disc(2.2, 0, 28.5), WEB0 - 1, WEB0 + 1.0)).simplify(0.02)


def prism(c: float):
    t = tri(BODY_IN).buffer(-1.0, quad_segs=1).buffer(1.0, quad_segs=6).intersection(tri(BODY_IN))
    body = ez(t, Z0, Z1)
    groove = Polygon([(-7 - c, -BODY_IN - 1), (7 + c, -BODY_IN - 1), (7 + c, -BODY_IN), (10.5 + c, -BODY_IN + RAIL + c), (-10.5 - c, -BODY_IN + RAIL + c), (-7 - c, -BODY_IN)])
    for a in (0, 120, 240):
        body = body - ez(affinity.rotate(groove, a, (0, 0)), Z0 + 6.4, Z1 + 1)
        for i in range(1, 19):                             # the groove runs out at 45 degrees, so it needs no support
            g = affinity.rotate(affinity.translate(groove, 0, -0.2 * i), a, (0, 0))
            body = body - ez(g, Z0 + 6.4 - 0.2 * i, Z0 + 6.5)
    body = body - ez(disc(4.3 + c), Z1 - 14, Z1 + 1)
    return union(body, foot(), ez(disc(5.0), 7.4, 16.0))


def panel_blank(c: float):
    """Front panel in the frame of a prism whose axis is the z axis."""
    h = math.sqrt(3) * IN                                  # neighbouring panels meet on the 30 degree bisector
    k = math.sqrt(3)
    plate = Polygon([(-h + 2, -IN), (h - 2, -IN), (h - 1.5, -IN + 0.6), (h - k * PANEL - 0.35, -IN + PANEL),
                     (-h + k * PANEL + 0.35, -IN + PANEL), (-h + 1.5, -IN + 0.6)])
    q = -IN + PANEL
    rail = Polygon([(-7, q - 0.5), (7, q - 0.5), (7, q + 0.15), (9.2, q + 2.35), (9.2, q + RAIL - 0.4), (8.8, q + RAIL), (-8.8, q + RAIL), (-9.2, q + RAIL - 0.4), (-9.2, q + 2.35), (-7, q + 0.15)])
    outline = box(-h, Z0 + 0.4, h, Z1 - 0.3)
    outline = outline.intersection(box(-h + 2, Z0 + 0.4, h - 2, Z1 - 0.3).buffer(-2.5).buffer(2.5).buffer(0.5, join_style="mitre"))
    return (ez(plate, Z0 + 0.4, Z1 - 0.3) + ez(rail, Z0 + 6.6, Z1 - 0.3)) ^ ey(outline, -IN - 1, 0)


def jigsaw(gap: float):
    """Everything to the left of the seam (x, z)."""
    left = box(-400, -300, SEAM, 300)
    for z in (-70, -35, 0, 30, 60, 90, 118):
        left = left.difference(Polygon([(SEAM + 1, z - 4), (SEAM - 5.5, z - 7), (SEAM - 5.5, z + 7), (SEAM + 1, z + 4)]))
    return left.buffer(-gap / 2, join_style="mitre")


def chassis(left: bool, c: float):
    side = jigsaw(0.3) if left else box(-400, -300, 400, 300).difference(jigsaw(-0.3))
    ks = [k for k in range(N) if (gx(k) < SEAM) == left]
    sx = -1 if left else 1
    plate = box(-XL, FLOOR + 6, XL, ZTOP).intersection(side)
    for x in map(gx, range(N)):                            # material nobody sees or needs: windows behind the letters and gears
        if abs(x - SEAM) < 20:
            plate = plate.difference(box(x + 2, 48, x + 24, 118).buffer(-4).buffer(4))
        else:
            plate = plate.difference(box(x - 24, 48, x + 24, 118).buffer(-4).buffer(4))
        if not (x == gx(2) or x == gx(1) or x == gx(3)):
            plate = plate.difference(box(x - 24, -74, x + 24, -24).buffer(-4).buffer(4))
    out = ey(plate, BACK0, BACK1)
    wall = box(-XL, FLOOR + 6, -XL + WALL, ZTOP) if left else box(XL - WALL, FLOOR + 6, XL, ZTOP)
    out = out + ey(wall, WEB0, BACK1)
    out = out + ey(box(-XL, FLOOR + 6, XL, FLOOR + 14).intersection(side), -8.4, BACK1)            # bottom rib
    out = out + ey(box(-30, FLOOR + 6, 158, FLOOR + 20).intersection(side), 12.0, BACK1)             # rib for the middle pin
    out = out + ey(box(SEAM - 13, FLOOR + 6, SEAM + 10, 13).intersection(side), 12.0, BACK1)         # seam flange
    for k in ks:
        x = gx(k)
        block = box(x - 12, -12, x + 12, 14.6).intersection(side)
        out = out + ey(block, 7.5, BACK1) + ey(box(x - 8, 4, x + 8, 11.5), -8.4, BACK1)
        out = out + ey(disc(8, x), WEB1 + 0.4, BACK1) + ey(disc(6.5, x), WEB0 - 0.5, BACK1)
        out = out + ey(disc(3.4, x), -29.6, WEB0) + ycone(5.2, 3.4, -31.4, -29.6, x, 0) + ey(disc(5.2, x), -32.0, -31.4)
        out = out - ez(Point(x, 0).buffer(5.0 + c, quad_segs=16), 7.0, 20)
    if left:
        for (x, z), end in ((COMP, WEB0 + 1), (CRANK, -33.0)):
            out = out + ey(disc(10, x, z), 5.4, BACK1) + ey(disc(5.5, x, z), end, BACK1)
    h = PIN / 2 + 0.2
    for x in BEAM_PINS:
        if (x < SEAM) == left:
            out = out - ey(box(x - h, 131 - h, x + h, 131 + h), 30, 50)
    out = out - ex(box(-16 - h, -93 - h, -16 + h, -93 + h), *((-250, -200) if left else (200, 250)))  # foot pins
    return out - ex(box(22 - h, -93 - h, 22 + h, -93 + h), -40, 160)


def compound():
    wheel = gear_outline(36, 2.0, -0.3).difference(disc(5.5 + 0.3))
    pin = affinity.rotate(gear_outline(12, 3.0, 0.3), 0, (0, 0)).difference(disc(5.5 + 0.3))
    return ey(wheel, -4, 4) + ey(pin, WEB0 + 0.6, 0)


def crank():
    pin = gear_outline(12, 2.0, 0.3)
    bore = disc(5.5 + 0.3)
    arm = unary_union([disc(13), disc(10.5, 31), disc(14, -28), Polygon([(-28, -13), (0, -12), (31, -10.5), (31, 10.5), (0, 12), (-28, 13)])])
    e = 1.2
    body = ey(pin, -4, 4) + ey(disc(9), -34.5, 0)
    body = body + ey(arm, -41, -34.0) + ey(arm.buffer(-e), -42, -34.0)
    knob = ycone(8.5, 10.0, -70, -41, 31, 0) + ycone(7.0, 8.5, -71.5, -70, 31, 0)
    return (body + knob) - ey(bore, -33.4, 5)


def keeper(c: float):
    top = -44.0
    p = box(-92, FLOOR + 6.2, 26, top)
    for (x, z), r in ((COMP, 21.9 + 0.6), (CRANK, 9.0 + 0.5)):
        p = p.difference(disc(r, x, z)).difference(box(x - r, z, x + r, top + 1))
    return ey(p.buffer(-1.5, quad_segs=6).buffer(1.5, quad_segs=6), -13.0, -8.8)


def beam(left: bool, c: float):
    x0, x1 = (-XL - 4, -0.1) if left else (0.1, XL + 4)
    yz = box(WEB0 - 1.7, Z1 + 0.6, 46, ZTOP + 4.2)
    b = cube(x0, x1, WEB0 - 1.7, 46, Z1 + 0.6, ZTOP + 4.2)
    e = 2.0
    for y, s in ((WEB0 - 1.7, 1), (46, -1)):
        b = b - ex(Polygon([(y - s, ZTOP + 4.2 - e), (y + s * e, ZTOP + 5.2), (y - s, ZTOP + 5.2)]), x0 - 1, x1 + 1)
    b = b - cube(-XL - c, XL + c, BACK0 - c, BACK1 + c, 0, ZTOP + 0.2)
    xs = (-XL - c, -XL + WALL + c) if left else (XL - WALL - c, XL + c)
    b = b - cube(*xs, WEB0 - c, BACK1 + c, 0, ZTOP + 0.2)
    keep = unary_union([box(-400, -15, 400, -11), box(-400, 8, 400, 12), *(disc(11, gx(k)) for k in range(N)),
                        *(box(q - 8, -26, q + 8, 60) for q in BEAM_PINS), *(box(gx(k) - 2, -60, gx(k) + 2, 60) for k in range(N))])
    inside = box(max(x0, -XL + WALL) + 4, -24, min(x1, XL - WALL) - 4, 33).difference(keep)
    b = b - ez(inside.buffer(-1).buffer(1), 0, ZTOP + 1.4)
    for k in range(N):
        if (gx(k) < 0) == left:
            b = b + ez(Point(gx(k), 0).buffer(4.3, quad_segs=16), Z1 - 11, ZTOP) + ez(Point(gx(k), 0).buffer(8, quad_segs=16), Z1 + 0.35, ZTOP)
    h = PIN / 2 + 0.2
    for x in (q for q in BEAM_PINS if (q < 0) == left):
        b = b - ey(box(x - h, 131 - h, x + h, 131 + h), -20.3, 60)
    return b


def foot_end(left: bool, c: float):
    s = -1 if left else 1
    x0, x1 = sorted((s * 236.0, s * 170.0))
    b = cube(x0, x1, -95, 85, FLOOR, FLOOR + 20)
    b = b ^ M.hull(cube(x0, x1, -95, 85, FLOOR, FLOOR + 12) + cube(x0 + 8, x1 - 8, -80, 70, FLOOR, FLOOR + 20))
    for y0, y1 in ((-81, -36), (56, 71)):
        b = b - ez(box(x0 + 14, y0, x1 - 14, y1).buffer(-4).buffer(4), FLOOR - 1, FLOOR + 30)
    f = FLOOR + 6 - 0.2
    lo, hi = sorted((s * (XL + c), s * (XL - WALL - c)))
    inner = sorted((s * (XL + c), s * 160))
    b = b - cube(lo, hi, WEB0 - c, BACK1 + c, f, 0) - cube(*inner, BACK0 - c, BACK1 + c, f, 0) - cube(*inner, -8.4 - c, BACK1 + c, f, FLOOR + 14.2) \
        - cube(*inner, -8.4 - c, BACK1 + c, f, 0)
    h = PIN / 2 + 0.2
    return b - ex(box(-16 - h, -93 - h, -16 + h, -93 + h), x0 - 1, x1 + 1)


def foot_mid(c: float):
    x0, x1 = -20.0, 56.0
    b = cube(x0, x1, -24, 85, FLOOR, FLOOR + 17)
    f = FLOOR + 6 - 0.2
    b = b - cube(x0 - 1, x1 + 1, -8.4 - c, BACK1 + c, f, 0)
    b = b - cube(x0 - 1, 26 + c, -13.0 - c, -8.0, f, 0)
    h = PIN / 2 + 0.2
    # two cheeks rise beside the rib so that the pin has something to hold
    return b - ex(box(22 - h, -93 - h, 22 + h, -93 + h), x0 - 1, x1 + 1)


def bar(left: bool, c: float):
    s = -1 if left else 1
    lo, hi = sorted((s * (XL - 8.6), s * 11.0))
    xs = [gx(k) for k in range(N) if (gx(k) < 0) == left]
    p = unary_union([box(lo, -9, hi, 9), *(disc(12.5, x) for x in xs)])
    for x in xs:                                # keyholes: big holes go over the pegs, then the bar slides outward
        big = x + s * 9.0
        p = p.difference(unary_union([disc(5.6, big), disc(3.7, x), box(min(x, big), -3.7, max(x, big), 3.7)]))
    b = ey(p, -29.3, -25.6)
    # the inner end leans so that the keystone is trapped between the two bars
    return b - _wedge(0.1)


def _wedge(g: float = 0.0, top: float = 60.0, low: float = -30.0):
    """Keystone body: narrower at the bottom and at the front."""
    def outline(extra):
        w = lambda z: 10.5 + (z + 9) * 0.12 + extra
        return Polygon([(-w(low), low), (w(low), low), (w(top), top), (-w(top), top)])
    return M.batch_hull([ey(outline(g), -29.3 - (1 if g else 0), -29.2), ey(outline(g + 3.0), -25.65, -25.6 + (1 if g else 0))])


def keystone():
    body = _wedge() ^ cube(-60, 60, -40, 0, -9, 9.5)
    heart = affinity.translate(affinity.scale(wall_art.heart(), 40, 40, origin=(0, 0)), 0, 17.5)
    return body + ey(heart.buffer(1.0), -29.3, -25.6)


def pin_solid(c: float, axis: str, at):
    h = PIN / 2 - c / 2 + 0.1
    oct_ = Polygon([(-h, -h + 1), (-h + 1, -h), (h - 1, -h), (h, -h + 1), (h, h - 1), (h - 1, h), (-h + 1, h), (-h, h - 1)])
    if axis == "y":
        return ey(affinity.translate(oct_, at[0], at[1]), -20.0, 46.0)
    return ex(affinity.translate(oct_, at[0], at[1]), *at[2])


class GearNameWall:
    id = "gear-name-wall"
    title = "Gear name wall"
    min_age_months = 36
    Params = Params

    def build(self, p: Params) -> Assembly:
        c = p.clearance
        frame, ga, gb, accent, ink, paper, lpaper, link = (COLOURS[x] for x in SCHEMES[p.scheme])
        parts: list[Part] = []
        steps: list[Step] = []

        def add(pt: Part, removal, hint, held=None):
            parts.append(pt)
            steps.append(Step(pt.id, removal, hint, held))
        add(part("chassis_left", chassis(True, c), "back_down", frame), [], "Lay the left half on its back.")
        add(part("chassis_right", chassis(False, c), "back_down", frame), [(0, -120, 0)], "Press the right half down into the jigsaw seam.")
        x, z = COMP
        cp = compound().rotate((0, mesh_offsets()["comp"], 0)).translate((x, 0, z))
        add(part("middle_wheel", cp, "back_down", accent), [(0, -90, 0)], "Slide the middle wheel onto its peg.")
        ck = crank().rotate((0, mesh_offsets()["crank"], 0)).translate((CRANK[0], 0, CRANK[1]))
        add(part("crank", ck, "back_down", gb, supports_ok=True), [(0, -90, 0)], "Slide the crank onto its peg.")
        add(part("keeper", keeper(c), "front_down", frame), [(0, 0, -120)], "Push the keeper up from below; it holds wheel and crank.")
        add(part("foot_middle", foot_mid(c), "up", frame), [(0, 0, -80)], "Put the middle foot under the seam.")
        add(part("foot_left", foot_end(True, c), "up", frame), [(0, 0, -80)], "Put on the left foot.")
        add(part("foot_right", foot_end(False, c), "up", frame), [(0, 0, -80)], "Put on the right foot.")
        add(part("pin_foot_left", pin_solid(c, "x", (-16, -93, (-236, -170))), "back_down", accent), [(-90, 0, 0)], "Lock the left foot with a pin.")
        add(part("pin_foot_right", pin_solid(c, "x", (-16, -93, (170, 236))), "back_down", accent), [(90, 0, 0)], "Lock the right foot with a pin.")
        add(part("pin_foot_middle", pin_solid(c, "x", (22, -93, (-12, 56))), "back_down", accent), [(90, 0, 0)], "Lock the middle foot with a pin.")
        body = prism(c)
        for k in range(N):
            w = T(gx(k))
            add(part(f"prism_{k + 1}", body, "flip", gb, w), [(0, 0, 150)], "Lower the prism until its foot drops into the hole.", held=1.0)
        faces = wall_art.faces(p.name, p.font, p.letter_style, p.lowercase, N)
        blank = panel_blank(c)
        kinds = ("pattern", "name", "caterpillar")
        for k in range(N):
            s = 1 if k % 2 == 0 else -1
            for f, kind in enumerate(kinds):
                base, inks = (paper, {"ink": ink, "accent": ga}) if kind != "name" else (lpaper, {"ink": link, "accent": ink if link == paper else paper})
                w = T(gx(k)) @ Rz(s * (0, -120, 120)[f])
                pt = part(f"{kind}_{k + 1}", blank, "front_down", base, w)
                pt.inlay = []
                for colour, poly in faces[kind][k]:
                    poly = poly.intersection(box(-wall_art.W / 2, -wall_art.H / 2, wall_art.W / 2, wall_art.H / 2))
                    if poly.is_empty:
                        continue
                    inlay = from_manifold(ey(affinity.translate(poly, 0, (Z0 + Z1) / 2), -IN, -IN + 0.6))
                    inlay.apply_transform(np.linalg.inv(pt.pose) @ w)
                    col = {"ink": inks["ink"], "accent": inks["accent"], "paper": base, "white": COLOURS["white"], "black": COLOURS["black"], "orange": COLOURS["orange"], "blue": COLOURS["blue"]}[colour]
                    pt.inlay.append((col, inlay))
                add(pt, [(0, 0, 150)], {"pattern": "Slide in the pattern panel.", "name": "Slide in the letter panel.", "caterpillar": "Slide in the caterpillar panel."}[kind], held=1.2)
        for left in (True, False):
            side = "left" if left else "right"
            add(part(f"beam_{side}", beam(left, c), "flip", frame), [(0, 0, 60)], "Lower the beam so that its pins enter the prisms.", held=1.0)
        for x in BEAM_PINS:
            add(part(f"pin_beam_{x}".replace("-", "m"), pin_solid(c, "y", (x, 131)), "side", accent), [(0, 90, 0)], "Lock the beam with a pin from the back.")
        for k in range(N):
            even = k % 2 == 0
            w = T(gx(k)) @ Ry((1 if even else -1) * -60 * k)
            add(part(f"gear_{k + 1}", gear(even, 0.25), "front_down", ga if even else gb, w), [(0, -60, 0)],
                f"Slide on gear {k + 1} with its dot at {((12 - k * 2) if even else k * 2) % 12 or 12} o'clock.")
        for left in (True, False):
            s = -1 if left else 1
            add(part("bar_left" if left else "bar_right", bar(left, c), "front_down", frame), [(-s * 9.0, 0, 0), (0, -60, 0)],
                "Hang the bar on the pegs and slide it outward.")
        add(part("keystone", keystone(), "back_down", ga), [(0, 0, 62), (0, -60, 0)], "Drop the heart between the bars; it locks them.")
        a = Assembly("gear-name-wall", parts, steps, self.min_age_months, notes=[
            "Made to be watched, with an adult turning the crank. The open gears can pinch small fingers.",
            "Gears must be put on with their dots as shown, or the letters appear in the wrong order.",
            "Panels carry a 0.6 mm inlay in other colours, printed face down on the bed."])
        a.mechanism = mechanism()
        return a


# ---- motion -------------------------------------------------------------------------------------------
def mesh_offsets() -> dict:
    """Angles (degrees about y) that put the teeth of wheel and crank into the gaps of their partners."""
    # gear 3 (even, centre -36) has tooth 0 along +x; rotation Ry(t) turns a point at polar angle a (x to z) to a - t
    cx, cz = COMP[0] - gx(2), COMP[1]
    ang = math.degrees(math.atan2(cz, cx))                  # direction gear 3 -> middle wheel
    phase3 = -60 * 2                                        # its clocking, degrees about y
    tooth = (ang + phase3) % 15 / 15                        # fraction of a tooth of gear 3 at the contact line
    comp = -(ang + 180) + 0.0                               # tooth 0 of the 12-tooth pinion on the contact line
    # gear tooth phase f at contact (ccw) needs pinion phase 0.5 - f (cw)
    comp_rot = -((ang + 180) - ((0.5 - tooth) % 1) * 30) if True else comp
    # wheel (36 teeth, fixed to the pinion) against the crank pinion on its +x side
    f = (0 + comp_rot) % 10 / 10
    crank_rot = -(180 - ((0.5 - f) % 1) * 30)
    return {"comp": comp_rot, "crank": crank_rot}


def mechanism():
    from ..mechanism import Mechanism

    def poses(u: float) -> dict[str, np.ndarray]:
        """Displacement of every moving part after `u` letter steps, relative to the assembled pose."""
        out = {}
        for k in range(N):
            s = 1 if k % 2 == 0 else -1
            out[f"gear_{k + 1}"] = Ry(s * 60 * u, (gx(k), 0, 0))
            turn = Rz(s * (prism_angle(60 * (u - k)) if u > k else 0), (gx(k), 0, 0))
            for pid in (f"prism_{k + 1}", f"pattern_{k + 1}", f"name_{k + 1}", f"caterpillar_{k + 1}"):
                out[pid] = turn
        out["middle_wheel"] = Ry(-120 * u, (COMP[0], 0, COMP[1]))
        out["crank"] = Ry(360 * u, (CRANK[0], 0, CRANK[1]))
        return out
    v = math.radians(60) * 33 + math.radians(60 * 120 / MOVE) * 15     # gear rim plus prism foot, mm per step
    front = {k: [f"{k}_{i + 1}" for i in range(N)] for k in ("pattern", "name", "caterpillar")}
    shows = [(f"turn {j}: only the first {j} letters", j, front["name"][:j] + front["pattern"][j:]) for j in range(1, N)]
    return Mechanism(
        poses=poses, steps=N, scenes=3,
        pairs=[("gear_1", "prism_1", 0, N, v, "drive and lock, even letters"),
               ("gear_2", "prism_2", 0, N, v, "drive and lock, odd letters"),
               ("gear_1", "gear_2", 0, 0.25, 2 * math.radians(60) * 39, "gear teeth, one full tooth"),
               ("gear_3", "middle_wheel", 0, 0.25, math.radians(60) * 39 + math.radians(120) * 22, "gear teeth, one full tooth"),
               ("middle_wheel", "crank", 0, 1 / 12, math.radians(120) * 38 + 2 * math.pi * 15, "gear teeth, one full tooth")],
        station=(*station(), prism_angle), gears=((12, 12), (36, TEETH)),
        shows=[("start: patterns", 0, front["pattern"]), *shows, (f"turn {N}: the name", N, front["name"]),
               (f"turn {2 * N}: the caterpillar", 2 * N, front["caterpillar"]), (f"turn {3 * N}: patterns again", 3 * N, front["pattern"])],
        estimates=strength)


def strength(a: Assembly, push: float = 15.0, arm: float = 31.0, limit: float = 45.0):
    """Lewis bending stress in each tooth if the machine is blocked and someone still pushes the knob with `push` N.
    45 MPa is a typical bending strength for PLA or PETG loaded along its layers. A screening figure, not evidence."""
    from ..checks import R
    from ..mechanism import support_angle
    f1 = push * arm / 12
    f2 = f1 * 36 / 18
    f3 = f2 * 36 / 28
    for what, f, b, m, y in (("crank teeth", f1, 8.0, 2.0, 0.25), ("middle wheel, small teeth", f2, 10.0, 3.0, 0.25),
                             ("front gear teeth", f2, 10.0, 3.0, 0.34), ("letter drive teeth", f3, 6.8, PM, 0.29)):
        s = f / (b * m * y)
        yield R("ME6", what, "pass" if s < limit / 2 else "warn", "H",
                f"about {s:.0f} MPa when jammed and pushed with {push:.0f} N, {limit / s:.1f} times below a typical breaking stress",
                measured=s, limit=limit / 2, suggestion=None if s < limit / 2 else "Never force a stuck crank: this breaks first.")
    mass = support_angle(a.parts)[4] / 1e6 * 1.25 * 0.5        # kg, about half solid
    need = mass * 9.81 * 85 / (ZTOP + 4 - FLOOR)               # the feet reach at least 85 mm front and back
    yield R("ME7", "push at the top", "pass" if need > 4 else "warn", "H",
            f"estimated mass {mass:.1f} kg; a steady push of about {need:.0f} N at the top edge tips it over", measured=need, limit=4)


def station(grow: float = 0.25):
    """One gear and one prism, for the drive-and-lock check."""
    return gear(True, grow), union(foot(), ez(disc(5.0), 8.6, 16.0))

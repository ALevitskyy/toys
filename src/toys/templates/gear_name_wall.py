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
from .wall_themes import THEMES, Theme, circle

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
BACK0, BACK1, BEAM_BACK = 37.5, 40.1, 43.0
FOOT0, FOOT1, FLOOR, XL, SEAM, ZTOP = -126.0, -86.0, -106.0, 230.0, 18.0, 138.4
PIN, WALL = 8.0, 6.0
BEAM_PINS, PIN_Z = (-144, -72, 72, 144), 133.0
TURNS_PER_LETTER, CH0 = 1.0, -100.0

COLOURS = {"white": "#f4f2ec", "black": "#1b1b1d", "orange": "#f08a24", "blue": "#2467b3", "green": "#3f9b57"}


class Params(StrictParams):
    name: str = Field("Isabel", description="Up to 6 letters, Latin or Cyrillic; shorter names get hearts at the ends")
    theme: str = Field("meadow", description="Look: " + ", ".join(THEMES))
    font: str = Field("", description="Lettering; empty = the theme's own. One of " + ", ".join(wall_art.FONTS))
    letter_style: Literal["", "solid", "sticker", "pattern"] = Field("", description="How letters are drawn; empty = the theme's own")
    clearance: float = Field(0.2, ge=0.12, le=0.45, description="Gap per side between sliding parts (mm)")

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
        if v and v not in wall_art.FONTS:
            raise ValueError("unknown font; choose from " + ", ".join(wall_art.FONTS))
        return v

    @field_validator("theme")
    @classmethod
    def _theme(cls, v):
        if v not in THEMES:
            raise ValueError("unknown theme; choose from " + ", ".join(THEMES))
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


POST_R = 21.4


def posts(angles):
    """Where a cap presses into its gear. The gaps between the three posts differ, so it fits one way only."""
    return [(POST_R * math.cos(math.radians(a)), POST_R * math.sin(math.radians(a))) for a in angles]


@functools.lru_cache(maxsize=None)
def _gear_blank(even: bool, grow: float):
    """Front gear centred on the y axis at the start of its slot. Odd gears are mirror images, half a tooth round."""
    outline = affinity.rotate(gear_outline(TEETH, MOD), 0 if even else 7.5, (0, 0))
    web = outline.difference(disc(6.5 + 0.3))
    e = 0.8
    g = ey(web, WEB0 + e, WEB1) + ey(web.buffer(-e, quad_segs=3), WEB0, WEB1) + ey(web.buffer(-e / 2, quad_segs=3), WEB0 + e / 2, WEB1)
    b = gear_back(grow)
    return g + (b if even else b.mirror((1, 0, 0)))


def gear(even: bool, grow: float, turn: float = 0.0, angles=(90, 210, 320)):
    """As mounted: turned to its place in the sequence, with the holes for its cap drilled in world orientation."""
    g = _gear_blank(even, grow).rotate((0, turn, 0))
    for x, z in posts(angles):
        g = g - ey(disc(3.0, x, z, 12), WEB0 - 1, WEB0 + 6.5)
    return g.simplify(0.02)


SHIFT = {"pattern": 0.0, "name": 7.0, "caterpillar": -7.0}        # where the rail sits: a panel fits only its own kind of face


def prism(c: float, even: bool = True):
    t = tri(BODY_IN).buffer(-1.0, quad_segs=1).buffer(1.0, quad_segs=6).intersection(tri(BODY_IN))
    body = ez(t, Z0, Z1)
    groove = Polygon([(-7 - c, -BODY_IN - 1), (7 + c, -BODY_IN - 1), (7 + c, -BODY_IN), (10.5 + c, -BODY_IN + RAIL + c), (-10.5 - c, -BODY_IN + RAIL + c), (-7 - c, -BODY_IN)])
    s = 1 if even else -1
    for kind, a in (("pattern", 0), ("name", -120 * s), ("caterpillar", 120 * s)):
        slot = affinity.translate(groove, SHIFT[kind], 0)
        body = body - ez(affinity.rotate(slot, a, (0, 0)), Z0 + 6.4, Z1 + 1)
        for i in range(1, 19):                             # the groove runs out at 45 degrees, so it needs no support
            g = affinity.rotate(affinity.translate(slot, 0, -0.2 * i), a, (0, 0))
            body = body - ez(g, Z0 + 6.4 - 0.2 * i, Z0 + 6.5)
    body = body - ez(disc(4.3 + c), Z1 - 14, Z1 + 1)
    body = body - ez(Polygon([(-3.4, -6.2), (3.4, -6.2), (0, -10.6)]), Z1 - 0.6, Z1 + 1)      # arrow on top: this side to the front
    return union(body, foot(), ez(disc(5.0), 7.4, 16.0))


def panel_blank(c: float, shift: float = 0.0):
    """Front panel in the frame of a prism whose axis is the z axis."""
    h = math.sqrt(3) * IN                                  # neighbouring panels meet on the 30 degree bisector
    k = math.sqrt(3)
    h -= 0.5                                               # a hair from the corner, so no neighbouring panel peeks out
    plate = Polygon([(-h + 2, -IN), (h - 2, -IN), (h - 1.5, -IN + 0.6), (h - k * PANEL - 0.35, -IN + PANEL),
                     (-h + k * PANEL + 0.35, -IN + PANEL), (-h + 1.5, -IN + 0.6)])
    q = -IN + PANEL
    rail = Polygon([(-7, q - 0.5), (7, q - 0.5), (7, q + 0.15), (9.2, q + 2.35), (9.2, q + RAIL - 0.4), (8.8, q + RAIL), (-8.8, q + RAIL), (-9.2, q + RAIL - 0.4), (-9.2, q + 2.35), (-7, q + 0.15)])
    rail = affinity.translate(rail, shift, 0)
    outline = box(-h, Z0 + 0.4, h, Z1 - 0.3)
    outline = outline.intersection(box(-h + 2, Z0 + 0.4, h - 2, Z1 - 0.3).buffer(-2.5).buffer(2.5).buffer(0.5, join_style="mitre"))
    return (ez(plate, Z0 + 0.4, Z1 - 0.3) + ez(rail, Z0 + 6.6, Z1 - 0.3)) ^ ey(outline, -IN - 1, 0)


def jigsaw(gap: float):
    """Everything to the left of the seam (x, z)."""
    left = box(-400, -300, SEAM, 300)
    for z in (-70, -35, 0, 32, 126):
        left = left.difference(Polygon([(SEAM + 1, z - 4), (SEAM - 5.5, z - 7), (SEAM - 5.5, z + 7), (SEAM + 1, z + 4)]))
    return left.buffer(-gap / 2, join_style="mitre")


def chassis(left: bool, c: float, hide=lambda x: -50.0):
    side = jigsaw(0.3) if left else box(-400, -300, 400, 300).difference(jigsaw(-0.3))
    ks = [k for k in range(N) if (gx(k) < SEAM) == left]
    sx = -1 if left else 1
    plate = box(-XL, FLOOR + 6, XL, ZTOP).intersection(side)
    for x in map(gx, range(N)):                            # the back is open: it shows the previous and next scene
        plate = plate.difference(box(x - 16, 50, x + 16, 116).buffer(-5).buffer(5))
    for x0 in np.arange(-XL + 14, XL - 30, 34.0):          # hidden behind the landscape
        x1 = x0 + 26
        top = min(hide(x) for x in np.linspace(x0 - 4, x1 + 4, 9)) - 18      # the plate is 50 mm behind the landscape: allow for parallax
        if top - (FLOOR + 22) > 10 and not any(abs(x - (x0 + x1) / 2) < 25 for x in (COMP[0], CRANK[0], SEAM)):
            plate = plate.difference(box(x0, FLOOR + 22, x1, top).buffer(-4).buffer(4))
    for x in (-206, 206):                                  # for a strap or screw that keeps it from being pulled over
        plate = plate.difference(disc(2.6, x, 92))
    out = ey(plate, BACK0, BACK1)
    wall = box(-XL, FLOOR + 6, -XL + WALL, ZTOP) if left else box(XL - WALL, FLOOR + 6, XL, ZTOP)
    out = out + ey(wall, WEB0 + 1.2, BACK1) + ey(wall.buffer(-1.2, join_style="mitre"), WEB0, BACK1) \
        + ey(wall.buffer(-0.6, join_style="mitre"), WEB0 + 0.6, BACK1)
    out = out + ey(box(-XL, FLOOR + 6, XL, FLOOR + 14).intersection(side), -8.4, BACK1)            # bottom rib
    out = out + ey(box(-46, FLOOR + 6, 158, FLOOR + 20).intersection(side), 12.0, BACK1)             # rib for the middle pin
    ends = box(-XL, FLOOR + 6, -164, FLOOR + 20) if left else box(164, FLOOR + 6, XL, FLOOR + 20)       # for the end pins
    out = out + ey(ends, 12.0, BACK1)
    out = out + ey(box(SEAM - 13, FLOOR + 6, SEAM + 10, 13).intersection(side), 12.0, BACK1)         # seam flange
    for k in ks:
        x = gx(k)
        block = box(x - 12, -12, x + 12, 14.6).intersection(side)
        out = out + ey(block, 7.5, BACK1) + ey(box(x - 8, 4, x + 8, 11.5), -8.4, BACK1)
        out = out + ey(disc(8, x), WEB1 + 0.4, BACK1) + ey(disc(6.5, x), WEB0 - 0.5, BACK1)
        out = out + ey(box(x - 3.4, -3.4, x + 3.4, 3.4), -28.9, WEB0) + ycone(5.4, 3.4, -30.4, -28.6, x, 0) + ey(disc(5.4, x), -30.8, -30.4)
        out = out - ez(Point(x, 0).buffer(5.0 + c, quad_segs=16), 7.0, 20)
    if left:
        for (x, z), end, q in ((COMP, WEB0 + 1, 5.5), (CRANK, -38.0, 6.3)):
            out = out + ey(disc(10, x, z), 5.4, BACK1) + ey(disc(q, x, z), end, BACK1)
    h = PIN / 2 + 0.2
    for x in BEAM_PINS:
        if (x < SEAM) == left:
            out = out - ey(box(x - h, PIN_Z - h, x + h, PIN_Z + h), 30, 50)
    out = out - ex(box(22 - h, -93 - h, 22 + h, -93 + h), *((-250, -160) if left else (160, 250)))  # foot pins
    return out - ex(box(22 - h, -93 - h, 22 + h, -93 + h), -40, 161)


def compound():
    wheel = gear_outline(36, 2.0, -0.3).difference(disc(5.5 + 0.3))
    pin = affinity.rotate(gear_outline(12, 3.0, 0.3), 0, (0, 0)).difference(disc(5.5 + 0.3))
    return ey(wheel, -4, 4) + ey(pin, WEB0 + 0.6, 0)


ARM = 27.0


def crank():
    pin = gear_outline(12, 2.0, 0.3)
    bore = disc(6.3 + 0.3)
    arm = unary_union([disc(11.5), disc(9, ARM), disc(9.5, -17), Polygon([(-17, -9.4), (0, -11.4), (ARM, -8.9), (ARM, 8.9), (0, 11.4), (-17, 9.4)])])
    body = ey(pin, -4, 4) + ey(disc(9.9), -42.0, 0)
    for k in range(4):                                     # rounded front edge
        body = body + ey(arm.buffer(-0.5 * k, quad_segs=6), -48.0 - 0.5 * k, -41.5)
    profile = [(-49, 7.0), (-61, 7.0), (-65, 8.6), (-69, 9.8), (-74, 10.4), (-78, 10.0), (-81, 8.8), (-83.2, 6.6)]     # a ball to hold
    knob = ycone(7.0, 7.6, -61, -48, ARM, 0)
    for (y0, r0), (y1, r1) in zip(profile[1:], profile[2:]):
        knob = knob + ycone(r1, r0, y1, y0, ARM, 0)
    return (body + knob) - ey(bore, -38.4, 5)


APRON_SEAM = 0.0


def apron(left: bool, c: float, th: Theme):
    """The landscape behind the gears. Its U-shaped slots keep the middle wheel and the crank on their pegs."""
    zs = np.linspace(-XL + WALL + 1.5, XL - WALL - 1.5, 500)
    p = Polygon([(zs[0], CH0 + 0.2), *[(x, min(max(th.apron_top(x), -88.0), 6.0)) for x in zs], (zs[-1], CH0 + 0.2)])
    xs = np.linspace(-150, 150, 301)
    ease = lambda t: t * t * (3 - 2 * t)
    hump = [(x, -44 - 18 * ease(min(max((abs(x) - 66) / 60, 0), 1))) for x in xs]
    plate = Polygon([(-150, CH0 + 0.2), *hump, (150, CH0 + 0.2)])                # high enough in the middle to hold wheel and crank
    p = p.union(plate)
    p = p.union(th.apron_extra) if th.apron_extra is not None else p
    p = p.difference(unary_union([disc(34.6, gx(k)) for k in range(N)])).intersection(box(-XL + WALL + 1.5, CH0 + 0.2, XL - WALL - 1.5, 6))
    for (x, z), rad in ((COMP, 21.9 + 0.6), (CRANK, 9.9 + 0.5)):
        p = p.difference(disc(rad, x, z)).difference(box(x - rad, z, x + rad, 60))
    p = p.buffer(-1.6, quad_segs=6).buffer(1.6, quad_segs=6)
    p = p.intersection(box(-400, -400, APRON_SEAM - 0.15, 400) if left else box(APRON_SEAM + 0.15, -400, 400, 400))
    p = max(getattr(p, "geoms", [p]), key=lambda g: g.area)
    return p, ey(p, -12.0, -8.8) + ey(p.buffer(-1.0, quad_segs=6), -13.0, -8.8) + ey(p.buffer(-0.5, quad_segs=6), -12.6, -8.8)


def beam(left: bool, c: float, crest: bool = False):
    x0, x1 = (-XL - 4, -0.1) if left else (0.1, XL + 4)
    b = cube(x0, x1, WEB0 - 1.7, BEAM_BACK, Z1 + 0.6, ZTOP + 4.2)
    e = 2.0
    for y, s in ((WEB0 - 1.7, 1), (BEAM_BACK, -1)):
        b = b - ex(Polygon([(y - s, ZTOP + 4.2 - e), (y + s * e, ZTOP + 5.2), (y - s, ZTOP + 5.2)]), x0 - 1, x1 + 1)
    b = b - cube(-XL - c, XL + c, BACK0 - c, BACK1 + c, 0, ZTOP + 0.2)
    xs = (-XL - c, -XL + WALL + c) if left else (XL - WALL - c, XL + c)
    b = b - cube(*xs, WEB0 - c, BACK1 + c, 0, ZTOP + 0.2)
    keep = unary_union([box(-400, -18, 400, -11), box(-400, 8, 400, 12), *(disc(11, gx(k)) for k in range(N)),
                        *(box(q - 8, -26, q + 8, 60) for q in BEAM_PINS), *(box(gx(k) - 2, -60, gx(k) + 2, 60) for k in range(N))])
    inside = box(max(x0, -XL + WALL) + 4, -24, min(x1, XL - WALL) - 4, 33).difference(keep)
    b = b - ez(inside.buffer(-1).buffer(1), 0, ZTOP + 1.4)
    for k in range(N):
        if (gx(k) < 0) == left:
            b = b + ez(Point(gx(k), 0).buffer(4.3, quad_segs=16), Z1 - 11, ZTOP) + ez(Point(gx(k), 0).buffer(8, quad_segs=16), Z1 + 0.35, ZTOP)
    if crest:
        b = b + cube(max(x0, -XL + WALL) + 1, min(x1, XL - WALL) - 1, -24.5, -12, Z1 + 0.6, ZTOP + 4.2)
        g0, g1 = (-XL + WALL + 4, -8) if left else (8, XL - WALL - 4)
        b = b - cube(g0 - c, g1 + c, -20.0 - c, -15.0 + c, ZTOP - 12.2, ZTOP + 9)
    h = PIN / 2 + 0.2
    for x in (q for q in BEAM_PINS if (q < 0) == left):
        b = b - ey(box(x - h, PIN_Z - h, x + h, PIN_Z + h), -21.8, 60)
    return b


def _foot_body(x0, x1, y0, y1, yw0, yw1):
    """A low foot that rises to a plinth between yw0 and yw1; no slope is steeper than 45 degrees."""
    low = box(x0, y0, x1, y1).buffer(-12).buffer(12, quad_segs=10)
    top = box(x0, yw0, x1, yw1).buffer(-6).buffer(6, quad_segs=8).intersection(low.buffer(-0.2))
    h = FOOT1 - FOOT0
    body = ez(low.buffer(-1.0), FOOT0, FOOT0 + 12) + ez(low, FOOT0 + 1.0, FOOT0 + 11)
    return body + M.hull(ez(top.buffer(-1.2), FOOT1 - 0.2, FOOT1) + ez(top, FOOT0 + 2, FOOT1 - 1.4)) \
        + M.hull(ez(top, FOOT0 + 11, FOOT0 + 13) + ez(low.buffer(-0.5).intersection(box(x0, yw0 - 0.8 * h, x1, yw1 + 0.8 * h)), FOOT0 + 10, FOOT0 + 11)
                 + ez(top, FOOT1 - 10, FOOT1 - 9))


def _pockets(b, s_in, c):
    """Room for the bottom of the chassis and of the apron."""
    f = CH0 - 0.2
    return b - cube(*s_in, -8.4 - c, BACK1 + c, f, 0) - cube(*s_in, -13.0 - c, -8.4, f, 0)


def foot_end(left: bool, c: float):
    s = -1 if left else 1
    x0, x1 = sorted((s * 236.0, s * 170.0))
    b = _foot_body(x0, x1, -104, 114, -32, 50)
    lo, hi = sorted((s * (XL + c), s * (XL - WALL - c)))
    inner = sorted((s * (XL + c), s * 160))
    b = _pockets(b, inner, c) - cube(lo, hi, WEB0 - c, BACK1 + c, CH0 - 0.2, 0)
    h = PIN / 2 + 0.2
    return b - ex(box(22 - h, -93 - h, 22 + h, -93 + h), x0 - 1, x1 + 1)


def foot_mid(c: float):
    x0, x1 = -38.0, 38.0
    b = _foot_body(x0, x1, -19, 108, -19, 50) - cube(x0 - 1, x1 + 1, -30, 2, -93, 0)
    b = _pockets(b, (x0 - 1, x1 + 1), c)
    h = PIN / 2 + 0.2
    return b - ex(box(22 - h, -93 - h, 22 + h, -93 + h), x0 - 1, x1 + 1)


CAP0, CAP1, HANG = WEB0 - 0.2, -34.8, 9.0                  # back and front of a cap; how far a keeper slides down to lock


def keeper():
    """Hangs on the square neck of the peg and stands still: it keeps the gear on. The cap covers it and so locks it."""
    p = disc(17.5, seg=32).difference(unary_union([disc(6.0, 0, -HANG), box(-3.75, -HANG, 3.75, 3.75)]))
    return ey(p, -28.4, -25.5)


def cap(outline: Polygon, angles=(90, 210, 320)):
    """The picture on a gear. Three posts press into the gear, so it turns with it. Centred on the y axis."""
    e = 1.0
    body = ey(outline, CAP1 + e, CAP0)
    for k in range(4):
        body = body + ey(outline.buffer(-e + e * k / 4, quad_segs=6), CAP1 + e * k / 4, CAP0)
    body = body - ey(disc(18.6, seg=32), -31.6, 0)
    for x, z in posts(angles):
        body = body + ey(disc(2.9, x, z, 12), CAP0 - 1, WEB0 + 5.2) + ycone(2.9, 2.4, WEB0 + 5.2, WEB0 + 5.8, x, z)
    notch = ey(disc(4.2, 0, -27.0, 16).union(box(-4.2, -60, 4.2, -27.0)), CAP0 - 1.8, CAP0 + 1) ^ cube(-9, 9, CAP0 - 3, CAP0 + 2, -60, -22.8)
    return (body - notch).simplify(0.005)         # a notch to lift it off with a fingernail


def crest_piece(th: Theme, left: bool):
    x0, x1 = (-XL - 4, -0.15) if left else (0.15, XL + 4)
    p = th.crest_shape.intersection(box(x0, 0, x1, 400))
    p = max(getattr(p, "geoms", [p]), key=lambda g: g.area)
    tongue = box(-XL + WALL + 4, ZTOP - 11.9, -8, ZTOP + 4.5) if left else box(8, ZTOP - 11.9, XL - WALL - 4, ZTOP + 4.5)
    q = PIN / 2 + 0.2
    out = ey(p.union(tongue), -20.0, -15.0)
    for x in (b for b in BEAM_PINS if (b < 0) == left):
        out = out - ey(box(x - q, PIN_Z - q, x + q, PIN_Z + q), -30, 0)
    return p, out


def pin_solid(c: float, axis: str, at):
    h = PIN / 2 - c / 2 + 0.1
    oct_ = Polygon([(-h, -h + 1), (-h + 1, -h), (h - 1, -h), (h, -h + 1), (h, h - 1), (h - 1, h), (-h + 1, h), (-h, h - 1)])
    head = box(-h, -7, 7, 7).buffer(-1.5).buffer(1.5)        # flush on the bed side, so it prints lying down
    if axis == "y":
        return ey(affinity.translate(oct_, at[0], at[1]), -21.5, BEAM_BACK) + ey(affinity.translate(head, at[0], at[1]), BEAM_BACK + 0.3, BEAM_BACK + 5.0) \
            + ey(affinity.translate(oct_, at[0], at[1]), BEAM_BACK - 1, BEAM_BACK + 1)
    x0, x1 = at[2]
    out = ex(affinity.translate(oct_, at[0], at[1]), x0, x1)
    if min(abs(x0), abs(x1)) < 100:                          # the middle one: its hole goes right through, push it out with another pin
        return out
    side = 1 if abs(x1) > abs(x0) else -1
    e = x1 if side > 0 else x0
    head = affinity.translate(box(-7, -7, h, 7).buffer(-1.5).buffer(1.5), at[0], at[1])
    return out + ex(head, *sorted((e + side * 0.3, e + side * 5.0))) + ex(affinity.translate(oct_, at[0], at[1]), *sorted((e - side, e + side)))


class GearNameWall:
    id = "gear-name-wall"
    title = "Gear name wall"
    min_age_months = 36
    Params = Params

    def build(self, p: Params) -> Assembly:
        c, th = p.clearance, THEMES[p.theme]()
        C = COLOURS
        parts: list[Part] = []
        steps: list[Step] = []

        def inlay(pt: Part, items, y, clip, world=None):
            """Flush two-colour artwork on the face at depth y, printed as the first layers."""
            above = Polygon()
            for colour, poly in reversed(items):
                q = poly.intersection(clip).difference(above)
                above = above.union(poly)
                q = q.buffer(-0.25).buffer(0.25)
                if not q.is_empty and C[colour] != pt.colour:
                    m = from_manifold(ey(q, y, y + 0.6))
                    m.apply_transform(np.linalg.inv(pt.pose) @ (np.eye(4) if world is None else world))
                    pt.inlay.append((C[colour], m))
            return pt

        def add(pt: Part, removal, hint, held=None):
            parts.append(pt)
            steps.append(Step(pt.id, removal, hint, held))
        add(part("chassis_left", chassis(True, c, th.apron_top if th.apron_extra is None else (lambda x: -84.0)), "back_down", C[th.frame]), [], "Lay the left half on its back.")
        add(part("chassis_right", chassis(False, c, th.apron_top if th.apron_extra is None else (lambda x: -84.0)), "back_down", C[th.frame]), [(0, -120, 0)], "Press the right half down into the jigsaw seam.")
        x, z = COMP
        cp = compound().rotate((0, mesh_offsets()["comp"], 0)).translate((x, 0, z))
        wheel_pt = part("middle_wheel", cp, "back_down", C[th.wheel])
        if th.wheel != th.crank:
            inlay(wheel_pt, [(th.crank, disc(31.0, x, z, 48).difference(disc(27.6, x, z, 48)))], -4.0, disc(32.0, x, z, 48))
        add(wheel_pt, [(0, -90, 0)], "Slide the middle wheel onto its peg.")
        ck = crank().rotate((0, mesh_offsets()["crank"], 0)).translate((CRANK[0], 0, CRANK[1]))
        add(part("crank", ck, "back_down", C[th.crank], supports_ok=True), [(0, -90, 0)], "Slide the crank onto its peg.")
        for left in (True, False):
            poly, man = apron(left, c, th)
            pt = part("apron_left" if left else "apron_right", man, "front_down", C[th.apron])
            add(inlay(pt, th.apron_art, -13.0, poly.buffer(-1.5)), [(0, 0, -130)],
                "Push the left landscape up from below; it holds wheel and crank." if left else "Push the right landscape up from below.")
        add(part("foot_middle", foot_mid(c), "up", C[th.feet]), [(0, 0, -80)], "Put the middle foot under the seam.")
        add(part("foot_left", foot_end(True, c), "up", C[th.feet]), [(0, 0, -80)], "Put on the left foot.")
        add(part("foot_right", foot_end(False, c), "up", C[th.feet]), [(0, 0, -80)], "Put on the right foot.")
        add(part("pin_foot_left", pin_solid(c, "x", (22, -93, (-236, -170))), "back_down", C[th.feet]), [(-90, 0, 0)], "Lock the left foot with a pin.")
        add(part("pin_foot_right", pin_solid(c, "x", (22, -93, (170, 236))), "back_down", C[th.feet]), [(90, 0, 0)], "Lock the right foot with a pin.")
        add(part("pin_foot_middle", pin_solid(c, "x", (22, -93, (-30, 38))), "back_down", C[th.feet]), [(110, 0, 0)], "Lock the middle foot with a pin.")
        bodies = {e: prism(c, e) for e in (True, False)}
        for k in range(N):
            w = T(gx(k))
            add(part(f"prism_{k + 1}", bodies[k % 2 == 0], "flip", C[th.prism], w), [(0, 0, 150)], "Lower prism %d with its arrow to the front, until its foot drops into the hole." % (k + 1), held=1.0)
        faces = wall_art.faces(p.name, p.font or th.font, p.letter_style or th.style, th.lowercase, N, th.cat_style)
        blanks = {q: panel_blank(c, d) for q, d in SHIFT.items()}
        kinds = ("pattern", "name", "caterpillar")
        for k in range(N):
            s = 1 if k % 2 == 0 else -1
            for f, kind in enumerate(kinds):
                base = C[th.letter[0]] if kind == "name" else C["white"]
                role = {"name": {"ink": th.letter[1], "accent": th.letter[2]}, "pattern": {"ink": "black"},
                        "caterpillar": {"ink": th.cat[1], "accent": th.cat[0], "white": "white", "black": "black"}}[kind]
                w = T(gx(k)) @ Rz(s * (0, -120, 120)[f])
                pt = part(f"{kind}_{k + 1}", blanks[kind], "front_down", base, w)
                pt.inlay = []
                for colour, poly in faces[kind][k]:
                    poly = poly.intersection(box(-wall_art.W / 2, -wall_art.H / 2, wall_art.W / 2, wall_art.H / 2))
                    col = C[role[colour]]
                    if poly.is_empty or col == base:
                        continue
                    art_mesh = from_manifold(ey(affinity.translate(poly, 0, (Z0 + Z1) / 2), -IN, -IN + 0.6))
                    art_mesh.apply_transform(np.linalg.inv(pt.pose) @ w)
                    pt.inlay.append((col, art_mesh))
                add(pt, [(0, 0, 150)], {"pattern": "Slide in the pattern panel.", "name": "Slide in the letter panel.", "caterpillar": "Slide in the caterpillar panel."}[kind], held=1.2)
        for left in (True, False):
            side = "left" if left else "right"
            add(part(f"beam_{side}", beam(left, c, th.crest_shape is not None), "flip", C[th.beam]), [(0, 0, 60)], "Lower the beam so that its pins enter the prisms.", held=1.0)
        if th.crest_shape is not None:
            for left in (True, False):
                poly, man = crest_piece(th, left)
                pt = part("crest_left" if left else "crest_right", man, "front_down", C[th.crest])
                add(inlay(pt, th.crest_art, -20.0, poly.buffer(-1.4)), [(0, 0, 70)], "Push the crest into the groove of the beam.", held=1.0)
        for x in BEAM_PINS:
            add(part(f"pin_beam_{x}".replace("-", "m"), pin_solid(c, "y", (x, PIN_Z)), "side", C[th.beam]), [(0, 90, 0)], "Push a pin in from the back: it locks beam and crest.")
        for k in range(N):
            even = k % 2 == 0
            turn = (1 if even else -1) * -60 * k
            pt = part(f"gear_{k + 1}", gear(even, 0.25, turn, th.posts), "front_down", C[th.gears[k % 2]], T(gx(k)))
            number = affinity.translate(wall_art.digit(k + 1, 8.0), 0, 13.0)
            ink = "white" if th.gears[k % 2] in ("black", "blue", "green") else "black"
            add(inlay(pt, [*th.gear_art(k), (ink, number)], WEB0, disc(30.9, seg=48).difference(disc(7.5)), T(gx(k))), [(0, -60, 0)],
                f"Slide on gear {k + 1} so that its number stands upright at the top.")
        for k in range(N):
            add(part(f"keeper_{k + 1}", keeper(), "front_down", C[th.prism], T(gx(k))), [(0, 0, HANG), (0, -60, 0)],
                f"Hang keeper {k + 1} on its peg and let it slide down.")
        for k in range(N):
            o = unary_union([th.cap_outline(k), disc(20.6, seg=32), *(disc(3.9, x, z) for x, z in posts(th.posts))])
            pt = part(f"cap_{k + 1}", cap(o, th.posts), "front_down", C[th.cap[k % 2]], T(gx(k)))
            add(inlay(pt, th.cap_art(k), CAP1, o.buffer(-1.6), T(gx(k))), [(0, -60, 0)],
                f"Press cap {k + 1} into its gear. It fits one way only: if it is not upright, the gear is set wrong.")
        a = Assembly("gear-name-wall", parts, steps, self.min_age_months, notes=[
            "Made to be watched, with an adult turning the crank. The open gears can pinch small fingers.",
            "It is a tall toy: tie it to the wall or shelf through the two small holes at the back.",
            "Fit gears in the starting position. All numbers and all caps upright means the order is right.",
            "Panels, caps, gears, landscape and crest carry 0.6 mm inlays in other colours, printed face down on the bed.",
            "Caps are held by three posts in a close fit; a strong pull takes them off, and then the gear can come off too."])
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
            out[f"gear_{k + 1}"] = out[f"cap_{k + 1}"] = Ry(s * 60 * u, (gx(k), 0, 0))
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
        spins=[*((f"gear_{k + 1}", gx(k), 0.0, 5.0) for k in range(N)), ("middle_wheel", *COMP, 5.0), ("crank", *CRANK, 22.0)],
        estimates=strength)


def strength(a: Assembly, push: float = 15.0, arm: float = ARM, limit: float = 45.0):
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
    bend = push * 66 / (math.pi * 6.3**3 / 4)                  # the axle stands upright while printing, so this pulls layers apart
    yield R("ME6", "crank axle", "pass" if bend < 10 else "warn", "H",
            f"about {bend:.0f} MPa across the layers when the knob is pushed with {push:.0f} N, {20 / bend:.1f} times below a typical layer strength", measured=bend, limit=10)
    mass = support_angle(a.parts)[4] / 1e6 * 1.25 * 0.5        # kg, about half solid
    need = mass * 9.81 * 85 / (ZTOP + 4 - FOOT0)               # the feet reach at least 85 mm front and back
    yield R("ME7", "push at the top", "pass" if need > 4 else "warn", "H",
            f"estimated mass {mass:.1f} kg; a steady push of about {need:.0f} N at the top edge tips it over", measured=need, limit=4)


def station(grow: float = 0.25):
    """One gear and one prism, for the drive-and-lock check."""
    return _gear_blank(True, grow), union(foot(), ez(disc(5.0), 8.6, 16.0))

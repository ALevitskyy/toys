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
from dataclasses import dataclass
from typing import Literal

import numpy as np
import trimesh
from manifold3d import CrossSection, FillRule, OpType
from manifold3d import Manifold as M
from pydantic import Field, field_validator
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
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
GROW = 0.30                                 # the prism foot is grown by this much before it carves the drive-and-lock ring
BACKLASH = 0.32                             # front gears: each tooth is this much thinner than a perfect one
BACKLASH_CRANK = 0.45                       # crank pinion and middle wheel
LOCK = 5.0                                  # inner radius of the locking triangle
WEB0, WEB1 = -24.8, -14.8                   # front gears, front and back of the disc
RING = -LOCK - 0.25                         # back of the locking ring
CRANK = (0.0, -math.sqrt(54.7**2 - 12**2))    # crank axis (x, z)
COMP = (-48.0, CRANK[1])                    # intermediate wheel
BACK0, BACK1, BEAM_BACK = 37.5, 40.1, 43.0
FOOT0, FOOT1, FLOOR, XL, SEAM, ZTOP = -126.0, -86.0, -106.0, 230.0, 18.0, 138.4
PIN, WALL = 8.0, 6.0
FOOT_FRONT, FOOT_BACK = 240.0, 160.0        # how far the end feet reach in front of and behind the face: a pull at the top tips it hard
FOOT_Y0 = -90.0                             # front of an end foot (it is 250 mm long, the most the bed takes); a ski reaches further
SKI_PIN_Y, SKI_PIN_Z = -70.0, 4.5           # the pin that locks a ski into its foot: y, and height above the floor
BEAM_PINS, PIN_Z = (-144, -72, 72, 144), 131.5
PIN_B = 6.0                                 # beam pins and middle-foot pins: thinner, so the frame keeps 3.7 mm above each hole
MID_PINS = (4.0,)                           # the middle foot is pinned from the back, into the left half of the frame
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
    outline = affinity.rotate(gear_outline(TEETH, MOD, 0.0, BACKLASH), 0 if even else 7.5, (0, 0))
    web = outline.difference(disc(6.5 + 0.3))
    e = 0.8
    g = ey(web, WEB0 + e, WEB1) + ey(web.buffer(-e, quad_segs=3), WEB0, WEB1) + ey(web.buffer(-e / 2, quad_segs=3), WEB0 + e / 2, WEB1)
    b = gear_back(grow)
    return g + (b if even else b.mirror((1, 0, 0)))


def gear(even: bool, grow: float, turn: float = 0.0, angles=(90, 210, 320), bent: float = 0.0):
    """As mounted: turned to its place in the sequence, with the holes for its cap drilled in world orientation.
    `bent`: the latch swung aside, as while the cap goes on."""
    g = _gear_blank(even, grow).rotate((0, turn, 0))
    cut, finger = post_holes(tuple(angles), bent)
    return (g - cut + finger).simplify(0.02)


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


TAB_X = ((-32.3, -25.7), (29.7, 36.3))      # slots in the chassis for the two tabs of the middle foot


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
        x, z = COMP
        out = out + ey(disc(10, x, z), COMP_BOSS, BACK1) + ey(disc(PEG_COMP, x, z, 32), WEB0 + 1, BACK1)
        x, z = CRANK                                       # the crank axle turns in a bushing, braced down to the bottom rib
        out = out + ey(disc(11.0, x, z, 32), CRANK_BOSS1, BACK1) + ey(disc(13.0, x, z, 32), CRANK_BOSS1 + 1.0, BACK1)             + ey(box(x - 3, FLOOR + 6, x + 3, z), 12.0, BACK1)          # its first millimetre clear of the middle wheel
        out = out - ey(disc(HUB_R + 0.3, x, z, 64), CRANK_BOSS1 - 1, BUSH1)
    h = PIN_B / 2 + 0.2
    for x in BEAM_PINS:
        if (x < SEAM) == left:
            out = out - ey(box(x - h, PIN_Z - h, x + h, PIN_Z + h), 30, 50)
    for x in MID_PINS:                                     # the middle foot's pins come in from the back; barbs click into a pocket
        if (x < SEAM) == left:
            out = out - ey(box(x - h, -93 - h, x + h, -93 + h), 29.9, 60) - cube(x - h, x + h, 24.5, 30.0, -93 - h - 1.0, -93 + h + 1.0)
    h = PIN / 2 + 0.2
    out = out - ex(box(22 - h, -93 - h, 22 + h, -93 + h), *((-250, -160) if left else (160, 250)))  # foot pins
    h = PIN / 2 + 0.2
    for x0, x1 in (*TAB_X, (-164.0, -155.5), (155.5, 164.0)):     # slots for the middle foot's tabs; room for the foot pins' barbs
        out = out - cube(x0, x1, -9.0, 32.3, FLOOR + 5.8, FLOOR + 20.4)
    return out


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
    for (x, z), rad in ((COMP, 21.9 + 0.6), (CRANK, FRONT_R + 0.5)):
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
        b = b - cube(g0 - c, g1 + c, CREST_Y0 - c, -15.0 + c, ZTOP - 12.2, ZTOP + 9)
    h = PIN_B / 2 + 0.2
    for x in (q for q in BEAM_PINS if (q < 0) == left):
        head = beam_pin_head().buffer(0.2, join_style="mitre")
        b = b - ey(box(x - h, PIN_Z - h, x + h, PIN_Z + h), -30, 60) - ey(affinity.translate(head, x, PIN_Z), -30, BEAM_HEAD_Y + 0.1)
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
    b = _foot_body(x0, x1, FOOT_Y0, FOOT_BACK, -32, 50)
    xc = (x0 + x1) / 2
    for t in (xc - 16, xc + 16):                        # two channels, open to the floor, for the ski's tongues
        b = b - cube(t - 4.7, t + 4.7, FOOT_Y0 - 1, -49.7, FOOT0 - 1, FOOT0 + 9.4)
    q = PIN_B / 2 + 0.2
    b = b - ex(box(SKI_PIN_Y - q, FOOT0 + SKI_PIN_Z - q, SKI_PIN_Y + q, FOOT0 + SKI_PIN_Z + q), x0 - 1, x1 + 1)
    lo, hi = sorted((s * (XL + c), s * (XL - WALL - c)))
    inner = sorted((s * (XL + c), s * 160))
    b = _pockets(b, inner, c) - cube(lo, hi, WEB0 - c, BACK1 + c, CH0 - 0.2, 0)
    h = PIN / 2 + 0.2
    return b - ex(box(22 - h, -93 - h, 22 + h, -93 + h), x0 - 1, x1 + 1)


def ski(left: bool):
    """A flat ski in front of an end foot, so that a pull at the top does not tip the toy forward. Two tongues slide into the
    foot's channels; a pin across the foot locks them."""
    s = -1 if left else 1
    x0, x1 = sorted((s * 236.0, s * 170.0))
    plate = box(x0, -FOOT_FRONT, x1, FOOT_Y0 - 0.3).buffer(-12).buffer(12, quad_segs=10)
    b = ez(plate.buffer(-1.0), FOOT0, FOOT0 + 5.6) + ez(plate, FOOT0 + 1.0, FOOT0 + 4.6)
    xc = (x0 + x1) / 2
    for t in (xc - 16, xc + 16):
        b = b + cube(t - 4.5, t + 4.5, FOOT_Y0 - 12, -50.0, FOOT0, FOOT0 + 9.0)
    q = PIN_B / 2 + 0.2
    return b - ex(box(SKI_PIN_Y - q, FOOT0 + SKI_PIN_Z - q, SKI_PIN_Y + q, FOOT0 + SKI_PIN_Z + q), x0 - 1, x1 + 1)


def foot_mid(c: float):
    x0, x1 = -38.0, 38.0
    b = _foot_body(x0, x1, -19, 108, -19, 50) - cube(x0 - 1, x1 + 1, -30, 2, -93, 0)
    b = _pockets(b, (x0 - 1, x1 + 1), c)
    for t0, t1 in TAB_X:
        b = b + cube(t0 + 0.3, t1 - 0.3, 14.0, 32.0, CH0 - 0.3, FLOOR + 19.4)
    h = PIN_B / 2 + 0.2
    for x in MID_PINS:                                  # the pin's hole, and room for its head in the sloping back of the foot
        head = disc(20.3, x - PIN_B / 2 + 15.0, -93.0, 48).intersection(box(x - PIN_B / 2 - 0.3, -200, 200, 200))
        b = b - ey(box(x - h, -93 - h, x + h, -93 + h), 30, 60) - ey(head, 50.0, 80)
    return b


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
    for a in angles:
        body = body + cap_post(a)
    body = body - ey(disc(TOOL_R, *tool_hole(angles[finger_post(angles)]), 16), CAP1 - 1, CAP0 + 1)    # release hole for a toothpick
    return body.simplify(0.005)


CREST_Y0 = -22.0                            # front of the crest: 7 mm thick, so the shapes on top survive a push


def crest_critical(shape) -> tuple[float, float]:
    """(width, arm) of the crest's weakest horizontal section above the beam: for every height and every piece the cut
    crosses, the width of the cut and how far the material above it reaches; the pair with the largest arm / width^2."""
    from shapely.geometry import LineString as LS
    top = ZTOP + 4.2
    best, out = -1.0, (1e9, 0.0)
    for z in np.arange(top + 0.5, shape.bounds[3], 0.5):
        cut = shape.intersection(LS([(-400, z), (400, z)]))
        for seg in getattr(cut, "geoms", [cut]):
            if seg.is_empty or seg.length < 5.0:                # a hairline tip carries no load: the disc pushes on the shape
                continue
            x0, x1 = seg.bounds[0], seg.bounds[2]
            above = shape.intersection(box(x0, z, x1, 400))
            arm = above.bounds[3] - z if not above.is_empty else 0.0
            if arm < 5.0:
                continue
            if arm / seg.length ** 2 > best:
                best, out = arm / seg.length ** 2, (seg.length, arm)
    return out


def crest_piece(th: Theme, left: bool):
    x0, x1 = (-XL - 4, -0.15) if left else (0.15, XL + 4)
    p = th.crest_shape.intersection(box(x0, 0, x1, 400))
    p = max(getattr(p, "geoms", [p]), key=lambda g: g.area)
    tongue = box(-XL + WALL + 4, ZTOP - 11.9, -8, ZTOP + 4.5) if left else box(8, ZTOP - 11.9, XL - WALL - 4, ZTOP + 4.5)
    q = PIN_B / 2 + 0.2
    out = ey(p.union(tongue), CREST_Y0, -15.0)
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


# ---- round 8: a slip clutch, a crank printed on its side, caps that lock, pins that snap -------------------
PEG_COMP, COMP_BOSS = 7.0, 7.4              # middle peg radius; front of the chassis boss behind the middle wheel
AX, AX_FLAT = 7.5, 7.0                      # crank axle: round radius and the eight flats that key it and let it print lying
CRANK_BOSS, CRANK_BOSS1, BUSH1 = 4.4, 7.4, 34.5   # crank bushing: narrow face, wide boss behind it, bottom of the hole
ARM_Y0, ARM_Y1, KNOB_TIP = -47.6, -38.6, -81.1   # crank arm front and back (under 5 mm in front of the caps: no finger trap)
FLAT, FRONT_R = 7.6, 8.25                   # the crank prints lying on z = -FLAT; its axle in front of the gear is this thick
HUB_R = 9.4                                 # the crank gear's round hub turns in the frame's round bushing
FIT = 0.15                                  # gap per side in keyed and plugged joints
FLANGE_R = 29.3                             # middle pinion flange: behind the landscape, it keeps the clutch together


@dataclass(frozen=True)
class Clutch:
    """Slip clutch in the middle wheel. Two curved arms of a printed spring carry V-shaped bumps that sit in V-notches
    inside the toothed ring. Up to the slip torque the ring drives the pinion; above it the bumps climb out and click on.
    Every part of the machine after the clutch is sized for the largest slip torque, so a stuck letter, a hand on a prism
    or a finger between gears never meets more than that."""
    notches: int = 12
    arms: int = 2                           # two long arms: thick enough that printing error hardly changes their stiffness
    r_in: float = 28.5                      # inner radius of the ring
    depth: float = 2.4                      # notch depth
    beta: float = 25.0                      # flank angle, degrees from the tangent
    rc: float = 23.0                        # arm centre line
    t: float = 3.6                          # arm thickness (radial)
    h: float = 4.2                          # arm height (along the axle)
    span: float = 150.0                     # degrees from the root of an arm to its bump
    core: float = 16.0
    key_r: float = 11.5                     # three dowels on this radius carry the spring's torque into the pinion


CLUTCH = Clutch()
SPRING_Y = (-4.0, 3.6)                      # the spring disc, front and back
RIM_Y = (-4.0, 4.0, 7.0)                    # the ring: front of rim, back of the cavity, back of the ring


def octagon(r: float, apothem: float, x=0.0, z=0.0) -> Polygon:
    """A circle with eight flats: printed lying on one flat it needs no supports, and it keys what slides on it."""
    k = apothem / math.cos(math.pi / 8)
    o = Polygon([(x + k * math.cos(math.pi / 8 * (2 * i + 1)), z + k * math.sin(math.pi / 8 * (2 * i + 1))) for i in range(8)])
    return o.intersection(disc(r, x, z, 32))


def key_xy(cl, i):
    a = math.radians(60 + 120 * i)
    return cl.key_r * math.cos(a), cl.key_r * math.sin(a)


def notch_shape(cl: Clutch, grow: float = 0.0) -> Polygon:
    """One V-notch at angle 0, in the ring's frame (x, z). `grow` widens it on every side."""
    tb = math.tan(math.radians(cl.beta))
    w = cl.depth / tb
    r0, r1 = cl.r_in - 3.0, cl.r_in + cl.depth
    v = Polygon([(r0, -w - 3.0 / tb), (r0, w + 3.0 / tb), (r1, 0.0)])
    return v.buffer(grow, join_style="mitre") if grow else v


def bump_shape(cl: Clutch) -> Polygon:
    """The bump of an arm at angle 0: the notch, 0.1 mm smaller on every side, on a stem down to the arm."""
    tip = notch_shape(cl).buffer(-0.1, join_style="mitre").intersection(disc(cl.r_in + cl.depth - 0.1, seg=64))
    stem = box(cl.rc, -2.6, cl.r_in - 0.5, 2.6)
    return unary_union([tip.intersection(box(cl.r_in - 1.2, -20, 60, 20)), stem, Polygon([(cl.r_in - 1.2, -3.2), (cl.r_in - 1.2, 3.2), (cl.r_in - 0.5, 2.6), (cl.r_in - 0.5, -2.6)])])


def _arc_band(r0, r1, a0, a1, n=40):
    a = np.radians(np.linspace(a0, a1, n))
    return Polygon([*zip(r1 * np.cos(a), r1 * np.sin(a)), *zip(r0 * np.cos(a[::-1]), r0 * np.sin(a[::-1]))])


def clutch_angles(cl: Clutch):
    """Angles of the arm roots and of the bumps; a bump sits in a notch."""
    roots = [-cl.span / 2 + 360 / cl.arms * i for i in range(cl.arms)]
    return roots, [a + cl.span for a in roots]


def spring_outline(cl: Clutch, bent: float = 0.0) -> Polygon:
    """The spring seen from the front. `bent` pushes every bump inward by that much (to model it while slipping)."""
    roots, bumps = clutch_angles(cl)
    core = disc(cl.core, seg=48)
    out = [core]
    for r, b in zip(roots, bumps):
        out.append(_arc_band(cl.rc - cl.t / 2, cl.rc + cl.t / 2, r, b + 3))
        out.append(affinity.rotate(box(cl.core - 1.0, -2.6, cl.rc, 2.6), r + 3, (0, 0)))           # spoke
        out.append(affinity.rotate(affinity.translate(bump_shape(cl), -bent, 0), b, (0, 0)))
    return unary_union(out).buffer(-0.6, quad_segs=8).buffer(0.6, quad_segs=8)


def clutch_spring(cl: Clutch = CLUTCH, bent: float = 0.0):
    y0, y1 = SPRING_Y
    core = ey(disc(cl.core, seg=48).difference(disc(PEG_COMP + 0.3)), y0, y1)
    o = spring_outline(cl, bent).difference(disc(cl.core - 0.5, seg=48))
    arms = ey(o, y1 - cl.h, y1 - 0.3) + ey(o.buffer(-0.3, join_style="mitre"), y1 - 0.31, y1)     # chamfered on the bed: no elephant's foot
    dowels = union(*(ey(disc(2.3, *key_xy(cl, i), 16), y0 - 2.5, y0 + 0.01) for i in range(3)))
    return (core + arms + dowels).simplify(0.01)


def middle_ring(cl: Clutch = CLUTCH):
    """The 36-tooth wheel the crank drives, a cup with the clutch notches inside."""
    y0, y1, y2 = RIM_Y
    _, bumps = clutch_angles(cl)
    teeth = gear_outline(36, 2.0, -0.3, BACKLASH_CRANK)
    cavity = disc(cl.r_in, seg=96)
    for j in range(cl.notches):
        cavity = cavity.union(affinity.rotate(notch_shape(cl), bumps[0] + 360 / cl.notches * j, (0, 0)))
    return ey(teeth.difference(disc(PEG_COMP + 0.3)), y1 - 0.01, y2) + ey(teeth.difference(cavity), y0, y1)


def middle_pinion(cl: Clutch = CLUTCH):
    """The 12-tooth pinion that drives the front gears, with a flange behind the landscape and a socket for the spring."""
    pin = gear_outline(12, 3.0, 0.3).difference(disc(PEG_COMP + 0.3))
    flange = disc(FLANGE_R, seg=96).difference(disc(PEG_COMP + 0.3))
    body = ey(pin, WEB0 + 0.6, -8.4) + ey(flange, -8.4, -4.4)
    return body - union(*(ey(disc(2.3 + FIT, *key_xy(cl, i), 16), SPRING_Y[0] - 2.9, -4.39) for i in range(3)))


def rear_axle(grow: float = 0.0) -> Polygon:
    """Section of the axle where it keys into the crank gear: eight flats, and a foot down to the bed that is also a key."""
    return unary_union([octagon(AX + grow, AX_FLAT + grow), box(-2.9 - grow, -FLAT - grow, 2.9 + grow, -AX_FLAT + 0.01)])


def crank_shaft():
    """Crank, knob and axle in one piece, in its own frame: axle along y through the origin, arm along +x.
    It prints lying on the plane z = -FLAT, so its layers run along the axle and along the arm."""
    flat = box(-100, -FLAT, 100, 100)
    arm = unary_union([box(-8.0, -FLAT, ARM, FLAT), octagon(FRONT_R, FLAT, -8.0, 0), octagon(FRONT_R, FLAT, ARM, 0)])
    out = ey(octagon(FRONT_R, FLAT), ARM_Y1 - 0.1, -8.4 + 0.01) + ey(rear_axle(), -8.4, BUSH1 - 0.5) \
        + ey(disc(11.5, seg=48).intersection(flat), -8.4, -5.8)
    for k in range(4):                                           # rounded front edge
        out = out + ey(arm.buffer(-0.5 * k, quad_segs=6).intersection(flat), ARM_Y0 - 0.5 * k, ARM_Y1)
    out = out + (ycone(FRONT_R + 2.0, FRONT_R, ARM_Y1 - 1.0, ARM_Y1 + 2.0, 0, 0) ^ ey(box(-100, -FLAT, 100, FLAT), ARM_Y1 - 2, ARM_Y1 + 4))
    grip = octagon(FRONT_R, FLAT, ARM, 0)
    tip = octagon(FRONT_R - 1.5, FLAT - 1.5, ARM, -1.5)
    y0 = ARM_Y0 - 1.5
    knob = ey(octagon(FRONT_R - 0.8, FLAT - 0.8, ARM, -0.8), y0 - 4.0, y0 + 0.01) + ey(grip, KNOB_TIP + 3.0, y0 - 4.0) \
        + M.hull(ey(grip, KNOB_TIP + 2.5, KNOB_TIP + 3.0) + ey(tip, KNOB_TIP, KNOB_TIP + 0.5))
    return out + knob


def crank_gear():
    """The 12-tooth crank pinion; its bore has the axle's flats and foot, so it turns with the axle. Its long round hub turns
    in the frame's round bushing, so the gear runs true. The flange in front makes it too wide for the small-parts cylinder."""
    bore = rear_axle(FIT)
    return ey(gear_outline(12, 2.0, 0.3, BACKLASH_CRANK).difference(bore), -4.41, 4.0) + ey(disc(16.5, seg=64).difference(bore), -5.6, -4.4) \
        + ey(disc(HUB_R, seg=64).difference(bore), 3.99, BUSH1 - 0.4)


# ---- caps that lock ---------------------------------------------------------------------------------------------
HOOK, LIP_Y, SNAP_TURN = 0.6, 3.5, 1.7      # hook height; depth of the lip in the gear; degrees a cap turns to pass it
LATCH_R0, LATCH_R1, LATCH_H = 23.2, 25.6, 8.0   # cap latch in the gear: inner and outer radius, depth into the gear
LATCH_L, LATCH_RAMP = 17.0, 1.5             # its length along the arc; the 45-degree ramp on its inner front edge
LATCH_OPEN = 1.25                           # how far it must swing out to let the post pass
TOOL_R, TOOL_AT = 1.1, 3.6
POST_D = 7.6                                # how deep a cap's posts reach into the gear                  # release hole in the cap: radius, and how far (mm along the arc) before the post


def finger_post(angles) -> int:
    """The post that gets the latch: the one nearest the lower left."""
    return min(range(len(angles)), key=lambda i: abs((angles[i] - 210 + 180) % 360 - 180))


def _post_frame(a):
    r = np.array([math.cos(math.radians(a)), math.sin(math.radians(a))])
    return r * POST_R, r, np.array([-r[1], r[0]])                # centre, outward, anticlockwise


def _local(p, rv, tv, pts):
    return Polygon([tuple(p + u * rv + v * tv) for u, v in pts])


def _arc(r0, r1, a0, a1, h0, h1, profile=None):
    """A curved strip on the gear's face between radii r0..r1 and angles a0..a1 (degrees), from y = WEB0 + h0 to WEB0 + h1.
    `profile`: its cross-section in (radius, depth) instead of a rectangle."""
    prof = profile or [(r0, h0), (r1, h0), (r1, h1), (r0, h1)]
    m = M.revolve(CrossSection([prof]), 96, a1 - a0)                     # about z, from angle 0 in x-y
    m = m.transform(np.array([[1, 0, 0, 0], [0, 0, 1, WEB0], [0, -1, 0, 0]], float))  # (x, y, z) -> (x, WEB0 + z, -y)
    return m.rotate((0, -a1, 0))                                           # angles [-(a1-a0), 0] -> [a0, a1]


def latch_parts(a, bent: float = 0.0):
    """(cut, body) of the cap latch beside post `a`: a curved strip outside the post, rooted clockwise of it, whose free end
    stands just clockwise of the post and blocks the cap from turning back out of its lock. A ramp on its inner front edge
    lets the post (or a toothpick through the cap) push it outward. `bent` swings it outward, as while a cap goes on."""
    p, _, _ = _post_frame(a)
    span = math.degrees(LATCH_L / ((LATCH_R0 + LATCH_R1) / 2))
    a0 = a - span
    cut = _arc(LATCH_R0 - 0.6, LATCH_R1 + 0.6, a0, a + 2.0, -1.0, LATCH_H + 0.9)
    r0, r1 = LATCH_R0 + bent, LATCH_R1 + bent
    prof = [(r0 + LATCH_RAMP, 0.0), (r1, 0.0), (r1, LATCH_H), (r0, LATCH_H), (r0, LATCH_RAMP)]
    body = _arc(r0, r1, a0 - 3.0, a + 1.0, 0, LATCH_H, prof) - ey(disc(3.0, *p, 32), WEB0 - 1, WEB0 + LATCH_H + 1)
    if bent:                                                    # keep it joined at its root while it is swung out
        body = body + _arc(LATCH_R0, LATCH_R1, a0 - 3.0, a0 + 0.5, 0, LATCH_H)
    return cut, body


def tool_hole(a):
    """Where the release hole goes through the cap: over the latch's ramp, just clockwise of the post."""
    ang = math.radians(a - math.degrees(TOOL_AT / LATCH_R0))
    return LATCH_R0 * math.cos(ang), LATCH_R0 * math.sin(ang)


def post_holes(angles, bent: float = 0.0):
    """Cut from a gear (world orientation): for each post an arc-shaped hole the post can turn along while the cap goes
    on, a lip in front of the hook, and a pocket behind it; and the latch. Returns the solid to subtract and add."""
    cut, add = None, None
    f = finger_post(angles)
    for i, a in enumerate(angles):
        p, rv, tv = _post_frame(a)
        sweep = unary_union([disc(3.05, *(_post_frame(a - d)[0]), 16) for d in np.linspace(0, SNAP_TURN + 0.4, 6)])
        pocket = sweep.union(disc(3.05 + HOOK + 0.2, *p, 16).intersection(_local(p, rv, tv, [(-5, 0), (5, 0), (5, 6), (-5, 6)])))
        c = ey(sweep, WEB0 - 1, WEB0 + POST_D + 0.9) + ey(pocket, WEB0 + LIP_Y, WEB0 + POST_D + 0.9)
        c = c + (ycone(3.05 + 0.6, 3.05, WEB0 - 0.01, WEB0 + 0.6, *p) ^ ey(_local(p, rv, tv, [(-5, 0), (5, 0), (5, 6), (-5, 6)]), WEB0 - 1, WEB0 + 1))
        if i == f:
            fc, fb = latch_parts(a, bent)
            c = c + fc
            add = fb
        cut = c if cut is None else cut + c
    return cut, add


def cap_post(a):
    """A post with a hook on its anticlockwise side; the hook catches behind the lip of the gear."""
    p, rv, tv = _post_frame(a)
    x, z = p
    post = ey(disc(2.9, x, z, 12), CAP0 - 1, WEB0 + POST_D) + ycone(2.9, 2.4, WEB0 + POST_D, WEB0 + POST_D + 0.5, x, z)
    hook = disc(2.9 + HOOK, x, z, 24).intersection(_local(p, rv, tv, [(-2.0, 1.2), (2.0, 1.2), (2.0, 5), (-2.0, 5)]))
    small = disc(2.9, x, z, 24).intersection(_local(p, rv, tv, [(-2.0, 1.2), (2.0, 1.2), (2.0, 5), (-2.0, 5)]))
    return post + ey(hook, WEB0 + LIP_Y + 0.1, WEB0 + LIP_Y + 1.5) + M.hull(ey(hook, WEB0 + LIP_Y + 1.5, WEB0 + LIP_Y + 1.51) + ey(small, WEB0 + LIP_Y + 2.1, WEB0 + LIP_Y + 2.11))


# ---- pins that snap -----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Snap:
    """Split end of a pin: two prongs, each with a barb that springs out behind the last wall it passes."""
    length: float = 20.0                    # split length
    slot: float = 2.4
    barb: float = 0.8                       # how far a barb stands out
    flat: float = 1.5                       # length of the barb's top
    ramp: float = 1.6


SNAP = Snap()


def snap_pin(L: float, catch: float, head: int, snap: Snap = SNAP, squeezed: bool = False, size: float = PIN, head_t: float = 4.4):
    """Pin in its own frame: axis +x from the inside of the head (x = 0) to the tip (x = L); the prongs part along z.
    The barbs' flat faces are at x = `catch`. `head`: 0 none, +1 flush with +y, -1 flush with -y (the bed side).
    `squeezed`: prongs pressed together, as while the pin passes through its holes."""
    h = size / 2
    oct_ = Polygon([(-h, -h + 1), (-h + 1, -h), (h - 1, -h), (h, -h + 1), (h, h - 1), (h - 1, h), (-h + 1, h), (-h, h - 1)])
    slot_w = snap.slot * size / PIN
    body = ex(oct_, 0, L - snap.ramp) + M.hull(ex(oct_, L - snap.ramp - 0.01, L - snap.ramp) + ex(oct_.intersection(box(-h, -h + 1.0, h, h - 1.0)), L - 0.01, L))
    if not squeezed:
        w = h                                                   # full width, so each barb stands on the bed
        for s in (1, -1):
            barb = Polygon([(catch, s * (h - 1.0)), (catch, s * (h + snap.barb)), (catch + snap.flat, s * (h + snap.barb)), (L, s * (h - 1.0))])
            body = body + ey(barb.buffer(0), -w, w)
    slot = ex(box(-h - 1, -slot_w / 2, h + 1, slot_w / 2), L - snap.length, L + 1) + ey(disc(slot_w / 2, L - snap.length, 0, 12), -h - 1, h + 1)
    body = body - slot
    if head:
        e = h + 3.0
        hd = box(-e, -e, h, e) if head > 0 else box(-h, -e, e, e)
        hd = hd.buffer(-1.5).buffer(1.5)
        if abs(head) == 3:                       # a head that stops just above the floor
            hd = (box(-e, -SKI_PIN_Z + 0.2, h, e) if head > 0 else box(-h, -SKI_PIN_Z + 0.2, e, e)).buffer(-1.0).buffer(1.0)
        if abs(head) == 2:                       # a wide D-shaped head: the pin cannot fit the small-parts cylinder
            hd = disc(20.0, -h + 15.0, 0, 48).intersection(box(-h, -30, 60, 30))
        body = body + ex(hd, -0.3 - head_t, -0.3) + ex(oct_, -1, 0.01)
    return body


def beam_pin_head() -> Polygon:
    """The beam pin's head as seen from the front (x, z), centred on the pin: it sits flush in the beam's front."""
    h, e = PIN_B / 2, PIN_B / 2 + 3.0
    return box(-h, -e, e, e).buffer(-1.5).buffer(1.5)


def place_pin(m, origin, axis: str, sign: int):
    """Local pin frame -> world. Local z (the prongs) is world z; local x runs along `axis` with `sign`."""
    if axis == "x":
        mat = np.array([[sign, 0, 0], [0, sign, 0], [0, 0, 1]], float)
    else:
        mat = np.array([[0, -sign, 0], [sign, 0, 0], [0, 0, 1]], float)      # local x -> world sign*y, local y -> world -sign*x
    t = np.hstack([mat, np.array(origin, float).reshape(3, 1)])
    return m.transform(t)


BEAM_HEAD_Y = -23.9                         # inner face of a beam pin's head, in a pocket in the beam's front
PIN_ROWS = {   # name: (origin: inner face of the head, axis, sign, length, catch, head side, size, head thickness)
    "pin_foot_left": ((-236.0, 22.0, -93.0), "x", 1, 78.1, 72.15, 1, PIN, 4.4),
    "pin_foot_right": ((236.0, 22.0, -93.0), "x", -1, 78.1, 72.15, -1, PIN, 4.4),
    "pin_foot_middle": ((MID_PINS[0], 50.3, -93.0), "y", -1, 24.95, 20.45, -2, PIN_B, 3.0),
    "pin_ski_left": ((-236.0, SKI_PIN_Y, FOOT0 + SKI_PIN_Z), "x", 1, 70.65, 66.15, 3, PIN_B, 3.0),
    "pin_ski_right": ((236.0, SKI_PIN_Y, FOOT0 + SKI_PIN_Z), "x", -1, 70.65, 66.15, -3, PIN_B, 3.0),
}


def beam_pin_row(x):
    """From the front: head flush in the beam, barbs clicking out behind the back of the beam (y > BEAM_BACK)."""
    y0 = BEAM_HEAD_Y + 0.3
    catch = BEAM_BACK + 0.15 - y0
    return (x, y0, PIN_Z), "y", 1, catch + 4.5, catch, 1, PIN_B, 2.4


def pin_world(name_or_row, squeezed=False):
    o, axis, sign, L, catch, head, size, head_t = PIN_ROWS[name_or_row] if isinstance(name_or_row, str) else name_or_row
    return place_pin(snap_pin(L, catch, head, squeezed=squeezed, size=size, head_t=head_t), o, axis, sign)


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
        mid = lambda m: m.rotate((0, mesh_offsets()["comp"], 0)).translate((x, 0, z))
        wheel_pt = part("middle_wheel", mid(middle_ring()), "back_down", C[th.wheel])
        if th.wheel != th.crank and th.wheel_rim:
            inlay(wheel_pt, [(th.crank, disc(32.4, x, z, 64).difference(disc(31.2, x, z, 64)))], RIM_Y[0], disc(32.6, x, z, 64))
        add(wheel_pt, [(0, -90, 0)], "Slide the middle wheel, open side to the front, onto its peg.")
        add(part("clutch_spring", mid(clutch_spring()), "back_down", C[th.prism]), [(0, -90, 0)],
            "Lay the clutch spring into the middle wheel so that its two bumps drop into notches.")
        add(part("middle_pinion", mid(middle_pinion()), "back_down", C[th.wheel]), [(0, -90, 0)],
            "Push the small middle gear on, turning it until the three pegs of the spring go into its holes.")
        ck = T(CRANK[0], 0, CRANK[1]) @ Ry(mesh_offsets()["crank"])
        add(part("crank_pinion", crank_gear().rotate((0, mesh_offsets()["crank"], 0)).translate((CRANK[0], 0, CRANK[1])), "front_down", C[th.crank]),
            [(0, -90, 0)], "Slide the small crank gear onto the axle of the crank; it only fits on the flats.")
        add(part("crank", crank_shaft(), "up", C[th.crank], ck), [(0, -90, 0)],
            "Push the crank, with its gear, into the hole in the frame until the gear meets the middle wheel.")
        for left in (True, False):
            poly, man = apron(left, c, th)
            pt = part("apron_left" if left else "apron_right", man, "front_down", C[th.apron])
            add(inlay(pt, th.apron_art, -13.0, poly.buffer(-1.5)), [(0, 0, -130)],
                "Push the left landscape up from below; it holds wheel and crank." if left else "Push the right landscape up from below.")
        add(part("foot_middle", foot_mid(c), "up", C[th.feet]), [(0, 0, -80)], "Put the middle foot under the seam.")
        add(part("foot_left", foot_end(True, c), "up", C[th.feet]), [(0, 0, -80)], "Put on the left foot.")
        add(part("foot_right", foot_end(False, c), "up", C[th.feet]), [(0, 0, -80)], "Put on the right foot.")
        squeeze = {}
        for name, way, hint in (("pin_foot_left", (-90, 0, 0), "Push a pin through the left foot until it clicks."),
                                ("pin_foot_right", (90, 0, 0), "Push a pin through the right foot until it clicks."),
                                ("pin_foot_middle", (0, 40, 0), "From the back, push the pin with the round head through the middle foot into the "
                                 "frame until it clicks and its head lies flat in its recess."),
                                ("ski_left", (0, -60, 0), "Slide the left ski's two tongues into the channels under the front of the left foot."),
                                ("pin_ski_left", (-90, 0, 0), "Lock the left ski with a short pin pushed in from the outside until it clicks."),
                                ("ski_right", (0, -60, 0), "Slide the right ski into the right foot."),
                                ("pin_ski_right", (90, 0, 0), "Lock the right ski with a short pin.")):
            if name.startswith("ski"):
                add(part(name, ski(name.endswith("left")), "up", C[th.feet]), [way], hint)
                continue
            how = "back_down" if PIN_ROWS[name][1] == "x" else "side"
            pt = part(name, pin_world(name), how, C[th.feet])
            squeeze[name] = part(name, pin_world(name, squeezed=True), how, C[th.feet])
            add(pt, [way], hint)
            steps[-1].flex = {name: squeeze[name]}
        bodies = {e: prism(c, e) for e in (True, False)}
        for k in range(N):
            w = T(gx(k))
            add(part(f"prism_{k + 1}", bodies[k % 2 == 0], "flip", C[th.prism], w), [(0, 0, 150)], "Lower prism %d with its arrow to the front, until its foot drops into the hole." % (k + 1), held=1.0)
        faces = wall_art.faces(p.name, p.font or th.font, p.letter_style or th.style, th.lowercase, N, th.cat_style, th.cat_body)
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
                add(inlay(pt, th.crest_art, CREST_Y0, poly.buffer(-1.4)), [(0, 0, 70)], "Push the crest into the groove of the beam.", held=1.0)
        for x in BEAM_PINS:
            name = f"pin_beam_{x}".replace("-", "m")
            add(part(name, pin_world(beam_pin_row(x)), "side", C[th.beam]), [(0, -90, 0)],
                "Push a pin in from the front until it clicks behind the beam: it locks beam and crest. To lift the beam off (to change "
                "the name), squeeze the two barbs at the back together and push the pin out to the front.")
            steps[-1].flex = {name: part(name, pin_world(beam_pin_row(x), squeezed=True), "side", C[th.beam])}
        bent = {}
        for k in range(N):
            even = k % 2 == 0
            turn = (1 if even else -1) * -60 * k
            pt = part(f"gear_{k + 1}", gear(even, GROW, turn, th.posts), "front_down", C[th.gears[k % 2]], T(gx(k)))
            bent[k] = part(f"gear_{k + 1}", gear(even, GROW, turn, th.posts, bent=LATCH_OPEN), "front_down", C[th.gears[k % 2]], T(gx(k)))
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
            add(inlay(pt, th.cap_art(k), CAP1, o.buffer(-1.6).difference(disc(TOOL_R + 0.4, *tool_hole(th.posts[finger_post(th.posts)]), 16)), T(gx(k))), [("turn", (gx(k), 0, 0), (0, 1, 0), SNAP_TURN), (0, -60, 0)],
                f"Hold cap {k + 1} against its gear, turned clockwise as far as it goes, push it in, then turn it back until the latch clicks. It fits one way only: "
                "if it is not upright, the gear is set wrong.")
            steps[-1].flex = {f"gear_{k + 1}": bent[k]}
        a = Assembly("gear-name-wall", parts, steps, self.min_age_months, notes=[
            "Made to be watched, with an adult turning the crank. The open gears can pinch small fingers.",
            "It is a tall toy: tie it to the wall or shelf through the two small holes at the back.",
            "Fit gears in the starting position. All numbers and all caps upright means the order is right.",
            "Panels, caps, gears, landscape and crest carry 0.6 mm inlays in other colours, printed face down on the bed.",
            "Caps lock: a hook on each post catches behind a lip in the gear, and a latch in the gear stops the cap turning back. "
            "To take a cap off, push a toothpick into the small hole in the cap, turn the cap clockwise as far as it goes and pull.",
            "A slip clutch in the middle wheel clicks if the machine is blocked: it is telling you to stop, not broken.",
            "All pins snap in. The four beam pins can come out again (squeeze their barbs at the back, push them to the front), so "
            "the beam lifts off and the name panels can be changed. The foot pins stay in for good.",
            "Print with Bambu Studio's elephant-foot compensation on (the default), so the clutch and the snaps fit as drawn."])
        a.mechanism = mechanism()
        a._crest = crest_critical(th.crest_shape) if th.crest_shape is not None else None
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
        out["middle_wheel"] = out["clutch_spring"] = out["middle_pinion"] = Ry(-120 * u, (COMP[0], 0, COMP[1]))
        out["crank"] = out["crank_pinion"] = Ry(360 * u, (CRANK[0], 0, CRANK[1]))
        return out
    v = math.radians(60) * 33 + math.radians(60 * 120 / MOVE) * 15     # gear rim plus prism foot, mm per step
    front = {k: [f"{k}_{i + 1}" for i in range(N)] for k in ("pattern", "name", "caterpillar")}
    shows = [(f"turn {j}: only the first {j} letters", j, front["name"][:j] + front["pattern"][j:]) for j in range(1, N)]
    return Mechanism(
        poses=poses, steps=N, scenes=3,
        pairs=[("gear_1", "prism_1", 0, N, v, "drive and lock, even letters"),
               ("gear_2", "prism_2", 0, N, v, "drive and lock, odd letters"),
               ("gear_1", "gear_2", 0, 0.25, 2 * math.radians(60) * 39, "gear teeth, one full tooth"),
               ("gear_3", "middle_pinion", 0, 0.25, math.radians(60) * 39 + math.radians(120) * 22, "gear teeth, one full tooth"),
               ("middle_wheel", "crank_pinion", 0, 1 / 12, math.radians(120) * 38 + 2 * math.pi * 15, "gear teeth, one full tooth")],
        station=(*station(), prism_angle), gears=((12, 12), (36, TEETH)),
        shows=[("start: patterns", 0, front["pattern"]), *shows, (f"turn {N}: the name", N, front["name"]),
               (f"turn {2 * N}: the caterpillar", 2 * N, front["caterpillar"]), (f"turn {3 * N}: patterns again", 3 * N, front["pattern"])],
        spins=[*((f"gear_{k + 1}", gx(k), 0.0, 5.0) for k in range(N)), ("middle_wheel", *COMP, 5.0), ("middle_pinion", *COMP, 5.0),
               ("crank_pinion", *CRANK, 5.0), ("crank", *CRANK, 22.0)],
        estimates=strength, robust=robust_spec)


def strength(a: Assembly):
    """How hard a pull at the top edge must be to tip the toy over, each way, with the lightest masses the parts can have
    (proved in Lean as SP toy_stays)."""
    from ..checks import R
    from ..spec import pull_data
    for way, need, got in pull_data(a)[2]:
        yield R("ME7", f"pull at the top, {way}", got >= need, "C",
                f"it takes {got:.1f} N at the top edge to tip it {way} (needs {need:g} N), even if every part prints at its lightest",
                measured=got, limit=need)

def station(grow: float = GROW):
    """One gear and one prism, for the drive-and-lock check."""
    return _gear_blank(True, grow), union(foot(), ez(disc(5.0), 8.6, 16.0))


# ---- robustness: the load cases, the clutch window, fits, retention (see robust.py) ---------------------------------
def rack_sections(grow: float = GROW):
    """(lever, width) of the letter-drive teeth at depths from root to tip, measured on the generated ring: each tooth is a
    stub standing on the gear's back, tip loaded by the prism pinion."""
    man = gear_back(grow).rotate((90, 0, 0))                 # slices of this at height h are the ring at y = h
    tip = -(PT * PM / 2 - 1.05 * PM + 0.25)                   # the stubs end here (y)
    out = []
    for y in np.arange(WEB1 + 0.15, tip, 0.3):
        cs = man.slice(float(y))
        shape = unary_union([Polygon(p).buffer(0) for p in cs.to_polygons() if len(p) > 2])
        band = shape.intersection(disc(30.5, seg=64).difference(disc(25.5, seg=64)))
        pieces = [p for p in getattr(band, "geoms", [band]) if p.area > 1]
        if pieces:
            out.append((tip - y, min(p.area for p in pieces) / 5.0))
    return out


def clutch_numbers(cl: Clutch = CLUTCH, err: float = 0.075):
    """Geometry of one arm for the slip-torque bound: Castigliano coefficient G of a circular arm loaded at its tip
    (tip deflection = F * G / (E * I)) and the root moment arm R sin(phi)."""
    phi = math.radians(cl.span - 9.5)                         # from the edge of the spoke to the bump
    g = lambda r: r ** 3 * (phi / 2 - math.sin(2 * phi) / 4)
    k = math.sin(phi) if phi < math.pi / 2 else 1.0            # the largest moment along the arm is F R sin(theta)
    return dict(phi=phi, G=(g(cl.rc - err), g(cl.rc + err)), arm=(cl.rc * k - err, cl.rc * k + err))


def running_torque(a: Assembly, mu: float) -> float:
    """Estimated torque (N mm) at the middle wheel to run the machine: friction of every turning part on its bearing, the
    weight taken as solid plastic, one prism turning, the gear train 70% efficient, and twice that for the rubbing it leaves
    out. An estimate (level H); measure it on the first print (see the physical tests)."""
    w = lambda pid: a.part(pid).mesh.volume * 1.24e-3 * 9.81e-3            # N, solid PLA
    gears = sum(mu * (w(f"gear_{k + 1}") + w(f"cap_{k + 1}")) * 6.8 for k in range(N))
    prism = mu * (w("prism_1") + sum(w(f"{k}_1") for k in ("pattern", "name", "caterpillar"))) * 5.2 * 120 / MOVE
    own = mu * sum(w(p) for p in ("middle_wheel", "clutch_spring", "middle_pinion")) * (PEG_COMP + 0.3)
    return 2 * ((gears + prism) * 0.5 / 0.7 + own)            # times 2 for rubbing the model leaves out (locks, panels, meshes)


def robust_spec(a: Assembly, res: list):
    """Everything robust.py checks for this toy: the load bounds, and what geometry says about fits and retention."""
    from .. import robust as rb
    from ..spec import NAMES
    mat = rb.materials()
    out = robust_bounds(a)
    need_run, need_snap, cl = mat["safety"]["running_gap"], mat["safety"]["snap_overlap"], CLUTCH
    for r in res:
        if r.check == "ME1" and r.measured is not None:
            out.fits.append((r.subject, r.measured, need_run, "moving parts, smallest gap over a whole turn"))
    out.fits += [("cap hook behind its lip", 2.9 + HOOK - 3.05, need_snap, "overlap that holds a cap"),
                 ("pin barb behind its wall", PIN / 2 + SNAP.barb - (PIN / 2 + 0.2), need_snap, "overlap that holds a pin"),
                 ("clutch bump in its notch", cl.depth - 0.115 - 0.3, need_snap, "bump depth that drives the letters")]
    pairs, mans = rb.near_pairs(a, 1.0)
    for (x, y), g in sorted(pairs.items()):
        if {x, y} == {"middle_wheel", "clutch_spring"}:
            continue                                        # the clutch's bumps touch their notches: that is a spring, not a fit
        if not rb.moving_together(a, x, y):
            out.fits.append((f"{x} / {y}", g, need_run, "turn past each other; gap where they stand"))
    out.parts = [p.id for p in a.parts]
    out.order = [s.part for s in a.steps]
    passed = {r.subject for r in res if r.check == "AS3" and r.status == "pass"}
    out.free = {p: (i == 0 or p in passed) for i, p in enumerate(out.order)}
    out.colours = {p.id: NAMES.get(p.colour, p.colour) for p in a.parts}
    out.held = rb.holders(a, mans)
    return out


def robust_bounds(a: Assembly, cl: Clutch | None = None):
    """The load cases: abuse on the crank, caps and pegs; the clutch's slip window; everything behind the clutch."""
    from .. import robust as rb
    from ..robust import F, Bound, dim, stress
    cl = cl or CLUTCH
    mat = rb.materials()
    pla, sf, L, e = mat["pla"], mat["safety"]["factor"], mat["loads"], mat["print"]["error"]
    sfc = mat["safety"]["behind_clutch"]
    along, across, pull_x, shear_x = pla["bend_along"], pla["bend_across"], pla["pull_across"], pla["shear_across"]
    out = rb.Robust(err=e)
    B = out.bounds.append
    grip = (ARM_Y0 - 5.5 + KNOB_TIP + 3.0) / 2                # middle of the knob, where a hand pushes
    pull, lean, press = F(0, L["pull"], "pull (N)"), F(0, L["lean"], "lean (N)"), F(0, L["press"], "press (N)")
    OCT = 1 / 1.039                                          # an octagon (with its corners rounded) is 3.9% stiffer than its inner circle
    d_rear = dim(2 * AX_FLAT, "axle across its flats, inside the gear (mm)", e)
    d_front = dim(2 * FLAT, "axle across its flats, in front of the gear (mm)", e)
    t_ = F(0, L["twist"], "twist (N mm)")
    # the crank
    B(stress("RB1", "crank axle, pulled", f"crank axle where it enters the frame's bushing, {L['pull']:.0f} N on the knob in any direction "
             "(all of it taken by the axle; the gear's hub around it is ignored)", "round", pull, F(0, CRANK_BOSS1 - grip, "lever (mm)"),
             {"d": d_rear, "c": OCT}, along, sf, "printed lying, so along the layers"))
    B(stress("RB1", "crank axle, leaned on", f"crank axle where the landscape holds it, {L['lean']:.0f} N pressing down on the knob",
             "round", lean, F(0, -13.0 - grip, "lever (mm)"), {"d": d_front, "c": OCT}, along, sf))
    B(stress("RB1", "crank arm, pushed", f"crank arm, {L['press']:.0f} N pushing the knob toward the wall", "rect", press, F(0, ARM, "arm (mm)"),
             {"b": dim(2 * FLAT, "arm width (mm)", e), "h": dim(ARM_Y1 - ARM_Y0, "arm thickness (mm)", e)}, along, sf))
    B(stress("RB1", "knob root", f"root of the knob, {L['lean']:.0f} N pressing on it", "round", lean, F(0, ARM_Y0 - grip, "lever (mm)"),
             {"d": dim(2 * (FLAT - 0.8), "knob root across flats (mm)", e), "c": OCT}, along, sf))
    B(stress("RB1", "crank collar", f"the collar that keeps the crank in, {L['pull']:.0f} N pulling the knob forward; it bears on the "
             "landscape below the axle", "rect", pull, F(0, 11.5 - (FRONT_R + 0.5) + 0.5, "overhang (mm)"),
             {"b": F(20, 27, "arc it bears on (mm)"), "h": dim(2.6, "collar thickness (mm)", e)}, across, sf,
             "the collar stands on edge while printing: taken as pulling layers apart"))
    D, d = 26.0, 2 * (HUB_R + 0.3)
    B(Bound("RB1", "crank bushing", f"the frame's bushing where it meets the back plate, {L['lean']:.0f} N on the knob, all of it taken here",
            32 * sf, [lean, F(0, BACK0 - grip, "lever (mm)"), F(D - 2 * e, D + 2 * e, "boss diameter (mm)")],
            [rb.PI, F((D - 2 * e) ** 4 - (d + 2 * e) ** 4, (D + 2 * e) ** 4 - (d - 2 * e) ** 4, "D^4 - d^4 (mm^4)")], across[0],
            note="printed upright, so this pulls layers apart"))
    u_bottom = CRANK[1] - (FRONT_R + 0.5)
    B(stress("RB1", "landscape at the crank", f"landscape below the crank, {L['pull']:.0f} N pulling the knob forward: the collar bears "
             "on the bottom of the slot, the landscape is held in the feet lower down", "rect", pull, F(0, u_bottom - (-93.0), "height above the feet (mm)"),
             {"b": F(34, 60, "width that bends (mm)"), "h": dim(4.2, "thickness (mm)", e)}, along, sf))
    B(stress("RB1", "middle gear peg", f"the frame's peg under the small middle gear, {L['press']:.0f} N pressing the gear sideways",
             "round", press, F(0, COMP_BOSS - (WEB0 + 0.6 - 8.4) / 2, "lever (mm)"), {"d": dim(2 * PEG_COMP, "peg (mm)", e)}, across, sf, "printed upright"))
    # caps, gears, keepers, prisms, crest
    B(stress("RB1", "cap hooks", f"the three hooks of a cap, {L['pull']:.0f} N pulling the cap", "shear", pull, None,
             {"area": [F(3, 3, "hooks"), dim(4.0, "hook width (mm)", e), dim(1.4, "hook length (mm)", e, 1)]}, shear_x, sf,
             "the hooks stand upright while printing, so this is between layers"))
    B(stress("RB1", "peg neck", f"neck of a gear's peg, {L['pull']:.0f} N pulling cap and gear", "tension", pull, None,
             {"area": [dim(6.8, "neck (mm)", e), dim(6.8, "neck (mm)", e)]}, pull_x, sf))
    B(stress("RB1", "gear peg", f"a gear's peg at the frame, {L['press']:.0f} N pressing the gear sideways", "round", press,
             F(0, 7.5 - (WEB0 + WEB1) / 2, "lever (mm)"), {"d": dim(16.0, "peg boss (mm)", e)}, across, sf, "printed upright"))
    B(stress("RB1", "prism lock", f"the locking ring on the back of a gear, a prism twisted by hand with {L['twist']:.0f} N mm while locked",
             "rect", t_, F(0, 4.8, "half the ring's height (mm)"), {"b": F(8, 10, "contact length (mm)"), "h": F(4, 5, "ring wall (mm)"),
                                                                 "den": [F(7.5, 10, "radius of the lock's corner (mm)")]}, across, sf,
             "contact and wall estimated from the drawing"))
    if a is not None and getattr(a, "_crest", None) is not None:
        neck, height = a._crest
        B(stress("RB1", "crest", f"the crest's shapes, {L['press']:.0f} N pushing one forward or back at its top", "rect", press,
                 F(0, height, "height above the beam (mm)"), {"b": F(neck - 2 * e, neck + 2 * e, "narrowest neck (mm)"),
                                                            "h": dim(-15.0 - CREST_Y0, "thickness (mm)", e)}, along, sf))
    # the clutch, and everything behind it
    cn = clutch_numbers(cl, e)
    E_ = F(*pla["modulus"], "E (MPa)")
    tb = math.tan(math.radians(cl.beta))
    mu = pla["friction"]
    slip_num = [E_, dim(cl.h, "arm height (mm)", e), *[dim(cl.t, "arm thickness (mm)", e)] * 3,
                F(cl.depth - 0.115 - 0.3 - 2 * e, cl.depth - 0.115 + 2 * e, "bump travel (mm)"), F(cl.r_in, cl.r_in + cl.depth, "radius of contact (mm)"),
                F(tb - 1e-4 + mu[0], tb + 1e-4 + mu[1], "tan(beta) + mu")]
    slip_den = [F(*cn["G"], "G (mm^3)"), F(1 - mu[1] * (tb + 1e-4), 1 - mu[0] * (tb - 1e-4), "1 - mu tan(beta)")]
    hi = Bound("RB2", "clutch slip torque", "the most torque the clutch can pass at the middle wheel: the load for every part behind it",
               cl.arms / 12, slip_num, slip_den, 0, True, "N mm")
    t_hi = math.ceil(hi.worst() + 1)
    hi.limit = t_hi
    t_run = running_torque(a, mu[1])
    lo = Bound("RB2", "clutch holds", f"torque the clutch holds before it slips, at least {mat['safety']['clutch_margin']:g} times the estimated "
               f"running torque of {t_run:.0f} N mm", cl.arms / 12 * 0.85, slip_num, slip_den, mat["safety"]["clutch_margin"] * t_run, False, "N mm",
               note="0.85 allows for the give of the spokes")
    out.bounds += [lo, hi]
    T = F(0, t_hi, "slip torque (N mm)")
    lever, w = max(rack_sections(), key=lambda s: s[0] / s[1] ** 2)
    B(Bound("RB3", "letter drive teeth", "letter-drive teeth on the back of a gear when the clutch slips, one tooth loaded at its tip "
            "(the gear turns at half the wheel's speed, so it carries twice the torque)", 6 * 2 * sfc,
            [T, F(lever, lever + e, "lever to the weakest section (mm)")],
            [F(25.5, 30.5, "radius (mm)"), dim(6.8, "tooth length (mm)", e), F(w - 2 * e, w + 2 * e, "tooth width (mm)"), F(w - 2 * e, w + 2 * e, "tooth width (mm)")],
            across[0], note="stubs standing on the gear while printing: layers are pulled apart"))
    B(Bound("RB3", "front gear teeth", "front gear teeth when the clutch slips (Lewis)", 2 * sfc, [T],
            [F(36, 36, "pitch radius (mm)"), dim(9.4, "face (mm)", e), F(3, 3, "module"), F(0.32, 0.33, "Lewis Y")], along[0]))
    B(Bound("RB3", "middle pinion teeth", "small middle gear teeth when the clutch slips (Lewis)", sfc, [T],
            [F(18, 18, "pitch radius (mm)"), dim(9.4, "face (mm)", e), F(3, 3, "module"), F(0.24, 0.25, "Lewis Y")], along[0]))
    B(Bound("RB3", "crank gear teeth", "crank gear and middle wheel teeth when the clutch slips (Lewis)", sfc, [T],
            [F(36, 36, "pitch radius (mm)"), dim(8.0, "face (mm)", e), F(2, 2, "module"), F(0.24, 0.25, "Lewis Y")], along[0]))
    B(Bound("RB3", "clutch dowels", "the three dowels that carry the clutch torque into the small middle gear", sfc, [T],
            [F(cl.key_r, cl.key_r, "radius (mm)"), F(3, 3, "dowels"), rb.PI, dim(2.3, "dowel radius (mm)", e, 1), dim(2.3, "dowel radius (mm)", e, 1)], shear_x[0]))
    # springs and snaps
    B(Bound("RB2", "clutch arm strain", "strain at the root of a clutch arm while it slips (it may slip many times)", 0.5,
            [F(cl.depth - 0.115 - 2 * e, cl.depth - 0.115 + 2 * e, "bump travel (mm)"), F(*cn["arm"], "R sin(phi) (mm)"), dim(cl.t, "arm thickness (mm)", e)],
            [F(*cn["G"], "G (mm^3)")], pla["strain_often"], True, ""))
    lt, rm = LATCH_R1 - LATCH_R0, (LATCH_R0 + LATCH_R1) / 2
    B(Bound("RB3", "cap latch strain", "strain in a gear's latch while a cap goes on, or while a toothpick releases it", 1.5,
            [dim(lt, "latch thickness (mm)", e), F(0, LATCH_OPEN + 2 * e, "swing (mm)")], [F(LATCH_L - 0.5, LATCH_L, "latch length (mm)")] * 2,
            pla["strain_once"], True, ""))
    sag = rm * (1 - math.cos(LATCH_L / rm))                  # the push along the arc bends its root through this lever
    B(stress("RB1", "cap latch", f"a gear's cap latch, the cap twisted with {L['twist']:.0f} N mm against its held gear: the post pushes the "
             "latch's end along its length", "rect", F(0, L["twist"], "twist (N mm)"), F(0, sag + e, "bow of the arc (mm)"),
             {"b": dim(POST_D - LATCH_RAMP, "depth over which the post bears (mm)", e, 1), "h": dim(lt, "latch thickness (mm)", e),
              "den": [F(LATCH_R0, LATCH_R1, "radius where the post meets the latch (mm)")]}, along, sf, "the latch lies flat while printing"))
    for size, what in ((PIN, "8 mm foot pins"), (PIN_B, "6 mm beam and middle-foot pins")):
        tp = (size - SNAP.slot * size / PIN) / 2
        B(Bound("RB3", f"snap prong strain, {what}", f"strain in a prong of the {what} while it passes its holes", 1.5,
                [dim(tp, "prong thickness (mm)", e), F(0, SNAP.barb + 0.2 + 2 * e, "bend (mm)")], [F(SNAP.length - 0.5, SNAP.length, "prong (mm)")] * 2,
                pla["strain_once"], True, ""))
    return out

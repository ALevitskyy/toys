"""Visual themes for the gear name wall. Pure 2D artwork in millimetres; the mechanics never depend on it.

Every theme supplies outlines and inlays for four decorated parts (caps, gears, apron, crest), colours for every role, and
the lettering. Coordinates: caps and gears are centred on their axis; apron and crest use wall coordinates (x across,
z up; z = 0 is the gear axis). Inlay items are (colour name, polygon), later ones on top.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from .wall_art import heart

XE = 230.0                        # half width of the body
CREST0 = 142.75                   # top of the beam
APRON0 = -99.8
PITCH, N = 72.0, 6
XS = [(k - 2.5) * PITCH for k in range(N)]


# ---- small shapes ---------------------------------------------------------------------------------
def circle(r, x=0.0, z=0.0):
    return Point(x, z).buffer(r, quad_segs=24)


def ring(r1, r0, x=0.0, z=0.0):
    return circle(r1, x, z).difference(circle(r0, x, z))


def soft(p, r=1.5):
    """Round every corner, inside and out."""
    return p.buffer(-r, quad_segs=8).buffer(2 * r, quad_segs=8).buffer(-r, quad_segs=8)


def at(p, x=0.0, z=0.0, s=1.0, rot=0.0):
    return affinity.translate(affinity.rotate(affinity.scale(p, s, s, origin=(0, 0)), rot, (0, 0)), x, z)


def star(r=1.0, inner=0.5, n=5):
    pts = [((r if i % 2 == 0 else r * inner) * math.sin(math.pi * i / n), (r if i % 2 == 0 else r * inner) * math.cos(math.pi * i / n)) for i in range(2 * n)]
    return Polygon(pts)


def flower(n=6, r=9.5, d=14.5, core=12):
    return unary_union([circle(core)] + [circle(r, d * math.sin(2 * math.pi * i / n), d * math.cos(2 * math.pi * i / n)) for i in range(n)])


def rays(n, r0, r1, w=0.5, off=0.0):
    out = []
    for i in range(n):
        a, h = 2 * math.pi * i / n + off, math.pi / n * w
        out.append(Polygon([(r * math.cos(a + s), r * math.sin(a + s)) for r, s in ((r0, -h), (r1, -h), (r1, h), (r0, h))]))
    return unary_union(out)


def dots(n, r, size, off=0.0):
    return unary_union([circle(size, r * math.cos(2 * math.pi * i / n + off), r * math.sin(2 * math.pi * i / n + off)) for i in range(n)])


def arc(r, a0, a1, w, x=0.0, z=0.0):
    pts = [(x + r * math.cos(t), z + r * math.sin(t)) for t in np.radians(np.linspace(a0, a1, 40))]
    return LineString(pts).buffer(w / 2, quad_segs=8)


def spiral(r0, r1, turns, w):
    t = np.linspace(0, 1, 160)
    pts = [((r0 + (r1 - r0) * u) * math.cos(2 * math.pi * turns * u), (r0 + (r1 - r0) * u) * math.sin(2 * math.pi * turns * u)) for u in t]
    return LineString(pts).buffer(w / 2, quad_segs=8)


def leaf(length=22.0, width=10.0):
    r = (length**2 / 4 + width**2 / 4) / width
    return circle(r, 0, r - width / 2).intersection(circle(r, 0, -(r - width / 2)))


def cloud(w=60.0):
    s = w / 60
    return unary_union([circle(10 * s, -19 * s, 0), circle(14 * s, -5 * s, 7 * s), circle(12 * s, 11 * s, 4 * s), circle(8.5 * s, 21.5 * s, -1.5 * s),
                        box(-24 * s, -10 * s, 24 * s, 0)])


def fish():
    body = affinity.scale(circle(9), 1.25, 0.8)
    return soft(body.union(Polygon([(-8, 0), (-17, 7.5), (-14.5, 0), (-17, -7.5)])), 0.7)


def face(mood: int, s: float = 1.0):
    """Eyes and mouth, black, about 26 mm wide."""
    eyes = [circle(2.9, -7, 4.5), circle(2.9, 7, 4.5)]
    mouths = [arc(8, 205, 335, 2.6, 0, 0.5), unary_union([Polygon([(8.5 * math.cos(t), 8.5 * math.sin(t) - 2) for t in np.linspace(math.pi, 2 * math.pi, 24)])]),
              circle(3.6, 0, -6.5), arc(9, 225, 315, 2.6, 0, 2), arc(7, 190, 300, 2.6, 2, 0), arc(8, 200, 340, 2.6, 0, 1)]
    if mood == 3:
        eyes = [arc(3.2, 20, 160, 2.2, -7, 3), arc(3.2, 20, 160, 2.2, 7, 3)]
    if mood == 4:
        eyes = [circle(2.9, -7, 4.5), arc(3.2, 200, 340, 2.2, 7, 5.5)]
    return at(unary_union([*eyes, mouths[mood % 6]]), 0, 0, s)


def profile(f: Callable[[float], float], x0=-XE, x1=XE, base=APRON0, n=400):
    xs = np.linspace(x0, x1, n)
    return Polygon([(x0, base), *[(x, f(x)) for x in xs], (x1, base)])


def band(polys, lo=CREST0, x1=XE + 4):
    """A crest that stands on the beam along its whole width."""
    return soft(unary_union([box(-x1, lo, x1, lo + 7), *polys]).intersection(box(-x1, lo, x1, lo + 60)), 1.2).union(box(-x1, lo, x1, lo + 4))


# ---- themes -------------------------------------------------------------------------------------------
@dataclass
class Theme:
    title: str
    idea: str
    frame: str
    gears: tuple[str, str]
    cap: tuple[str, str]                         # base colour of even and odd caps
    apron: str
    crest: str
    prism: str
    crank: str
    feet: str
    letter_paper: str
    letter_ink: str
    letter_edge: str
    cat: tuple[str, str]                         # caterpillar segment colours
    font: str = "nunito"
    style: str = "sticker"
    lowercase: bool = False
    cap_outline: Callable[[int], Polygon] = lambda k: circle(23)
    cap_art: Callable[[int], list] = lambda k: []
    gear_art: Callable[[int], list] = lambda k: []
    apron_top: Callable[[float], float] = lambda x: -50.0
    apron_art: list = field(default_factory=list)
    crest_shape: Polygon | None = None
    crest_art: list = field(default_factory=list)


def hills(*waves, base=-52.0):
    return lambda x: base + sum(a * math.sin(2 * math.pi * x / w + p) for a, w, p in waves)


def daisy(k):
    return [("orange", circle(8.2))]


def _meadow():
    top = hills((10, 190, 0.4), (4, 71, 1.0))
    blooms = [(at(flower(5, 3.4, 4.4, 4), x, z), circle(2.2, x, z)) for x, z in ((-196, -78), (-158, -88), (-118, -74), (98, -80), (140, -70), (176, -86), (205, -72))]
    crest = band([circle(r, x, CREST0 - 4) for x, r in zip(np.arange(-210, 230, 42), (24, 30, 26, 34, 27, 33, 25, 31, 26, 32, 24))])
    return Theme("Meadow", "Daisies turn on a green hill", "white", ("orange", "green"), ("white", "white"), "green", "green", "green", "orange", "green",
                 "green", "white", "black", ("green", "orange"), cap_outline=lambda k: soft(flower(8, 6.6, 17.4, 16), 1.0), cap_art=daisy,
                 gear_art=lambda k: [("white", dots(12, 29.5, 1.9))], apron_top=top,
                 apron_art=[i for p, c in blooms for i in (("white", p), ("orange", c))], crest_shape=crest,
                 crest_art=[i for x, z in ((-170, 12), (-92, 16), (-30, 11), (48, 15), (124, 14), (190, 10)) for i in
                            (("white", at(flower(5, 3.2, 4.2, 4), x, CREST0 + z)), ("orange", circle(2.1, x, CREST0 + z)))])


def _ocean():
    top = lambda x: -50 + 9 * abs(math.sin(math.pi * x / 72))**1.4 + 3 * math.sin(2 * math.pi * x / 230)
    crest = band([circle(24, x, CREST0 - 7) for x in np.arange(-216, 230, 36)])
    foam = unary_union([arc(17, 25, 155, 3.0, x, CREST0 - 6) for x in np.arange(-216, 230, 36)])
    bubbles = unary_union([circle(r, x, z) for x, z, r in ((-200, -76, 5), (-186, -64, 3), (-120, -80, 4), (-108, -68, 2.4), (90, -74, 4), (150, -82, 5.5), (164, -70, 3), (206, -78, 4))])
    return Theme("Ocean", "Orange fish swim on rolling waves", "white", ("blue", "white"), ("white", "orange"), "blue", "blue", "blue", "orange", "blue",
                 "blue", "white", "black", ("orange", "blue"),
                 cap_art=lambda k: [("orange" if k % 2 == 0 else "white", at(fish(), 1.5, 0, 1.12, 8 if k % 4 < 2 else -8)), ("black", circle(1.9, 7.6, 2.4 if k % 4 < 2 else -0.2))],
                 gear_art=lambda k: [("white" if k % 2 == 0 else "blue", dots(10, 29, 2.4) )], apron_top=top, apron_art=[("white", bubbles)],
                 crest_shape=crest, crest_art=[("white", foam)])


def _night():
    top = hills((9, 240, 1.2), (3, 83, 0.2))
    stars = [("white", at(soft(star(7, 0.5), 0.5), x, z, s, r)) for x, z, s, r in
             ((-196, 152, 0.9, 10), (-128, 158, 1.2, -12), (-70, 151, 0.8, 20), (60, 155, 1.0, 5), (128, 152, 0.8, -8), (176, 159, 1.2, 14))]
    moon = circle(16, 0, 162).difference(circle(14, 8, 166))
    crest = band([cloud_at(x, CREST0 + 6, w) for x, w in ((-180, 96), (-96, 88), (-10, 110), (84, 90), (172, 100))])
    return Theme("Night", "Stars and a moon over a sleeping town", "black", ("blue", "white"), ("orange", "orange"), "blue", "blue", "blue", "orange", "black",
                 "blue", "white", "black", ("orange", "blue"), cap_outline=lambda k: soft(star(27.5, 0.68), 2.6),
                 cap_art=lambda k: [("black", at(face(3, 0.72), 0, -0.5))], gear_art=lambda k: [("white" if k % 2 == 0 else "blue", dots(8, 29.5, 1.9))],
                 apron_top=top, apron_art=[i for x, h in ((-200, 26), (-150, 20), (-110, 24), (96, 22), (140, 26), (190, 20)) for i in
                                           (("black", box(x - 13, -96, x + 13, -96 + h)), ("orange", unary_union([box(x - 8, -90, x - 2, -83), box(x + 2, -90, x + 8, -83)])))],
                 crest_shape=crest, crest_art=[*stars, ("orange", moon)])


def cloud_at(x, z, w):
    return at(cloud(w), x, z)


def _bauhaus():
    caps = [circle(23), soft(box(-21, -21, 21, 21), 3), soft(Polygon([(26.5 * math.sin(t), 26.5 * math.cos(t) - 3.5) for t in (0, 2.0944, 4.18879)]).buffer(6), 2)]

    def art(k):
        j, dark = k % 3, "black" if k % 2 == 0 else "white"
        return [(dark, [circle(11), at(box(-9, -9, 9, 9), 0, 0, 1, 45), arc(12, 0, 180, 5, 0, -4)][j])]
    xs = np.arange(-210, 228, 60)
    crest = box(-XE - 4, CREST0, XE + 4, CREST0 + 5)
    shapes, arts = [], []
    for i, x in enumerate(xs):
        if i % 3 == 0:
            shapes.append(circle(26, x, CREST0))
            arts.append(("orange", circle(15, x, CREST0).intersection(box(-400, CREST0 + 2, 400, 400))))
        elif i % 3 == 1:
            shapes.append(box(x - 22, CREST0, x + 22, CREST0 + 24))
            arts.append(("blue", box(x - 22, CREST0 + 2, x, CREST0 + 24)))
        else:
            shapes.append(Polygon([(x - 26, CREST0), (x + 26, CREST0), (x, CREST0 + 30)]))
            arts.append(("white", circle(6, x, CREST0 + 9)))
    return Theme("Bauhaus", "Circles, squares and triangles, nothing else", "white", ("orange", "blue"), ("white", "black"), "black", "black", "black", "black", "black",
                 "orange", "black", "white", ("blue", "orange"), font="rubik", style="solid", cap_outline=lambda k: caps[k % 3], cap_art=art,
                 apron_top=lambda x: -52.0, apron_art=[("white", unary_union([box(x - 1.5, -94, x + 1.5, -58) for x in np.arange(-208, -90, 12)])),
                                                       ("orange", circle(15, 120, -76)), ("blue", box(150, -91, 180, -61)),
                                                       ("white", Polygon([(192, -91), (222, -91), (207, -63)]))],
                 crest_shape=soft(unary_union([crest, *shapes]).intersection(box(-XE - 4, CREST0, XE + 4, 300)), 1.2).union(crest), crest_art=arts)


def _caterpillar():
    top = hills((6, 130, 0.0), base=-54)
    leaves = [at(leaf(58, 26), x, CREST0 + 8, 1, r) for x, r in zip(np.arange(-210, 230, 42), (30, -24, 28, -30, 24, -26, 30, -24, 28, -30, 26))]
    veins = [("white", at(LineString([(-20, 0), (20, 0)]).buffer(0.9), x, CREST0 + 9, 1, r)) for x, r in zip(np.arange(-210, 230, 42), (30, -24, 28, -30, 24, -26, 30, -24, 28, -30, 26))]

    def art(k):
        if k == N - 1:
            return [("black", at(face(1, 0.95), 0, 1))]
        return [("white", ring(15.5, 10.5))] if k % 2 else [("green", ring(15.5, 10.5))]
    return Theme("Caterpillar", "The gears themselves are one long caterpillar", "white", ("green", "white"), ("orange", "green"), "green", "green", "green", "orange", "green",
                 "orange", "black", "white", ("green", "orange"), cap_outline=lambda k: circle(23) if k < N - 1 else
                 soft(unary_union([circle(23), *(LineString([(s * 8, 14), (s * 12, 24)]).buffer(2.4) for s in (-1, 1)), *(circle(4.0, s * 12.5, 25.0) for s in (-1, 1))]), 0.8),
                 cap_art=art, gear_art=lambda k: [], apron_top=top,
                 apron_art=[("white", at(leaf(26, 9), x, z, 1, r)) for x, z, r in ((-200, -78, 20), (-160, -84, -30), (-118, -76, 15), (96, -80, -20), (140, -76, 25), (186, -84, -15))],
                 crest_shape=band(leaves), crest_art=veins)


def _mono():
    top = lambda x: -54.0
    a = 13.0
    chk = unary_union([box(i * a, -100 + j * a, i * a + a - 0.4, -100 + j * a + a - 0.4) for i in range(-18, 18) for j in range(4) if (i + j) % 2 == 0])
    crest = band([circle(17, x, CREST0 + 2) for x in np.arange(-216, 230, 36)])
    return Theme("High contrast", "Black and white for the youngest eyes, one orange spark", "white", ("black", "white"), ("orange", "orange"), "white", "black", "black",
                 "orange", "black", "orange", "black", "white", ("black", "orange"),
                 cap_art=lambda k: [("black", ring(20.5, 15.5)), ("white", ring(15.5, 8.5)), ("black", circle(8.5))],
                 gear_art=lambda k: [("white" if k % 2 == 0 else "black", rays(12, 25.5, 31.5, 0.5))], apron_top=top, apron_art=[("black", chk)],
                 crest_shape=crest, crest_art=[("white", unary_union([circle(8.5, x, CREST0 + 6) for x in np.arange(-216, 230, 36)]))])


def _sunshine():
    top = lambda x: -56 + 10 * abs(math.sin(math.pi * (x + 20) / 66))
    clouds = [cloud_at(x, CREST0 + 7, w) for x, w in ((-188, 92), (-104, 100), (-12, 92), (78, 104), (176, 100))]
    return Theme("Sunshine", "Six smiling suns in a blue sky", "blue", ("orange", "white"), ("orange", "orange"), "white", "white", "orange", "white", "white",
                 "white", "blue", "black", ("orange", "blue"), style="solid", cap_art=lambda k: [("black", at(face((k * 2 + 1) % 6, 0.95), 0, 0))],
                 gear_art=lambda k: [("white" if k % 2 == 0 else "orange", rays(12, 25.5, 32.0, 0.5))], apron_top=top, crest_shape=band(clouds),
                 crest_art=[])


def _snail():
    top = hills((9, 210, 2.0), (4, 77, 0.5))
    tufts = [Polygon([(x - 12, CREST0), (x - 7 + 3 * ((i * 7) % 3 - 1), CREST0 + 18 + 4 * (i % 3)), (x, CREST0 + 4), (x + 5 + 3 * ((i * 5) % 3 - 1), CREST0 + 22 - 3 * (i % 2)), (x + 12, CREST0)])
             for i, x in enumerate(np.arange(-222, 226, 24))]
    return Theme("Snail garden", "Spiral shells roll through the grass", "green", ("white", "orange"), ("orange", "white"), "white", "white", "orange", "orange", "white",
                 "orange", "white", "black", ("orange", "green"), font="balsamiq",
                 cap_art=lambda k: [("white" if k % 2 == 0 else "orange", spiral(1.5, 18, 2.6, 3.0))],
                 gear_art=lambda k: [("green", dots(12, 29.5, 1.9))], apron_top=top,
                 apron_art=[("green", unary_union([circle(5, x, z) for x, z in ((-200, -80), (-150, -72), (-112, -86), (100, -76), (150, -84), (196, -74))]))],
                 crest_shape=band([soft(t, 0.8) for t in tufts]))


def _town():
    shapes, arts = [], []
    for i, x in enumerate(np.arange(-198, 220, 66)):
        w, h = 27, (16, 24, 12, 20)[i % 4]
        shapes += [box(x - w, CREST0, x + w, CREST0 + h), Polygon([(x - w - 4, CREST0 + h - 1), (x + w + 4, CREST0 + h - 1), (x, CREST0 + h + 22)])]
        arts += [("blue", Polygon([(x - w - 1, CREST0 + h + 1), (x + w + 1, CREST0 + h + 1), (x, CREST0 + h + 19)])),
                 ("white", unary_union([box(x - 14, CREST0 + 3, x - 5, CREST0 + min(h - 2, 13)), box(x + 5, CREST0 + 3, x + 14, CREST0 + min(h - 2, 13))]))]
    dash = unary_union([box(x - 11, -78, x + 11, -73) for x in np.arange(-204, 220, 40)])
    return Theme("Little town", "Roofs above, wheels on a road below", "white", ("blue", "orange"), ("black", "black"), "black", "orange", "blue", "orange", "black",
                 "blue", "white", "black", ("orange", "blue"), font="rubik",
                 cap_art=lambda k: [("white", ring(18.5, 14.0)), ("white", unary_union([rays(6, 5, 14.5, 0.34), circle(5.5)]))],
                 apron_top=lambda x: -52.0, apron_art=[("white", dash)],
                 crest_shape=soft(unary_union([box(-XE - 4, CREST0, XE + 4, CREST0 + 5), *shapes]).intersection(box(-XE - 4, CREST0, XE + 4, 300)), 1.0).union(
                     box(-XE - 4, CREST0, XE + 4, CREST0 + 4)), crest_art=arts)


def _friends():
    crest = band([circle(21, x, CREST0) for x in np.arange(-210, 230, 42)])
    return Theme("Friends", "Six faces, six moods, peeking out of the machine", "white", ("blue", "green"), ("white", "white"), "blue", "green", "blue", "green", "blue",
                 "green", "white", "black", ("green", "blue"), lowercase=True, cap_art=lambda k: [("black", face(k))],
                 gear_art=lambda k: [("white", dots(16, 30, 1.5))], apron_top=lambda x: -56 + 9 * abs(math.sin(math.pi * x / 42)),
                 crest_shape=crest, crest_art=[("white", unary_union([at(heart(), x, CREST0 + 9, 10) for x in np.arange(-210, 230, 42)]))])


THEMES: dict[str, Callable[[], Theme]] = {
    "meadow": _meadow, "ocean": _ocean, "night": _night, "bauhaus": _bauhaus, "caterpillar": _caterpillar,
    "contrast": _mono, "sunshine": _sunshine, "snail": _snail, "town": _town, "friends": _friends}

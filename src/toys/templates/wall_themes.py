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


def bumps(r, sink, n=12):
    """An even number of equal bumps along the beam, so the seam in the middle falls in a valley."""
    w = 2 * (XE + 4) / n
    return [((j - (n - 1) / 2) * w, circle(r, (j - (n - 1) / 2) * w, CREST0 - sink)) for j in range(n)]


def mirrored(items):
    """Shapes given for the right half, repeated on the left, so nothing meets the seam."""
    return [q for p in items for q in (p, affinity.scale(p, -1, 1, origin=(0, 0)))]


def ladybird(spots: int, s: float = 1.0):
    """Seen from above, head up. (body, black parts); the number of spots counts the gear."""
    place = {1: [(0, -3)], 2: [(-8, -2), (8, -2)], 3: [(-9, 3), (9, 3), (0, -11)], 4: [(-9, 4), (9, 4), (-8, -10), (8, -10)],
             5: [(-9.5, 5), (9.5, 5), (-9, -9), (9, -9), (0, -2)], 6: [(-10, 6), (10, 6), (-10.5, -4), (10.5, -4), (-6.5, -14), (6.5, -14)]}[spots]
    head = circle(13, 0, 15.5).difference(circle(22.5, 0, -8.5))
    line = box(-0.9, -26, 0.9, 14) if spots not in (1, 3, 5) else box(-0.9, 2.5 if spots != 3 else -5, 0.9, 14)
    return at(unary_union([head, line, *(circle(3.9, x, z) for x, z in place)]), 0, 0, s)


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
    wheel: str
    crank: str
    feet: str
    letter_paper: str
    letter_ink: str
    letter_edge: str
    cat: tuple[str, str]                         # caterpillar segment colours
    font: str = "nunito"
    style: str = "sticker"
    lowercase: bool = False
    cat_style: str = "feet"
    posts: tuple = (90, 210, 320)                # degrees; chosen to lie under the widest parts of the cap
    cap_outline: Callable[[int], Polygon] = lambda k: circle(26)
    cap_art: Callable[[int], list] = lambda k: []
    gear_art: Callable[[int], list] = lambda k: []
    apron_top: Callable[[float], float] = lambda x: -50.0
    apron_extra: Polygon | None = None
    apron_art: list = field(default_factory=list)
    crest_shape: Polygon | None = None
    crest_art: list = field(default_factory=list)


def hills(*waves, base=-52.0):
    return lambda x: base + sum(a * math.sin(2 * math.pi * x / w + p) for a, w, p in waves)


def _meadow():
    b = bumps(26, 4, 10)
    heads = [(x, z) for j, (x, _) in enumerate(b) if j % 2 == (0 if x < 0 else 1) for z in [CREST0 + 10.5]]
    blooms = [(x, z) for q in (-1, 1) for x, z in ((q * 150, -76), (q * 116, -72), (q * 130, -90))]

    def art(k):
        centre = [("orange", circle(10.5))]
        return centre + ([("black", at(face(0, 0.52), 0, 0.2))] if k == 3 else [])
    bug = at(circle(7.5), 0, CREST0)
    return Theme("Meadow", "Daisies tumble round; one of them is smiling", "white", ("orange", "green"), ("white", "white"), "green", "green", "orange", "white", "orange",
                 "white", "green", "white", "black", ("green", "orange"),
                 posts=(90, 210, 270), cap_outline=lambda k: soft(unary_union([circle(20), *(circle(9.6, 20.4 * math.sin(i * math.pi / 3), 20.4 * math.cos(i * math.pi / 3)) for i in range(6))]), 0.8),
                 cap_art=art, apron_top=hills((7, 235, 1.57), (3, 78, 1.57)),
                 apron_art=[i for x, z in blooms for i in (("white", at(flower(6, 3.0, 4.6, 4), x, z)), ("orange", circle(2.5, x, z)))], crest_shape=band([c for _, c in b]),
                 crest_art=[i for x, z in heads for i in (("white", at(flower(6, 2.9, 4.4, 4), x, z)), ("orange", circle(2.3, x, z)))])


def big_fish():
    body = affinity.scale(circle(14.5), 1.12, 0.86)
    tail = Polygon([(-13, 0), (-24, 11), (-20.5, 0), (-24, -11)])
    fin = Polygon([(-3, 10), (8, 10), (-6, 19)])
    return at(soft(unary_union([body, tail, fin]), 1.0), 2.5, -1)


def _ocean():
    b = bumps(24, 4, 12)
    foam = unary_union([arc(16.5, 34, 146, 3.2, x, CREST0 - 4) for x, _ in b])
    chains = unary_union([circle(r, x + dx, z) for q in (-1, 1) for x in (q * 108, q * 144) for dx, z, r in ((0, -84, 2.6), (3, -73, 3.8), (-1, -60, 5.2))])

    def art(k):
        f, eye, gill = big_fish(), circle(2.5, 12, 3), arc(9, -38, 38, 2.0, -1, -1)
        if k == 4:                                           # one of them has turned round to look at the others
            f, eye, gill = (affinity.scale(q, -1, 1, origin=(0, 0)) for q in (f, eye, gill))
        return [("orange", f), ("black", eye), ("white", gill)]
    return Theme("Ocean", "Six fish somersault; one swims the other way", "white", ("blue", "orange"), ("white", "white"), "blue", "blue", "blue", "white", "orange", "blue",
                 "blue", "white", "black", ("orange", "blue"), cat_style="fins", cap_art=art,
                 gear_art=lambda k: [("white", dots(12, 28.6, 1.5))], apron_top=lambda x: -50 + 8 * abs(math.sin(math.pi * x / 66))**1.4,
                 apron_art=[("white", chains)], crest_shape=band([c for _, c in b]), crest_art=[("white", foam)])


def cloud_at(x, z, w):
    return at(cloud(w), x, z)


def house(x, base, w, h, roof):
    return unary_union([box(x - w / 2, base, x + w / 2, base + h), Polygon([(x - w / 2 - 2.5, base + h - 0.5), (x + w / 2 + 2.5, base + h - 0.5), (x, base + h + roof)])])


def _night():
    clouds = mirrored([cloud_at(x, CREST0 + 7, w) for x, w in ((60, 112), (150, 100), (206, 66))])
    moon = circle(15.5, 60, CREST0 + 21).difference(circle(12.5, 68, CREST0 + 25))
    stars = [("white", at(soft(star(6.4, 0.5), 0.5), x, z, 1, r)) for x, z, r in ((-64, CREST0 + 22, 8), (-42, CREST0 + 11, -10), (-150, CREST0 + 18, 5), (-206, CREST0 + 11, 12),
                                                                                  (150, CREST0 + 18, -8), (206, CREST0 + 11, 6))]
    homes = [(q * x, w, h, rf) for q in (-1, 1) for x, w, h, rf in ((112, 18, 15, 11), (134, 15, 22, 10), (156, 18, 13, 12))]
    return Theme("Night", "Sleepy stars roll over a town at night", "black", ("blue", "white"), ("orange", "orange"), "blue", "blue", "blue", "white", "orange", "black",
                 "blue", "white", "black", ("orange", "blue"), cat_style="sleep", posts=(90, 234, 306), cap_outline=lambda k: soft(star(37, 0.62), 4.0),
                 cap_art=lambda k: [("black", at(sleepy(k), 0, -0.5, 1.12))], gear_art=lambda k: [], apron_top=hills((5, 250, 1.57), base=-51),
                 apron_art=[i for x, w, h, rf in homes for i in (("black", house(x, -97, w, h, rf)), ("orange", box(x - 4, -93, x + 1, -87)),
                                                                 ("white", box(x - 4, -82, x + 1, -78) if h > 18 else Polygon()))],
                 crest_shape=band(clouds), crest_art=[*stars, ("orange", moon)])


def sleepy(k):
    shut = [arc(4.2, 200, 340, 2.6, q * 8, 5.5) for q in (-1, 1)]
    mouth = [arc(7, 205, 335, 2.6, 0, -1), circle(3.6, 0, -7.5), arc(6, 215, 325, 2.6, 0, -2)][k % 3]
    if k == 4:
        shut[1] = circle(3.4, 8, 4.5)                        # one of them is not asleep
    return unary_union([*shut, mouth])


def _bauhaus():
    tri3 = Polygon([(31 * math.sin(t), 31 * math.cos(t) - 1) for t in (0, 2.0944, 4.18879)]).buffer(6)
    caps = [circle(26), soft(box(-24.5, -24.5, 24.5, 24.5), 3), soft(tri3, 2)]

    def art(k):
        j, dark, hot = k % 3, "black" if k % 2 == 0 else "white", "orange" if k % 2 else "blue"
        if j == 0:
            return [(dark, circle(17).intersection(box(-30, -30, 0, 30))), (hot, circle(17).intersection(box(0, -30, 30, 30)))]
        if j == 1:
            return [(dark, box(-16, -16, 16, 16)), (hot, Polygon([(-16, -16), (16, -16), (16, 16)]))]
        t = Polygon([(21 * math.sin(a), 21 * math.cos(a) - 3) for a in (0, 2.0944, 4.18879)])
        return [(dark, t), (hot, t.intersection(box(0, -40, 40, 40)))]
    crest = box(-XE - 4, CREST0, XE + 4, CREST0 + 6)
    shapes, arts = [], []
    for k, x in enumerate(XS):
        sh = [circle(27, x, CREST0), box(x - 25, CREST0, x + 25, CREST0 + 25), Polygon([(x - 31, CREST0), (x + 31, CREST0), (x, CREST0 + 33)])][(0, 1, 2, 2, 1, 0)[k]]
        inner = sh.buffer(-5, join_style="mitre").intersection(box(-400, CREST0 + 3, 400, 400))
        shapes.append(sh)
        arts.append((("orange", "blue")[k % 2], inner))
    ap = [i for q in (-1, 1) for i in (("orange", circle(12, q * 112, -76)), ("blue", box(q * 138 - 11, -87, q * 138 + 11, -65)),)]
    return Theme("Bauhaus", "Circle, square, triangle, and nothing else", "white", ("orange", "blue"), ("white", "black"), "black", "black", "black", "white", "orange", "black",
                 "orange", "black", "white", ("blue", "orange"), font="rubik", style="solid", cat_style="geo", posts=(90, 210, 322), cap_outline=lambda k: caps[k % 3], cap_art=art,
                 gear_art=lambda k: [], apron_top=lambda x: -44.0, apron_art=ap,
                 crest_shape=soft(unary_union([crest, *shapes]).intersection(box(-XE - 4, CREST0, XE + 4, 300)), 1.0).union(crest), crest_art=arts)


def _ladybird():
    b = bumps(26, 3, 10)
    clover = [at(leafy(), x, CREST0 + 13, 0.85) for j, (x, _) in enumerate(b) if j % 2 == (0 if x < 0 else 1)]

    def art(k):
        eyes = [circle(2.4, q * 5.5, 20.5) for q in (-1, 1)]
        return [("black", ladybird(k + 1)), ("white", unary_union(eyes))]
    return Theme("Ladybirds", "Count the spots: one to six", "white", ("green", "white"), ("orange", "orange"), "green", "green", "green", "white", "orange", "green",
                 "green", "white", "black", ("green", "orange"), cap_art=art, gear_art=lambda k: [("white" if k % 2 == 0 else "green", dots(12, 28.6, 1.4))],
                 apron_top=hills((6, 235, 1.57), (3, 78, 1.57)),
                 apron_art=[("white", unary_union([at(leafy(), q * x, z, 1, q * rot) for q in (-1, 1) for x, z, rot in ((111, -84, 15), (138, -83, -20), (125, -72, 5))]))],
                 crest_shape=band([c for _, c in b]), crest_art=[("white", unary_union(clover))])


def leafy():
    """A clover of three leaves."""
    return unary_union([circle(4.4, 4.6 * math.sin(a), 4.6 * math.cos(a)) for a in (0, 2.0944, 4.18879)] + [box(-0.9, -12, 0.9, 0)])


def _contrast():
    b = bumps(19.5, 0, 12)
    friends = [1, 4, 3]

    def art(k):
        if k % 2 == 0:
            return [("black", unary_union([at(face(friends[k // 2], 1.25)), circle(26).difference(circle(22.6))]))]
        return [("white", ring(21.5, 14.5)), ("white", circle(7.5))]
    return Theme("High contrast", "Black, white and one orange spark", "white", ("black", "orange"), ("white", "black"), "black", "black", "black", "white", "orange", "black",
                 "orange", "black", "white", ("black", "orange"), cap_art=art, gear_art=lambda k: [],
                 apron_top=lambda x: -48.0, crest_shape=band([c for _, c in b]),
                 crest_art=[("white", unary_union([ring(12.5, 6.0, x, CREST0 + 4.6).intersection(box(-400, CREST0 + 3, 400, 400)) for x, _ in b]))])


def _sunshine():
    clouds = mirrored([cloud_at(x, CREST0 + 7, w) for x, w in ((46, 88), (128, 100), (200, 72))])
    low = unary_union(mirrored([cloud_at(x, -70, w) for x, w in ((128, 92), (192, 84))] + [box(0, -100, 225, -78)]))
    moods = (1, 0, 4, 3, 2, 5)
    return Theme("Sunshine", "Six suns with six moods roll across a blue sky", "blue", ("orange", "orange"), ("orange", "orange"), "white", "white", "blue", "white", "orange", "blue",
                 "orange", "white", "blue", ("orange", "blue"), style="sticker", cap_art=lambda k: [("white", ring(26, 23.2)), ("black", at(face(moods[k], 1.22)))],
                 gear_art=lambda k: [("white", rays(12, 27.4, 31.0, 0.5))], apron_top=lambda x: -84.0, apron_extra=low, crest_shape=band(clouds))


def snail_shape():
    """Facing right: (foot with head and feelers, shell, spiral of the shell)."""
    foot = LineString([(-19, -14.5), (10, -14.5), (15.5, -9), (16.5, 1)]).buffer(4.2, quad_segs=10)
    feelers = unary_union([LineString([(15.5, 3), (12.5, 13)]).buffer(1.5), LineString([(17.5, 3), (20.5, 12)]).buffer(1.5), circle(2.6, 12.2, 13.5), circle(2.6, 20.6, 12.5)])
    shell = circle(13.6, -3.5, 1.0)
    return unary_union([foot, feelers]), shell, at(spiral(1.5, 10.6, 2.1, 2.8), -3.5, 1.0)


def mushroom(x, z, s=1.0):
    cap_ = circle(8).intersection(box(-9, 0, 9, 9))
    return at(unary_union([box(-2.6, -8, 2.6, 1)]), x, z, s), at(cap_, x, z, s), at(unary_union([circle(1.5, -3.6, 3), circle(1.7, 1.2, 5), circle(1.3, 4.4, 2)]), x, z, s)


def _snail():
    b = bumps(24, 3, 12)
    foot, shell, sp = snail_shape()

    def art(k):
        eye = circle(1.1, 17.6, -0.5)
        out = [("green", foot), ("orange", shell), ("white", sp), ("black", eye)]
        return out if k != 2 else [(c, affinity.scale(q, -1, 1, origin=(0, 0))) for c, q in out]
    ms = [i for q in (-1, 1) for x, z, m in ((q * 112, -78, 1.2), (q * 133, -84, 0.85), (q * 150, -76, 1.05)) for i in
          zip(("white", "orange", "white"), mushroom(x, z, m))]
    return Theme("Snails", "Slow snails do fast somersaults; one faces the other way", "white", ("orange", "green"), ("white", "white"), "green", "green", "green", "white",
                 "orange", "green", "orange", "white", "black", ("orange", "green"), font="balsamiq", cap_art=art, gear_art=lambda k: [("white", dots(6, 28.6, 1.6))],
                 apron_top=hills((6, 235, 1.57), base=-50), apron_art=ms,
                 crest_shape=band([c for _, c in b]), crest_art=[("white", unary_union([at(leafy(), x, CREST0 + 12, 0.8) for j, (x, _) in enumerate(b) if j % 2 == (0 if x < 0 else 1)]))])


def car(x, q=1):
    """Body and windows of a little car on the road."""
    body = soft(unary_union([box(-15, 0, 15, 7.5), Polygon([(-9, 7), (-6, 14.5), (6, 14.5), (10, 7)])]), 1.0)
    win = unary_union([Polygon([(-6.6, 8.2), (-4.6, 12.6), (-0.8, 12.6), (-0.8, 8.2)]), Polygon([(0.9, 8.2), (0.9, 12.6), (5, 12.6), (7.2, 8.2)])])
    wheels = unary_union([circle(3.6, u, 0) for u in (-8.5, 8.5)])
    return [affinity.translate(affinity.scale(p, q, 1, origin=(0, 0)), x, -87) for p in (body, win, wheels)]


def _town():
    shapes, arts = [], []
    plan = [(26, 46, 14, 20, "house"), (76, 40, 24, 14, "flat"), (122, 44, 12, 22, "house"), (164, 26, 34, 0, "tower"), (204, 44, 16, 18, "house")]
    for q in (-1, 1):
        for x, w, h, rf, kind in plan:
            x *= q
            if kind == "house":
                shapes.append(house(x, CREST0, w, h, rf))
                arts += [("blue", Polygon([(x - w / 2 + 1, CREST0 + h + 1.2), (x + w / 2 - 1, CREST0 + h + 1.2), (x, CREST0 + h + rf - 2.5)])),
                         ("white", box(x + 4, CREST0 + 4, x + 12, CREST0 + h - 2)), ("black", box(x - 11, CREST0 + 1.6, x - 4, CREST0 + h - 2))]
            elif kind == "flat":
                shapes.append(box(x - w / 2, CREST0, x + w / 2, CREST0 + h))
                arts += [("white", unary_union([box(x + u - 3, CREST0 + v, x + u + 3, CREST0 + v + 6) for u in (-12, 0, 12) for v in (5, 14)]))]
            else:
                shapes.append(unary_union([box(x - w / 2, CREST0, x + w / 2, CREST0 + h), circle(w / 2 + 1, x, CREST0 + h)]))
                arts += [("white", circle(9, x, CREST0 + h)), ("black", unary_union([box(x - 1.1, CREST0 + h - 1, x + 1.1, CREST0 + h + 6.5), box(x - 1, CREST0 + h - 1.1, x + 5, CREST0 + h + 1.1)]))]
    dash = unary_union([box(q * x - 9, -97, q * x + 9, -93.5) for q in (-1, 1) for x in (112, 142)])
    cars = []
    for x, q, c in ((-146, 1, "orange"), (-110, 1, "blue"), (110, -1, "orange"), (146, -1, "blue")):
        b, w, t = car(x, q)
        cars += [(c, b), ("white", w), ("white", t)]
    hub = [("white", ring(23.5, 17.5)), ("white", unary_union([rays(6, 6, 18.5, 0.36), circle(7)])), ("black", circle(3))]
    return Theme("Little town", "Real wheels that turn, above a road with cars", "white", ("blue", "orange"), ("black", "black"), "black", "orange", "blue", "white", "orange", "black",
                 "blue", "white", "black", ("orange", "blue"), font="rubik", cap_art=lambda k: hub if k % 2 == 0 else
                 [("white", ring(23.5, 17.5)), ("orange", unary_union([circle(5.2, 11 * math.cos(a), 11 * math.sin(a)) for a in np.arange(5) * 2 * math.pi / 5])), ("white", circle(4))],
                 gear_art=lambda k: [("white", dots(6, 28.6, 1.6))], apron_top=lambda x: -48.0, apron_art=[("white", dash), *cars],
                 crest_shape=unary_union([box(-XE - 4, CREST0, XE + 4, CREST0 + 5), *(soft(q, 0.8) for q in shapes)]), crest_art=arts)


def _friends():
    ears = {0: [circle(8.5, q * 18, 22) for q in (-1, 1)],                                                           # bear
            1: [soft(Polygon([(q * 8, 23), (q * 24, 14), (q * 22, 36)]), 1.5) for q in (-1, 1)],                         # cat
            2: [soft(affinity.rotate(affinity.scale(circle(6), 1, 1.3), -q * 8).buffer(0), 1) and at(affinity.scale(circle(6.2), 1, 1.25), q * 9, 28, 1, -q * 10) for q in (-1, 1)],   # rabbit
            3: [circle(7, 0, 27), circle(6, -9, 25), circle(6, 9, 25)],                                                  # curls
            4: [soft(Polygon([(0, 24), (q * 14, 34), (q * 14, 22)]), 1.5) for q in (-1, 1)] + [circle(4, 0, 27)],         # bow
            5: [circle(8.5, q * 24, 8) for q in (-1, 1)]}                                                                # monkey
    nose = [("black", affinity.scale(circle(3.4), 1.2, 0.8)), ("black", soft(Polygon([(-3.6, 1.6), (3.6, 1.6), (0, -2.6)]), 0.6)), ("orange", circle(2.6)), None, None, ("orange", affinity.scale(circle(3), 1.5, 0.8))]
    moods = (0, 5, 1, 2, 4, 3)

    def art(k):
        out = [("black", at(face(moods[k], 1.12), 0, 1))]
        if nose[k]:
            out.append((nose[k][0], at(nose[k][1], 0, 0.5)))
        if k in (0, 5):
            out += [("orange" if k else "black", circle(4, q * (24 if k else 18), 8 if k else 22)) for q in (-1, 1)]
        if k == 4:
            out.append(("orange", unary_union([soft(Polygon([(0, 24), (q * 14, 34), (q * 14, 22)]), 1.5) for q in (-1, 1)] + [circle(4, 0, 27)]).buffer(-1.2)))
        if k == 3:
            out.append(("orange", unary_union(ears[3]).difference(circle(20))))
        return out
    b = bumps(22, 2, 12)
    return Theme("Friends", "Bear, cat, rabbit and friends tumble, then all look at you", "blue", ("orange", "orange"), ("white", "white"), "white", "orange", "blue", "blue", "orange", "blue",
                 "orange", "white", "black", ("orange", "blue"), font="balsamiq", lowercase=True,
                 cap_outline=lambda k: soft(unary_union([circle(26), *ears[k]]), 0.8), cap_art=art, gear_art=lambda k: [], apron_top=lambda x: -56 + 7 * abs(math.sin(math.pi * x / 36)),
                 apron_art=[("orange", unary_union([at(heart(), q * x, -74, 12) for q in (-1, 1) for x in (108, 132, 156)]))],
                 crest_shape=band([c for _, c in b]), crest_art=[("white", unary_union([circle(4.5, x, CREST0 + 8) for x, _ in b]))])


THEMES: dict[str, Callable[[], Theme]] = {
    "meadow": _meadow, "ocean": _ocean, "night": _night, "bauhaus": _bauhaus, "ladybird": _ladybird,
    "contrast": _contrast, "sunshine": _sunshine, "snail": _snail, "town": _town, "friends": _friends}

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
    if mood >= 6:                                          # these read as faces upside down too: no smile to become a frown
        m = {6: circle(4.0, 0, -6.5), 7: box(-6, -7.6, 6, -4.8).buffer(-1).buffer(1.2), 8: circle(2.6, 2.5, -6.5),
             9: unary_union([circle(4.4, 0, -6.5).difference(circle(2.2, 0, -6.5)), circle(1.4, 0, -6.5)])}[mood]
        cheeks = unary_union([circle(2.4, q * 12.5, -2.5) for q in (-1, 1)]) if mood in (7, 8) else Polygon()
        return at(unary_union([*eyes, m, cheeks]), 0, 0, s)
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
    """Seen from above, head up: head, wing line and spots in one shape."""
    place = {1: [(0, -3)], 2: [(-8, -2), (8, -2)], 3: [(-9, 3), (9, 3), (0, -11)], 4: [(-9, 4), (9, 4), (-8, -10), (8, -10)],
             5: [(-9.5, 5), (9.5, 5), (-9, -9), (9, -9), (0, -2)], 6: [(-10, 6), (10, 6), (-10.5, -4), (10.5, -4), (-6.5, -14), (6.5, -14)]}[spots]
    head = circle(13, 0, 15.5).difference(circle(22.5, 0, -8.5))
    return at(unary_union([head, box(-0.9, -26, 0.9, 14), *(circle(3.9, x, z) for x, z in place)]), 0, 0, s)


REACH = 34.5                      # no cap may reach farther from its axis: the axes are 72 apart


def triangle(w=52.0):
    """A triangle of constant width: it stays clear of its neighbours and has room inside."""
    c = [(w / math.sqrt(3) * math.sin(a), w / math.sqrt(3) * math.cos(a)) for a in (0, 2.0944, 4.18879)]
    return circle(w, *c[0]).intersection(circle(w, *c[1])).intersection(circle(w, *c[2]))


# ---- themes -------------------------------------------------------------------------------------------
@dataclass
class Theme:
    title: str
    idea: str
    frame: str
    beam: str
    feet: str
    apron: str
    crest: str
    gears: tuple[str, str]
    cap: tuple[str, str]                         # base colour of even and odd caps
    prism: str
    wheel: str
    crank: str
    letter: tuple[str, str, str]                 # paper, ink, edge
    cat: tuple[str, str]                         # caterpillar: body, stripes
    font: str = "nunito"
    style: str = "sticker"
    lowercase: bool = False
    cat_style: str = "feet"
    cat_body: str = "round"                      # "wave": the caterpillar of round 6
    wheel_rim: bool = True                       # a crank-coloured rim on the middle wheel when the colours differ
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
    petals = [at(affinity.scale(circle(7.2), 1, 1.75), 0, 18.6) for _ in range(1)][0]
    outline = unary_union([affinity.rotate(petals, i * 36, (0, 0)) for i in range(10)])
    moods = (0, 5, 1, 3, 4, 2)
    gaps = unary_union([affinity.rotate(LineString([(0, 13.4), (0, 24)]).buffer(0.75), 18 + i * 36, (0, 0)) for i in range(10)])

    pollen = unary_union([circle(1.3, 6.5 * math.cos(a), 6.5 * math.sin(a)) for a in np.arange(8) * math.pi / 4] + [circle(1.6)])

    def art(k):
        if k in (1, 4):
            rot = 35 if k == 1 else -145
            bug = at(ladybird(2 if k == 1 else 5, 0.52), 12, 10, 1, rot)
            body = at(circle(13.6, 0, -1.5), 12, 10, 0.52, rot)
            return [("green", gaps), ("orange", circle(9.5)), ("white", pollen.intersection(circle(9.5))), ("black", body.buffer(1.2)), ("orange", body), ("black", bug)]
        inner = [("white", pollen)]
        return [("green", gaps), ("orange", circle(13.2)), *inner]
    blooms = [(at(flower(8, 2.4, 4.6, 4), q * x, z), circle(2.3, q * x, z)) for q in (-1, 1) for x, z in ((124, -80), (148, -74))]
    return Theme("Meadow", "Daisies tumble on a green hill; two have a ladybird visitor", "white", "green", "green", "green", "green", ("orange", "green"), ("white", "white"),
                 "green", "white", "orange", ("green", "white", "black"), ("green", "white"), posts=(90, 198, 306), cap_outline=lambda k: outline, cap_art=art,
                 apron_top=hills((6, 235, 1.57)), apron_art=[i for p, c in blooms for i in (("white", p), ("orange", c))], crest_shape=band([c for _, c in b]),
                 crest_art=[i for j, (x, _) in enumerate(b) if j % 2 == (0 if x < 0 else 1) for i in (("white", at(flower(8, 2.2, 4.4, 4), x, CREST0 + 10)), ("orange", circle(2.2, x, CREST0 + 10)))])


def big_fish():
    body = affinity.scale(circle(15.5), 1.15, 0.9)
    tail = Polygon([(-13, 0), (-24, 11), (-20.5, 0), (-24, -11)])
    fin = Polygon([(-3, 11), (8, 11), (-6, 20)])
    return at(soft(unary_union([body, tail, fin]), 1.0), 2.5, -1)


def _ocean():
    b = bumps(24, 4, 12)
    foam = unary_union([arc(16.5, 34, 146, 3.4, x, CREST0 - 4) for x, _ in b])

    def art(k):
        f, eye, pupil, smile = big_fish(), circle(4.0, 11, 3.2), circle(2.1, 11.8, 3.2), arc(5.5, 250, 345, 2.0, 11.5, -2.5)
        extra = [("white", arc(8, 62, 118, 2.0, -3, -5))]
        if k == 4:                                           # the odd one: striped, and turned the other way
            extra = [("blue", unary_union([box(x - 1.9, -20, x + 1.9, 20) for x in (-8, -0.5)]).intersection(f.buffer(-1.4)))]
        out = [("orange", f), *extra, ("white", eye), ("black", pupil), ("black", smile)]
        if k == 4:                                           # and one has turned round to look at the others
            out = [(c, affinity.scale(q, -1, 1, origin=(0, 0))) for c, q in out]
        return out
    shells = [("orange", at(soft(star(8.5, 0.5), 1.0), q * x, z, 1, r)) for q in (-1, 1) for x, z, r in ((122, -84, 12), (148, -78, -10))]
    return Theme("Ocean", "Six fish somersault in the blue; one swims the other way", "blue", "white", "blue", "white", "blue", ("orange", "white"), ("white", "white"),
                 "blue", "blue", "orange", ("orange", "white", "black"), ("orange", "blue"), cat_style="serpent", cap_art=art,
                 apron_top=lambda x: -55 + 5 * math.cos(2 * math.pi * x / 78), apron_art=shells, crest_shape=band([c for _, c in b]), crest_art=[("white", foam)])


def cloud_at(x, z, w):
    return at(cloud(w), x, z)


def house(x, base, w, h, roof):
    return unary_union([box(x - w / 2, base, x + w / 2, base + h), Polygon([(x - w / 2 - 2.5, base + h - 0.5), (x + w / 2 + 2.5, base + h - 0.5), (x, base + h + roof)])])


def sleepy(k):
    """Lids, a bigger smile and cheeks, so that it stays a face in any position."""
    shut = [box(q * 8.5 - 4.6, 3.6, q * 8.5 + 4.6, 6.2).buffer(-1.2).buffer(1.2) for q in (-1, 1)]
    mouth = circle(3.4, 0, -6.5)
    if k == 4:
        shut[1] = circle(3.6, 8.5, 5)                        # one of them is not asleep
    return unary_union([*shut, mouth]), unary_union([circle(3.2, q * 14.2, -2.0) for q in (-1, 1)])


def _night():
    clouds = mirrored([cloud_at(x, CREST0 + 7, w) for x, w in ((60, 112), (150, 100), (206, 66))])
    moon = circle(15.5, 60, CREST0 + 21).difference(circle(12.5, 68, CREST0 + 25))
    stars = [("white", at(soft(star(6.4, 0.5), 0.5), x, z, 1, r)) for x, z, r in ((-64, CREST0 + 22, 8), (-42, CREST0 + 11, -10), (-150, CREST0 + 18, 5), (150, CREST0 + 18, -8))]
    homes = [(q * x, w, h, rf) for q in (-1, 1) for x, w, h, rf in ((113, 24, 20, 13), (139, 20, 12, 12), (160, 17, 24, 11))]
    skyline = unary_union([house(x, -82, w, h + 4, rf) for x, w, h, rf in homes])
    lit = unary_union([box(x - 4.2, -80 + h - 12, x + 4.2, -80 + h - 4) for x, w, h, rf in homes])

    def art(k):
        if k not in (1, 4):
            return [("orange" if k % 2 else "white", circle(7.5, 2, 1).difference(circle(6.2, 5.5, 3.5)))]
        f, c = sleepy(k)
        return [("black", at(f, 0, -0.5, 1.08)), ("white", at(c, 0, -0.5, 1.08))]
    return Theme("Night", "Stars roll over a sleeping town; one star sleeps, one is awake", "black", "black", "blue", "blue", "blue", ("white", "orange"), ("orange", "white"),
                 "blue", "white", "orange", ("blue", "white", "black"), ("orange", "white"), cat_style="sleep", posts=(90, 234, 306),
                 cap_outline=lambda k: soft(star(36.5, 0.62), 4.0), cap_art=art, apron_top=lambda x: -80.0, apron_extra=skyline, apron_art=[("orange", lit)],
                 crest_shape=band(clouds), crest_art=[*stars, ("orange", moon)])


def _bauhaus():
    sq = box(-25.2, -25.2, 25.2, 25.2).buffer(-1.5).buffer(1.5)
    sq = sq.intersection(circle(REACH - 0.3))
    caps = [circle(26.5), sq, triangle(51).buffer(0.8)]

    def art(k):
        j, dark, hot = k % 3, "black" if k % 2 == 0 else "white", "orange" if k % 2 else "blue"
        if k == 3:                                           # a face made of a circle, a square and a triangle
            tri_ = Polygon([(4, 2.5), (15, 2.5), (9.5, 12)])
            return [("white", unary_union([box(-14.5, 2.5, -4.5, 12.5), tri_])), ("orange", circle(12, 0, -3).intersection(box(-30, -30, 30, -5)))]
        if j == 0:
            return [(dark, circle(17).intersection(box(-30, -30, 0, 30))), (hot, circle(17).intersection(box(0, -30, 30, 30)))]
        if j == 1:
            return [(dark, box(-16, -16, 16, 16)), (hot, Polygon([(-16, -16), (16, -16), (16, 16)]))]
        t = triangle(32)
        return [(dark, t), (hot, t.intersection(box(0, -40, 40, 40)))]
    crest = box(-XE - 4, CREST0, XE + 4, CREST0 + 7)
    shapes, arts = [], []
    for k, x in enumerate(XS):
        sh = [circle(20, x, CREST0 + 18), box(x - 18, CREST0 + 1, x + 18, CREST0 + 36), at(triangle(40), x, CREST0 + 17)][k % 3]
        shapes += [sh, box(x - 15, CREST0, x + 15, CREST0 + 12)]
        arts.append((("orange", "blue")[k % 2], sh.buffer(-5, quad_segs=24, join_style="mitre")))
    return Theme("Bauhaus", "Circle, square, triangle: every column matches; one circle is a face", "white", "black", "black", "black", "black", ("orange", "blue"), ("white", "black"),
                 "white", "blue", "orange", ("orange", "black", "white"), ("orange", "blue"), font="rubik", style="solid", cat_style="geo", posts=(90, 205, 335),
                 cap_outline=lambda k: caps[k % 3], cap_art=art, apron_top=lambda x: -56.0, cat_body="wave", wheel_rim=False,
                 crest_shape=soft(unary_union([crest, *shapes]).intersection(box(-XE - 4, CREST0, XE + 4, 300)), 0.8).union(crest), crest_art=arts)


def _ladybird():
    b = bumps(26, 3, 10)
    body, head = circle(25.4, 0, -1.5), circle(10.5, 0, 22)
    feel = unary_union([circle(2.2, q * 9.5, 31.0) for q in (-1, 1)] + [LineString([(q * 4.5, 27), (q * 9.5, 31.0)]).buffer(1.4) for q in (-1, 1)])
    outline = unary_union([circle(26), head, feel]).intersection(circle(REACH))
    place = {1: [(0, -2)], 2: [(-11, 0), (11, 0)], 3: [(0, 7), (-11, -9), (11, -9)], 4: [(-12, 5), (12, 5), (-9, -13), (9, -13)],
             5: [(0, 7), (-14, 3), (14, 3), (-9, -13), (9, -13)], 6: [(-10, 8), (10, 8), (-15, -5), (15, -5), (-7, -17), (7, -17)]}

    def art(k):
        wings = body.intersection(circle(24.2, 0, -1.5)).difference(circle(13, 0, 22)).difference(box(-1.0, -40, 1.0, 40))
        holes = unary_union([circle(4.3, x, z) for x, z in place[k + 1]])
        return [("orange", wings.difference(holes)), ("white", unary_union([circle(3.2, q * 5, 23) for q in (-1, 1)])), ("black", unary_union([circle(1.5, q * 4.6, 23.6) for q in (-1, 1)]))]
    leaves = unary_union([at(leaf(22, 10), q * x, z, 1, q * r) for q in (-1, 1) for x, z, r in ((118, -82, 25), (138, -85, -20), (156, -78, 30))])
    return Theme("Ladybirds", "Count the spots: one to six, and again on the caterpillar", "white", "green", "green", "green", "green", ("green", "orange"), ("black", "black"),
                 "green", "white", "orange", ("green", "white", "black"), ("orange", "green"), cat_style="spots", cat_body="wave", wheel_rim=False,
                 posts=(90, 210, 320), cap_outline=lambda k: outline,
                 cap_art=art, apron_top=hills((5, 235, 1.57), base=-54), apron_art=[("white", leaves)], crest_shape=band([c for _, c in b]))


def swirl(hand=1):
    sp = spiral(0.5, 21.0, 2.0, 5.4)
    return sp if hand > 0 else affinity.scale(sp, -1, 1, origin=(0, 0))


def _contrast():
    b = bumps(19.5, 0, 12)
    friends = [1, 9, 1]

    def art(k):
        return [("black", at(face(friends[k // 2], 1.55), 0, 0.5))] if k % 2 == 0 else [("white", swirl(1 if k % 4 == 1 else -1))]
    return Theme("High contrast", "Black, white and one orange spark; faces and hypnotic swirls", "white", "black", "black", "black", "black", ("black", "orange"), ("white", "black"),
                 "white", "white", "orange", ("orange", "black", "white"), ("orange", "white"), cap_art=art, apron_top=lambda x: -56.0, crest_shape=band([c for _, c in b]))


def _sunshine():
    clouds = mirrored([cloud_at(x, CREST0 + 7, w) for x, w in ((46, 88), (128, 100), (200, 72))])
    moods = (1, 9, 1, 3, 1, 8)

    def art(k):
        cheeks = unary_union([circle(3.0, q * 14.5, -3.5) for q in (-1, 1)])
        f = at(sleepy(1)[0], 0, 0, 1.15) if k == 3 else at(face(moods[k], 1.12), 0, 1)
        return [("orange", circle(22.6)), ("black", f), ("white", cheeks)]
    return Theme("Sunshine", "Six suns roll across a blue sky; one of them is still asleep", "blue", "white", "white", "white", "white", ("orange", "white"), ("white", "white"),
                 "blue", "blue", "orange", ("orange", "white", "blue"), ("orange", "blue"), cap_art=art,
                 apron_top=lambda x: -56 + 8 * abs(math.cos(math.pi * x / 50)), crest_shape=band(clouds))


def snail_shape():
    """Facing right: (foot with head and feelers, shell, spiral of the shell)."""
    foot = LineString([(-18, -14.5), (10, -14.5), (15.5, -9), (16.5, 1)]).buffer(4.4, quad_segs=10)
    feelers = unary_union([LineString([(15.5, 3), (12.5, 12)]).buffer(1.6), LineString([(17.5, 3), (19.5, 11)]).buffer(1.6), circle(2.7, 12.2, 12.5), circle(2.7, 19.8, 11.5)])
    shell = circle(14.0, -4.5, 1.5)
    return unary_union([foot, feelers]), shell, at(spiral(1.5, 10.8, 2.1, 2.9), -4.5, 1.5)


def mushroom(x, z, s=1.0):
    cap_ = circle(8).intersection(box(-9, 0, 9, 9))
    return at(box(-2.6, -8, 2.6, 1), x, z, s), at(cap_, x, z, s), at(unary_union([circle(1.6, -3.6, 3), circle(1.8, 1.2, 5), circle(1.3, 4.6, 2.2)]), x, z, s)


def _snail():
    b = bumps(24, 3, 12)
    foot, shell, sp = snail_shape()

    def art(k):
        f, eye = foot, [("white", circle(2.5, 16.6, 0.4)), ("black", circle(1.3, 17.2, 0.4))]
        extra = []
        if k == 3:                                           # asleep: gone into its shell, Z Z
            f, eye = box(-15, -19, 9, -10).buffer(-3).buffer(3), []
            from .wall_art import glyph
            z = glyph("nunito", "Z")
            x0, y0, x1, y1 = z.bounds
            zz = [affinity.translate(affinity.scale(affinity.translate(z, -x0, -y0), 9 / (y1 - y0) * q, 9 / (y1 - y0) * q, origin=(0, 0)), x, y) for q, x, y in ((1.0, 7, 4), (0.8, 13, -6))]
            extra = [("black", unary_union(zz).intersection(circle(19)))]
        out = [("green", f), ("orange", shell), ("white", sp), *eye, *extra]
        out = [(c, at(q, 0.6, 1.0, 1.12)) for c, q in out]
        return out if k % 2 == 0 else [(c, affinity.scale(q, -1, 1, origin=(0, 0))) for c, q in out]     # odd gears turn the other way
    ms = [i for q in (-1, 1) for i in zip(("white", "orange", "white"), mushroom(q * 136, -80, 1.5))]
    return Theme("Snails", "Slow snails do fast somersaults; one sleeps through it all", "white", "green", "green", "green", "green", ("orange", "green"), ("white", "white"),
                 "green", "white", "orange", ("orange", "white", "black"), ("green", "orange"), cap_art=art, apron_top=hills((5, 235, 1.57), base=-54), apron_art=ms,
                 crest_shape=band([c for _, c in b]))


def car(x, q=1, base=-86.0):
    """Body, windows and wheels of a little car."""
    body = soft(unary_union([box(-15, 0, 15, 7.5), Polygon([(-9, 7), (-6, 14.5), (6, 14.5), (10, 7)])]), 1.0)
    win = unary_union([Polygon([(-6.6, 8.2), (-4.6, 12.6), (-0.8, 12.6), (-0.8, 8.2)]), Polygon([(0.9, 8.2), (0.9, 12.6), (5, 12.6), (7.2, 8.2)])])
    wheels = unary_union([circle(3.6, u, 0) for u in (-8.5, 8.5)])
    return [affinity.translate(affinity.scale(p, q, 1, origin=(0, 0)), x, base) for p in (body, win, wheels)]


def car_top(w=11.0, h=20.0):
    """Seen from above, nose up: (body, windows, wheels)."""
    body = box(-w / 2, -h / 2, w / 2, h / 2).buffer(-2.5).buffer(2.5)
    win = unary_union([box(-w / 2 + 1.6, 2.0, w / 2 - 1.6, 5.4), box(-w / 2 + 1.6, -6.0, w / 2 - 1.6, -3.6)])
    wheels = unary_union([box(q * w / 2 - 1.2, z - 2.6, q * w / 2 + 1.2, z + 2.6) for q in (-1, 1) for z in (-6, 6)])
    return body, win, wheels


def _town():
    shapes, arts = [], []
    plan = [(27, 44, 14, 20, "house"), (75, 40, 26, 0, "flat"), (121, 40, 14, 20, "house"), (164, 28, 34, 0, "tower"), (206, 42, 14, 20, "house")]
    for q in (-1, 1):
        for x, w, h, rf, kind in plan:
            x *= q
            if kind == "tower" and q < 0:
                kind, w, h, rf = "house", 34, 22, 16
            if kind == "house":
                shapes.append(house(x, CREST0, w, h, rf))
                arts.append(("blue", Polygon([(x - w / 2 + 1, CREST0 + h + 1.2), (x + w / 2 - 1, CREST0 + h + 1.2), (x, CREST0 + h + rf - 2.5)])))
            elif kind == "flat":
                shapes.append(box(x - w / 2, CREST0, x + w / 2, CREST0 + h))
                arts.append(("white", unary_union([box(x + u - 4, CREST0 + 9, x + u + 4, CREST0 + 18) for u in (-9, 9)])))
            else:
                shapes.append(unary_union([box(x - w / 2, CREST0, x + w / 2, CREST0 + h), circle(w / 2 + 1, x, CREST0 + h)]))
                arts += [("white", circle(10, x, CREST0 + h)), ("black", unary_union([box(x - 1.2, CREST0 + h - 1, x + 1.2, CREST0 + h + 7), box(x - 1, CREST0 + h - 1.2, x + 5.5, CREST0 + h + 1.2)]))]
    dash = unary_union([box(q * x - 9, -95, q * x + 9, -91.5) for q in (-1, 1) for x in (96, 124, 152)])
    moods = (0, 1, 3, 2, 4, 5)

    body, win, wheels = car_top(17, 31)
    wheels = unary_union([box(q * 9.4 - 2.4, z - 4.2, q * 9.4 + 2.4, z + 4.2).buffer(-1).buffer(1) for q in (-1, 1) for z in (-9, 9)])
    lights = unary_union([circle(1.6, q * 5, 14.2) for q in (-1, 1)])
    paint = ("orange", "blue", "black", "orange", "blue", "black")

    def art(k):                                              # one big car seen from above, as if parked on a turntable
        place = lambda q: at(q, 0, 0, 1, -90)
        return [("black", place(wheels)), (paint[k], place(body)), ("white", place(win)), ("white" if paint[k] == "black" else "black", place(lights))]
    return Theme("Little town", "Six little cars spin on turntables above a road", "white", "orange", "white", "black", "orange", ("blue", "orange"), ("white", "white"),
                 "white", "white", "orange", ("blue", "white", "black"), ("orange", "blue"), font="rubik", cap_art=art, apron_top=lambda x: -56.0,
                 apron_art=[("white", dash)], crest_shape=unary_union([box(-XE - 4, CREST0, XE + 4, CREST0 + 5), *(soft(q, 0.8) for q in shapes)]), crest_art=arts)


def _friends():
    def two(p):
        return [p, affinity.scale(p, -1, 1, origin=(0, 0))]
    ears = [two(circle(8.5, 17.5, 18.5)),                                                                          # bear
            two(soft(Polygon([(6, 22), (22, 13), (20.5, 31)]), 3.0)),                                              # cat
            two(circle(8.0, 18, 19)),                                                                                # panda
            two(at(affinity.scale(circle(6.5), 1, 1.75), 25.2, 2, 1, 14)),                                         # dog
            two(soft(Polygon([(10, 24), (24, 10), (25, 24)]), 3.2)),                                               # pig
            two(circle(8.0, 25.5, 3))]                                                                             # monkey
    ears = [unary_union(e).intersection(circle(REACH)) for e in ears]
    moods = (0, 5, 6, 0, 4, 3)

    def art(k):
        inner = ears[k].difference(circle(24.2)).buffer(-1.9)
        mask = {3: ears[k].difference(circle(20.5)).buffer(-0.6)}.get(k, inner)
        out = [("black" if k in (0, 2, 3) else "orange", mask)]
        out.append(("black", at(face(moods[k], 1.12), 0, 2)))
        if k == 4:
            out = [out[0], ("black", unary_union([circle(3.1, q * 8, 8) for q in (-1, 1)])), ("orange", affinity.scale(circle(8.5), 1.25, 0.9)),
                   ("black", unary_union([circle(1.9, q * 3.8, 0) for q in (-1, 1)])), ("black", arc(10, 235, 305, 2.4, 0, -3))]
        nose = {0: affinity.scale(circle(3.6), 1.25, 0.8), 1: soft(Polygon([(-3.8, 3.2), (3.8, 3.2), (0, -1.4)]), 0.6), 2: affinity.scale(circle(3.2), 1.25, 0.8), 3: affinity.scale(circle(4.4), 1.25, 0.85)}.get(k)
        if nose is not None:
            out.append(("orange" if k == 1 else "black", at(nose, 0, 1.5)))
        if k == 5:
            out.insert(1, ("orange", unary_union([affinity.scale(circle(7.5, 0, 0), 1.35, 0.8).buffer(0), circle(6.5, -5.5, -9), circle(6.5, 5.5, -9)]).intersection(circle(20)).buffer(0)))
        if k == 2:                                           # panda: black patches round the eyes
            out.insert(1, ("black", unary_union([at(affinity.scale(circle(6.0), 0.85, 1.25), q * 8.2, 3.5, 1, q * -30) for q in (-1, 1)])))
            out.append(("white", unary_union([circle(2.3, q * 7.4, 5.2) for q in (-1, 1)])))
        if k == 1:
            out.append(("black", unary_union([LineString([(q * 11, 0), (q * 19, 2)]).buffer(0.9) for q in (-1, 1)] + [LineString([(q * 11, -3.5), (q * 19, -4.5)]).buffer(0.9) for q in (-1, 1)])))
        return out
    b = bumps(22, 2, 12)
    paw = unary_union([affinity.scale(circle(4.6), 1.1, 0.9), *(circle(1.9, x, z) for x, z in ((-5.4, 3.6), (-2.0, 6.4), (2.0, 6.4), (5.4, 3.6)))])
    return Theme("Friends", "Bear, cat, panda, dog, pig and monkey tumble, then all look at you", "blue", "blue", "white", "white", "orange", ("orange", "white"), ("white", "white"),
                 "blue", "blue", "orange", ("orange", "white", "black"), ("orange", "blue"), lowercase=True, cap_outline=lambda k: unary_union([circle(26), ears[k]]), cap_art=art,
                 apron_top=lambda x: -55.0, apron_art=[("orange", unary_union([at(paw, q * x, z, 1, q * -15) for q in (-1, 1) for x, z in ((118, -82), (138, -74), (156, -84))]))],
                 crest_shape=band([c for _, c in b]))


# Spool budget: each colour stays about 10% under a 1 kg spool (checked in the tests). The prisms hardly show between the
# letter panels, so they and the feet take whichever colour has room.
WHEEL = {'meadow': 'black', 'ocean': 'black', 'sunshine': 'black', 'snail': 'black', 'town': 'blue', 'friends': 'black', 'contrast': 'white'}
BUDGET = {"meadow": dict(prism="orange"), "ladybird": dict(prism="orange"), "ocean": dict(feet="black", prism="orange"), "bauhaus": dict(prism="blue"),
          "contrast": dict(prism="orange"), "sunshine": dict(prism="orange", feet="blue"), "snail": dict(prism="orange"),
          "town": dict(prism="blue", feet="black"), "friends": dict(prism="orange")}


def _budgeted(name, make):
    def build():
        th = make()
        th.wheel = WHEEL.get(name, th.wheel)
        for k, v in BUDGET.get(name, {}).items():
            setattr(th, k, v)
        return th
    return build


_THEMES = {
    "meadow": _meadow, "ocean": _ocean, "night": _night, "bauhaus": _bauhaus, "ladybird": _ladybird,
    "contrast": _contrast, "sunshine": _sunshine, "snail": _snail, "town": _town, "friends": _friends}
THEMES: dict[str, Callable[[], Theme]] = {k: _budgeted(k, f) for k, f in _THEMES.items()}

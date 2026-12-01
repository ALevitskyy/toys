"""Flat artwork for the gear name wall: letters, high-contrast patterns and the caterpillar. Millimetres, centred."""
from __future__ import annotations

import functools
import io
import math

import numpy as np
from manifold3d import CrossSection, FillRule
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from .. import ROOT

# file, variable-font axes. All are under the SIL Open Font License (assets/fonts/*OFL.txt) and cover Cyrillic.
FONTS = {
    "andika": ("Andika-Bold.ttf", None),
    "nunito": ("nunito.ttf", {"wght": 1000}),
    "comfortaa": ("comfortaa.ttf", {"wght": 700}),
    "rubik": ("rubik.ttf", {"wght": 800}),
    "unbounded": ("unbounded.ttf", {"wght": 800}),
    "balsamiq": ("balsamiq.ttf", None),
    "shantell": ("shantell.ttf", {"wght": 800, "BNCE": 0, "INFM": 0, "SPAC": 0}),
}
W, H = 58.4, 80.0                # printable area of a panel


@functools.lru_cache(maxsize=None)
def _font(name):
    from fontTools.ttLib import TTFont
    f, axes = FONTS[name]
    t = TTFont(ROOT / "assets" / "fonts" / f)
    if axes:
        from fontTools.varLib import instancer
        t = instancer.instantiateVariableFont(t, axes)
        buf = io.BytesIO()
        t.save(buf)
        t = TTFont(io.BytesIO(buf.getvalue()))
    return t


@functools.lru_cache(maxsize=None)
def glyph(name: str, ch: str):
    """Outline of one character in em units (1 = em), overlaps merged."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    f = _font(name)
    gs, upm = f.getGlyphSet(), f["head"].unitsPerEm
    pen = DecomposingRecordingPen(gs)
    gs[f.getBestCmap()[ord(ch)]].draw(pen)
    rings, cur, n = [], [], 10
    for op, a in pen.value:
        if op == "moveTo":
            cur = [a[0]]
        elif op == "lineTo":
            cur.append(a[0])
        elif op == "qCurveTo":
            pts = list(a)
            for i in range(len(pts) - 1):
                c = pts[i]
                e = pts[i + 1] if i == len(pts) - 2 else ((c[0] + pts[i + 1][0]) / 2, (c[1] + pts[i + 1][1]) / 2)
                s = cur[-1]
                cur += [tuple((1 - t)**2 * s[k] + 2 * t * (1 - t) * c[k] + t * t * e[k] for k in (0, 1)) for t in np.linspace(0, 1, n)[1:]]
        elif op == "curveTo":
            s, (c1, c2, e) = cur[-1], a
            cur += [tuple((1 - t)**3 * s[k] + 3 * t * (1 - t)**2 * c1[k] + 3 * t * t * (1 - t) * c2[k] + t**3 * e[k] for k in (0, 1))
                    for t in np.linspace(0, 1, n)[1:]]
        elif op in ("closePath", "endPath"):
            if len(cur) > 2:
                rings.append(cur)
            cur = []
    if not rings:
        return Polygon()
    # variable fonts draw overlapping strokes: only the non-zero winding rule gets those right
    flat = CrossSection([np.array(r, float) for r in rings], FillRule.NonZero).to_polygons()
    shape = Polygon()
    for q in sorted((Polygon(q) for q in flat if len(q) > 2), key=lambda q: -q.area):
        shape = shape.symmetric_difference(q.buffer(0))
    return affinity.scale(shape, 1 / upm, 1 / upm, origin=(0, 0))


@functools.lru_cache(maxsize=None)
def cap_height(name: str) -> float:
    return glyph(name, "H").bounds[3]


def has_glyph(name: str, ch: str) -> bool:
    return ord(ch) in _font(name).getBestCmap()


def heart():
    """A heart one unit wide."""
    t = np.linspace(0, 2 * math.pi, 120, endpoint=False)
    x, y = 16 * np.sin(t)**3, 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
    p = Polygon(np.c_[x, y]).buffer(0)
    x0, y0, x1, y1 = p.bounds
    return affinity.scale(affinity.translate(p, -(x0 + x1) / 2, -(y0 + y1) / 2), 1 / (x1 - x0), 1 / (x1 - x0), origin=(0, 0))


def layout(word: str, font: str, lowercase: bool) -> list:
    """All letters at one common size, on one baseline, so the name reads as a word."""
    word = word[0].upper() + word[1:].lower() if lowercase else word.upper()
    g = [glyph(font, c) for c in word]
    lo, hi = min(0, *(p.bounds[1] for p in g)), max(p.bounds[3] for p in g)
    k = min(58 / (hi - lo), 50 / max(p.bounds[2] - p.bounds[0] for p in g), 54 / cap_height(font))
    out = []
    for p in g:
        x0, _, x1, _ = p.bounds
        out.append(affinity.scale(affinity.translate(p, -(x0 + x1) / 2, -(lo + hi) / 2), k, k, origin=(0, 0)).simplify(0.02))
    return out


def rect(x, y, w, h):
    return box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def pattern(k: int, s: float = 1.0):
    """Six bold patterns that cover a panel; s scales the period."""
    k %= 6
    if k == 0:
        return unary_union([rect(0, y * s, 200, 8 * s) for y in np.arange(-96, 97, 16)])
    if k == 1:
        rings = [Point(0, 0).buffer(r + 4 * s).difference(Point(0, 0).buffer(r - 4 * s)) for r in np.arange(20 * s, 100, 16 * s)]
        return unary_union([Point(0, 0).buffer(8 * s), *rings])
    if k == 2:
        a = 13 * s
        return unary_union([rect(i * a, j * a, a - 0.4, a - 0.4) for i in range(-8, 9) for j in range(-8, 9) if (i + j) % 2 == 0])
    if k == 3:
        rays = [Polygon([(0, 0)] + [(120 * math.cos(math.pi * i / 4 + t), 120 * math.sin(math.pi * i / 4 + t)) for t in (0, .2, .4)])
                for i in range(8)]
        return unary_union(rays).difference(Point(0, 0).buffer(2))
    if k == 4:
        xs = np.arange(-88, 89, 11) * s
        up = [0 if i % 2 else 8 * s for i in range(len(xs))]
        return unary_union([Polygon([(x, z + u) for x, u in zip(xs, up)] + [(x, z + 9 * s + u) for x, u in list(zip(xs, up))[::-1]])
                            for z in np.arange(-99, 99, 18) * s])
    return unary_union([Point(x, y).buffer(5.6 * s) for x in np.arange(-85, 86, 17) * s for y in np.arange(-85, 86, 17) * s])


def caterpillar(k: int, n: int) -> list:
    """(colour role, shape): one segment per panel, so the animal is as long as the name."""
    body = Point(0, 4).buffer(27)
    out = [("ink", Point(s * 11, -31).buffer(5.2)) for s in (-1, 1)]
    if k < n - 1:
        return out + [("ink" if k % 2 else "accent", body), ("white", Point(0, 4).buffer(14).difference(Point(0, 4).buffer(8)))]
    out.append(("accent", body))
    for s in (-1, 1):
        feeler = Polygon([(s * 8, 28), (s * 11, 27), (s * 14.5, 34), (s * 12, 35)]).union(Point(s * 13, 35.5).buffer(3))
        out += [("white", Point(s * 10.5, 10).buffer(8)), ("black", Point(s * 10.5, 9.5).buffer(4)), ("ink", feeler)]
    arc = [math.pi + math.pi * i / 24 for i in range(25)]
    smile = [(13 * math.cos(a), 13 * math.sin(a) - 3) for a in arc] + [(13 * math.cos(a), 6 * math.sin(a) - 3) for a in arc[::-1]]
    return out + [("white", Polygon(smile).buffer(0.6))]


def faces(word: str, font: str, style: str, lowercase: bool, n: int) -> dict[str, list[list]]:
    """Per kind and place: a list of (colour role, polygon). No two polygons of a panel overlap."""
    g = layout(word, font, lowercase)
    first = (n - len(g)) // 2
    res: dict[str, list[list]] = {"pattern": [], "name": [], "caterpillar": []}
    for k in range(n):
        res["pattern"].append([("ink", pattern(k).intersection(rect(0, 0, W - 4, H - 4)))])
        i = k - first
        letter = g[i] if 0 <= i < len(g) else affinity.scale(heart(), 34, 34, origin=(0, 0))
        if style == "solid":
            items = [("ink", letter)]
        elif style == "sticker":
            items = [("accent", letter.buffer(5.1, quad_segs=8).buffer(-1.5, quad_segs=8)), ("ink", letter)]
        else:                                             # the tile's own pattern shows inside its letter
            items = [("ink", letter), ("accent", letter.buffer(-1.8).intersection(pattern(k, 0.5)))]
        res["name"].append(items)
        res["caterpillar"].append(caterpillar(k, n))
    area = box(-W / 2, -H / 2, W / 2, H / 2)
    for rows in res.values():
        for j, items in enumerate(rows):
            flat, above = [], Polygon()
            for c, p in reversed(items):                  # later shapes sit in front
                q = p.intersection(area).difference(above)
                above = above.union(p)
                q = q.buffer(-0.2).buffer(0.2)            # drop slivers the nozzle cannot print
                if not q.is_empty:
                    flat.append((c, q))
            rows[j] = flat[::-1]
    return res

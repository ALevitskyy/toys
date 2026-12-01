"""Flat artwork for the gear name wall: letters, high-contrast patterns and the caterpillar. Millimetres, centred."""
from __future__ import annotations

import functools
import io
import math

import numpy as np
from manifold3d import CrossSection, FillRule
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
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


def digit(n: int, height: float):
    p = glyph("rubik", str(n))
    x0, y0, x1, y1 = p.bounds
    k = height / (y1 - y0)
    return affinity.scale(affinity.translate(p, -(x0 + x1) / 2, -(y0 + y1) / 2), k, k, origin=(0, 0)).simplify(0.02)


def with_bars(p):
    """A capital I needs its bars, or the name starts with a small l."""
    x0, y0, x1, y1 = p.bounds
    t, w = (x1 - x0) * 0.78, (x1 - x0) * 1.15
    if w < 0.12:                                             # thin fonts
        t, w = (x1 - x0), (x1 - x0) * 1.6
    c = (x0 + x1) / 2
    bars = [box(c - w, y, c + w, y + t) for y in (y0, y1 - t)]
    soft = min(t, x1 - x0) * 0.42
    return unary_union([p, *(b.buffer(-soft).buffer(soft) for b in bars)])


def letter(font: str, ch: str):
    p = glyph(font, ch)
    return with_bars(p) if ch in "IІ" and p.bounds[2] - p.bounds[0] < 0.4 * (p.bounds[3] - p.bounds[1]) else p


def layout(word: str, font: str, lowercase: bool) -> list:
    """All letters at one common size, on one baseline, so the name reads as a word."""
    word = word[0].upper() + word[1:].lower() if lowercase else word.upper()
    g = [letter(font, c) for c in word]
    lo, hi = min(0, *(p.bounds[1] for p in g)), max(p.bounds[3] for p in g)
    k = min(58 / (hi - lo), 46 / max(p.bounds[2] - p.bounds[0] for p in g), 54 / cap_height(font))
    out = []
    for p in g:
        x0, _, x1, _ = p.bounds
        out.append(affinity.scale(affinity.translate(p, -(x0 + x1) / 2, -(lo + hi) / 2), k, k, origin=(0, 0)).simplify(0.02))
    return out


def rect(x, y, w, h):
    return box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)


PW, PH = 52.0, 73.0             # the patterned field of a panel


def pattern(k: int, s: float = 1.0):
    """Six bold patterns of whole repeats, with an even margin; s < 1 gives a finer version for filling letters."""
    k %= 6
    if s != 1.0:
        return _fine(k, s)
    if k == 0:
        h = PH / 9
        return unary_union([rect(0, (i - 2) * 2 * h, PW, h) for i in range(5)])
    if k == 1:
        rr = lambda w, h: rect(0, 0, w, h).buffer(-min(w, h) * 0.3).buffer(min(w, h) * 0.3)
        return unary_union([rr(PW, PH).difference(rr(PW - 14, PH - 14)), rr(PW - 28, PH - 28)])
    if k == 2:
        a, b = PW / 4, PH / 6
        return unary_union([rect((i - 1.5) * a, (j - 2.5) * b, a - 0.4, b - 0.4) for i in range(4) for j in range(6) if (i + j) % 2 == 0])
    if k == 3:
        rays = [Polygon([(0, 0)] + [(120 * math.cos(math.pi * (i + t) / 4), 120 * math.sin(math.pi * (i + t) / 4)) for t in (-.25, 0, .25)]) for i in range(8)]
        return unary_union(rays).intersection(rect(0, 0, PW, PH)).difference(Point(0, 0).buffer(3))
    if k == 4:
        xs = np.linspace(-PW / 2, PW / 2, 5)
        up = [0, 9, 0, 9, 0]
        t = (PH - 9) / 7
        return unary_union([Polygon([(x, z + u) for x, u in zip(xs, up)] + [(x, z + t + u) for x, u in list(zip(xs, up))[::-1]])
                            for z in -PH / 2 + np.arange(4) * 2 * t])
    return unary_union([Point(x, y).buffer(6.6) for x in (-19.2, 0, 19.2) for y in (-28.8, -9.6, 9.6, 28.8)])


def _fine(k: int, s: float):
    if k == 0:
        return unary_union([rect(0, y * s, 200, 8 * s) for y in np.arange(-96, 97, 16)])
    if k == 1:
        return unary_union([Point(0, 0).buffer(8 * s), *(Point(0, 0).buffer(r + 4 * s).difference(Point(0, 0).buffer(r - 4 * s)) for r in np.arange(20 * s, 100, 16 * s))])
    if k == 2:
        a = 13 * s
        return unary_union([rect(i * a, j * a, a - 0.4, a - 0.4) for i in range(-8, 9) for j in range(-8, 9) if (i + j) % 2 == 0])
    if k == 3:
        return unary_union([Polygon([(0, 0)] + [(120 * math.cos(math.pi * i / 4 + t), 120 * math.sin(math.pi * i / 4 + t)) for t in (0, .2, .4)]) for i in range(8)])
    if k == 4:
        xs = np.arange(-88, 89, 11) * s
        up = [0 if i % 2 else 8 * s for i in range(len(xs))]
        return unary_union([Polygon([(x, z + u) for x, u in zip(xs, up)] + [(x, z + 9 * s + u) for x, u in list(zip(xs, up))[::-1]]) for z in np.arange(-99, 99, 18) * s])
    return unary_union([Point(x, y).buffer(5.6 * s) for x in np.arange(-85, 86, 17) * s for y in np.arange(-85, 86, 17) * s])


def caterpillar(k: int, n: int, style: str = "feet") -> list:
    """(colour role, shape), one panel each. The body runs off both edges, so the six panels join into one animal."""
    e, mid = 60.0, 3.0 + (2.5 if k % 2 else -2.5)
    first, last = k == 0, k == n - 1
    band = box(-e if not first else 0, -13, e if not last else 0, 17)
    body = Point(0, mid).buffer(28.5 if not first else 24)
    if style == "geo" and not last:
        body = [Point(0, mid).buffer(28), box(-25, mid - 25, 25, mid + 25).buffer(-4).buffer(4),
                Polygon([(-31, mid - 24), (31, mid - 24), (0, mid + 31)]).buffer(-3).buffer(3)][k % 3]
    role = "ink" if k % 2 else "accent"
    ground = [("black", rect(0, -37.5, 2 * e, 3.4))] if style != "fins" else [("ink", unary_union([Point(x, -43).buffer(10) for x in (-29.2, -9.7, 9.7, 29.2)]))]
    out = list(ground)
    if style in ("feet", "sleep", "geo"):
        out += [("black", unary_union([box(x - 4.5, -38, x + 4.5, -14), Point(x, -33).buffer(6.5)])) for x in (-12, 12)]
    elif style == "fins":
        fin = Polygon([(-9, -14), (9, -14), (-4, -34)]).buffer(-1.5).buffer(3)
        out.append(("black", fin))
        if not last:
            out.append(("black", Polygon([(-12, mid + 20), (10, mid + 20), (-14, mid + 37)]).buffer(-1.5).buffer(3)))
    if first:
        out.append((role, Polygon([(-8, 12), (-27, 27), (-25, 8)]).buffer(-1).buffer(2.5)) if style != "fins" else
                   (role, Polygon([(-10, 2), (-29, 24), (-24, 2), (-29, -18)]).buffer(-1).buffer(2)))
    out += [(role, unary_union([body, band]))]
    if not last:
        return out + [("white", Point(0, mid).buffer(13).difference(Point(0, mid).buffer(7.5)))]
    for q in (-1, 1):
        if style == "sleep":
            lash = LineString([(q * 10.5 + 7 * math.cos(t), 8 + 7 * math.sin(t)) for t in np.linspace(math.pi, 2 * math.pi, 24)]).buffer(1.7)
            out.append(("black", lash))
        else:
            out += [("white", Point(q * 10.5, mid + 6).buffer(8)), ("black", Point(q * 9.5, mid + 5.5).buffer(4.2))]
        if style == "fins":
            out.insert(1, ("black", unary_union([Point(q * 13 + 1, 37 - 3 * (q < 0)).buffer(3.4 - 0.8 * (q > 0))])))
        else:
            feeler = LineString([(q * 8, mid + 22), (q * 12, 35)]).buffer(1.8).union(Point(q * 12.5, 35.5).buffer(3.6))
            out.insert(1, ("black", feeler))
    arc = [math.pi + math.pi * i / 24 for i in range(25)]
    smile = [(12 * math.cos(a), 12 * math.sin(a) - 5 + mid) for a in arc] + [(12 * math.cos(a), 5.5 * math.sin(a) - 5 + mid) for a in arc[::-1]]
    return out + [("white", Polygon(smile).buffer(0.6))]


def faces(word: str, font: str, style: str, lowercase: bool, n: int, cat: str = "feet") -> dict[str, list[list]]:
    """Per kind and place: a list of (colour role, polygon). No two polygons of a panel overlap."""
    g = layout(word, font, lowercase)
    first = (n - len(g)) // 2
    res: dict[str, list[list]] = {"pattern": [], "name": [], "caterpillar": []}
    for k in range(n):
        res["pattern"].append([("ink", pattern(k))])
        i = k - first
        glyphs = g[i] if 0 <= i < len(g) else affinity.scale(heart(), 34, 34, origin=(0, 0))
        if style == "solid":
            items = [("ink", glyphs)]
        elif style == "sticker":
            items = [("accent", glyphs.buffer(5.1, quad_segs=8).buffer(-1.5, quad_segs=8)), ("ink", glyphs)]
        else:                                             # the tile's own pattern shows inside its letter
            items = [("ink", glyphs), ("accent", glyphs.buffer(-1.8).intersection(pattern(k, 0.5)))]
        res["name"].append(items)
        res["caterpillar"].append(caterpillar(k, n, cat))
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

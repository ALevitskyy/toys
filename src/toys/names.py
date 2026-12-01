"""One rule for every name printed on a toy."""
from __future__ import annotations

import unicodedata
from functools import lru_cache

import numpy as np
from shapely.affinity import scale

from .geom import FONT, prism, text_sketch, to_polygon

DEFAULT_NAME = "Isabel"
MIN_CAP = 7.0          # mm; below this, engraved strokes get thinner than a 0.4 mm nozzle prints well
EXTRA = " -'’ʼ"


@lru_cache(1)
def _cmap() -> set[int]:
    from fontTools.ttLib import TTFont
    return set(TTFont(FONT).getBestCmap())


def clean_name(v: str, extra: str = EXTRA) -> str:
    """Latin or Cyrillic letters (with accents) that the bundled font can draw."""
    v = unicodedata.normalize("NFC", " ".join(v.split()))
    for c in v:
        if c in extra:
            continue
        script = unicodedata.name(c, "?").split()[0]
        if not c.isalpha() or script not in ("LATIN", "CYRILLIC"):
            raise ValueError(f"{c!r} is not a Latin or Cyrillic letter")
        if ord(c) not in _cmap():
            raise ValueError(f"the font has no glyph for {c!r}")
    return v


def engraving(text: str, cap: float, max_width: float, depth: float, at: np.ndarray):
    """A manifold solid to subtract. `at` maps the text plane (x right, y up, z out of the surface,
    origin on the surface) into the part's print frame. Shrinks to `max_width`, never below MIN_CAP."""
    poly = to_polygon(text_sketch(text, cap))
    x0, _, x1, _ = poly.bounds
    k = min(1.0, max_width / (x1 - x0))
    if cap * k < MIN_CAP:
        raise ValueError(f"'{text}' is too long to engrave legibly here; "
                         f"about {int(len(text) * k * cap / MIN_CAP)} letters fit")
    poly = scale(poly, k, k, origin=(0, 0)).simplify(0.01)
    tool = prism(poly, depth + 3, edge=0).translate((0, 0, -depth))
    for d, grow in ((0.2, 0.4), (0.4, 0.2)):              # ease the rim of every stroke
        tool += prism(poly.buffer(grow), d + 3, edge=0).translate((0, 0, -d))
    return tool.transform(at[:3])

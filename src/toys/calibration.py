"""Clearance calibration print: one bar with sockets from 0.10 to 0.60 mm per side, and a plug to try in each.

Print both, find the tightest socket the plug enters by hand (that is your 'snug') and the first where it moves
freely ('loose'), then use those numbers as clearance / joint_clearance / play. For adults only: the plug is
small enough to be a choking hazard and is never part of a toy.
"""
from __future__ import annotations

import numpy as np
from shapely.geometry import box

from . import OUT
from .geom import from_manifold, prism, text_sketch, to_polygon


STEPS = np.round(np.arange(0.10, 0.601, 0.05), 2)


def make() -> str:
    d = OUT / "calibration"
    d.mkdir(parents=True, exist_ok=True)
    pitch, n = 20.0, len(STEPS)
    bar = prism(box(0, 0, pitch * n + 4, 30), 10, edge=0.6)
    for i, c in enumerate(STEPS):
        cx = 2 + pitch * (i + 0.5)
        bar -= prism(box(cx - 6 - c, 12 - c, cx + 6 + c, 24 + c), 20, edge=0).translate((0, 0, 2))
        t = to_polygon(text_sketch(f"{int(round(c * 100))}", 5))
        x0, y0, x1, y1 = t.bounds
        bar -= prism(t, 5, edge=0).translate((cx - (x0 + x1) / 2, 6 - (y0 + y1) / 2, 9.2))
    plug = prism(box(-6, -6, 6, 6), 24, edge=0.6)
    from_manifold(bar).export(d / "sockets.stl")
    from_manifold(plug).export(d / "plug.stl")
    return f"{d} (sockets labelled in hundredths of a millimetre; adults only)"

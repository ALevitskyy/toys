"""Shape sorter whose pieces each fit exactly one hole."""
from __future__ import annotations

from math import sqrt

import numpy as np
from build123d import Align, Circle, Plane, Pos, Rectangle, RectangleRounded, RegularPolygon, extrude, fillet
from pydantic import Field, field_validator

from ..geom import soften, xform
from ..names import DEFAULT_NAME, clean_name, engraving
from ..models import StrictParams, Assembly, FitMatrix, Part, Step

ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)


class Params(StrictParams):
    name: str = Field(DEFAULT_NAME, max_length=24, description="Name engraved on the front; may be empty")
    circle: float = Field(52, ge=48, le=56, description="Cylinder diameter (mm)")
    square: float = Field(45, ge=40, le=50, description="Square side (mm)")
    triangle: float = Field(62, ge=56, le=68, description="Triangle side (mm)")
    length: float = Field(62, ge=40, le=70, description="Piece length (mm)")
    play: float = Field(1.0, ge=0.6, le=2.0, description="Gap around each piece in its hole (mm)")
    clearance: float = Field(0.3, ge=0.15, le=0.6, description="Lid fit gap per side (mm)")
    wall: float = Field(4, ge=3, le=6)
    box_colour: str = "#e8dcc4"
    lid_colour: str = "#588b8b"
    piece_colours: tuple[str, str, str] = ("#c8553d", "#f7c548", "#3d5a80")

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        return clean_name(v)


def _triangle(side):
    return RegularPolygon(side / sqrt(3), 3, rotation=90)


class ShapeSorter:
    id = "shape-sorter"
    title = "Shape sorter"
    min_age_months = 12
    Params = Params

    def build(self, p: Params) -> Assembly:
        g = p.play
        tri_hole = p.triangle + 2 * sqrt(3) * g          # offset each side by g
        widths = [p.circle + 2 * g, p.square + 2 * g, tri_hole]
        gap = 12.0
        inner_w = sum(widths) + gap * 4
        tri_h = tri_hole * sqrt(3) / 2
        inner_d = max(widths[0], widths[1], tri_h) + 24
        outer_w, outer_d = inner_w + 2 * p.wall, inner_d + 2 * p.wall
        height = p.length + 22
        xs, x = [], -inner_w / 2 + gap
        for w in widths:
            xs.append(x + w / 2)
            x += w + gap
        box = extrude(RectangleRounded(outer_w, outer_d, 8), height)
        box -= Pos(0, 0, p.wall) * extrude(RectangleRounded(inner_w, inner_d, 4), height)
        box = soften(box, 1.2)
        cuts = []
        if p.name:
            cuts = [engraving(p.name, 26, outer_w - 40, 1.0, xform(0, -outer_d / 2, height / 2, rx=90))]
        lip_w, lip_d = inner_w - 2 * p.clearance, inner_d - 2 * p.clearance
        lid = extrude(RectangleRounded(outer_w, outer_d, 8), 5)
        cutouts = [Circle(widths[0] / 2), Rectangle(widths[1], widths[1]), _triangle(tri_hole)]
        # Each hole is centred on its bounding box so it stays clear of the lip.
        dy = [0, 0, -tri_h / 6]
        for hx, hy, h in zip(xs, dy, cutouts):           # the lid prints face down: y flips when placed
            lid -= Pos(hx, hy, -1) * extrude(h, 20)
        lid = soften(lid, 1.2)
        lid += Pos(0, 0, 3.9) * soften(extrude(RectangleRounded(lip_w, lip_d, 4), 7)
                                         - extrude(RectangleRounded(lip_w - 8, lip_d - 8, 2), 7), 1.0)
        tri = _triangle(p.triangle)
        shapes = [Circle(p.circle / 2), RectangleRounded(p.square, p.square, 3), fillet(tri.vertices(), 3)]
        names = ["cylinder", "cube", "prism"]
        parts = [Part("box", box, p.box_colour, cuts=cuts),
                 Part("lid", lid, p.lid_colour, xform(z=height + 5.1, rx=180))]
        steps = [Step("box", [], "Put the box on a flat surface."),
                 Step("lid", [(0, 0, 90)], "Set the lid on top.", held=1.5)]
        for n, s, hx, hy, c in zip(names, shapes, xs, dy, p.piece_colours):
            solid = soften(extrude(s, p.length), 1.5)
            # rx=180 for the lid flips y, so the triangle piece is turned to match its hole.
            parts.append(Part(n, solid, c, xform(hx, -hy, p.wall + 0.2, rz=180 if n == "prism" else 0)))
            steps.append(Step(n, [(0, 0, height + 60)], f"Drop the {n} through its own hole."))
        a = np.linspace(0, 2 * np.pi, 48, endpoint=False)
        circ = np.c_[np.cos(a), np.sin(a)] * (widths[0] / 2) / np.cos(np.pi / 48)   # outer polygon: conservative
        sq = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * widths[1] / 2
        tri_poly = np.array([[-tri_hole / 2, -tri_h / 3], [tri_hole / 2, -tri_h / 3], [0, 2 * tri_h / 3]])
        return Assembly("shape-sorter", parts, steps, self.min_age_months,
                        fit=FitMatrix(names, [circ, sq, tri_poly]))

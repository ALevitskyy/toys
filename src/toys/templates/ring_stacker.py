"""Rings that differ only in outer diameter, on a one-piece base and post."""
from __future__ import annotations

from build123d import (Align, Axis, Circle, Cone, Cylinder, GeomType, Pos, chamfer, extrude, fillet)
from pydantic import Field, field_validator, model_validator

from ..geom import rounded_plate, xform
from ..names import DEFAULT_NAME, clean_name, engraving
from ..models import StrictParams, Assembly, Part, Series, Step

ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)
PALETTE = ["#c8553d", "#f28f3b", "#f7c548", "#588b8b", "#3d5a80", "#6d597a"]


class Params(StrictParams):
    name: str = Field(DEFAULT_NAME, max_length=24, description="Name engraved on the base; may be empty")
    rings: int = Field(4, ge=3, le=6)
    smallest: float = Field(76, ge=70, le=100, description="Outer diameter of the smallest ring (mm)")
    step: float = Field(12, ge=6, le=20, description="Diameter difference between rings (mm)")
    height: float = Field(22, ge=16, le=30, description="Ring thickness (mm)")
    post: float = Field(36, ge=32, le=40, description="Post diameter (mm)")
    play: float = Field(4, ge=2, le=8, description="Gap between ring and post, each side (mm)")
    base_colour: str = "#e8dcc4"

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        return clean_name(v)

    @model_validator(mode="after")
    def _sane(self):
        if self.smallest - (self.post + 2 * self.play) < 20:
            raise ValueError("smallest ring would have a wall under 10 mm; enlarge it or shrink the post")
        if self.smallest + self.step * (self.rings - 1) + 50 > 250:
            raise ValueError("base would not fit a 256 mm bed; use fewer rings or a smaller step")
        return self


class RingStacker:
    id = "ring-stacker"
    title = "Graded ring stacker"
    min_age_months = 6
    Params = Params

    def build(self, p: Params) -> Assembly:
        largest = p.smallest + p.step * (p.rings - 1)
        w, d, base_h = largest + 12, largest + 38, 14
        oy = -d / 2 + 30 + largest / 2 + 2          # post sits back; name strip in front
        stack = p.rings * (p.height + 0.2)
        post_h = stack + 4
        flare = Cone(p.post / 2 + 3.5, p.post / 2, 7, align=ALIGN)   # strengthens the weak layer joint
        post = Cylinder(p.post / 2, post_h, align=ALIGN)
        post = fillet(post.edges().group_by(Axis.Z)[-1], 6)           # blunt top, no point to fall on
        base = rounded_plate(w, d, base_h, 14, 2)
        base += Pos(0, oy, base_h - 0.01) * post
        base += Pos(0, oy, base_h - 0.01) * flare
        cuts = []
        if p.name:
            cuts = [engraving(p.name, 14, w - 24, 1.0, xform(0, -d / 2 + 16, base_h))]
        parts = [Part("base", base, p.base_colour, cuts=cuts)]
        steps = [Step("base", [], "Put the base on a flat surface.")]
        items = []
        hole = p.post + 2 * p.play
        for i in range(p.rings):
            od = largest - i * p.step
            ring = extrude(Circle(od / 2), p.height)
            ring = fillet(ring.edges().group_by(Axis.Z)[-1], 5)
            ring = chamfer(ring.edges().group_by(Axis.Z)[0], 3)
            ring -= Pos(0, 0, -1) * Cylinder(hole / 2, p.height + 2, align=ALIGN)
            rim = [e for e in ring.edges() if e.geom_type == GeomType.CIRCLE
                   and abs(e.radius - hole / 2) < 1e-3]
            ring = chamfer(rim, 2)
            pid = f"ring_{i + 1}"
            parts.append(Part(pid, ring, PALETTE[i % len(PALETTE)],
                              xform(0, oy, base_h + 0.1 + i * (p.height + 0.1))))
            steps.append(Step(pid, [(0, 0, post_h + 40)], f"Add ring {i + 1}, next largest.", held=p.play + 1))
            items.append({"outer_diameter": od, "hole": hole, "height": p.height})
        return Assembly("ring-stacker", parts, steps, self.min_age_months,
                        series=Series(items, "outer_diameter", 6.0))

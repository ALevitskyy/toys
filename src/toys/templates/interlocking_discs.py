"""Two slotted discs that slide together at right angles; for hand-to-hand transfer."""
from __future__ import annotations

from pydantic import Field, field_validator
from shapely.geometry import Point, box

from ..geom import from_manifold, prism, xform
from ..names import clean_name, engraving
from ..models import StrictParams, Assembly, Part, Step


class Params(StrictParams):
    diameter: float = Field(76, ge=68, le=110, description="Disc diameter (mm)")
    thickness: float = Field(14, ge=13.2, le=20, description="Disc thickness (mm)")
    clearance: float = Field(0.25, ge=0.1, le=0.6, description="Gap per side in the slot (mm)")
    initial: str = Field("", max_length=1, description="Optional letter engraved on each disc")
    colour_a: str = "#e4572e"
    colour_b: str = "#2e86ab"

    @field_validator("initial")
    @classmethod
    def _initial(cls, v):
        return clean_name(v, extra="")


class InterlockingDiscs:
    id = "interlocking-discs"
    title = "Interlocking discs"
    min_age_months = 6
    Params = Params

    def build(self, p: Params) -> Assembly:
        slot = p.thickness + 2 * p.clearance      # >= 13 mm, so no 5-13 mm finger-trap gap
        # The slot runs from the rim to just past the centre, so the discs never bottom out on each other.
        shape = Point(0, 0).buffer(p.diameter / 2, quad_segs=48).difference(
            box(-p.clearance, -slot / 2, p.diameter, slot / 2))
        shape = shape.buffer(-2.5, quad_segs=12).buffer(2.5, quad_segs=12)      # round the mouth of the slot
        disc = from_manifold(prism(shape, p.thickness, edge=1.2))
        cuts = []
        if p.initial:
            cuts = [engraving(p.initial, 16, 22, 0.8, xform(-p.diameter / 4 - 1, 0, p.thickness))]
        t = p.thickness / 2
        # A lies flat, slot toward +x. B stands in the x-z plane, slot toward -x.
        parts = [
            Part("disc_a", None, p.colour_a, xform(z=-t), cuts=cuts, mesh_override=disc, source="mesh"),
            Part("disc_b", None, p.colour_b, xform(rx=90) @ xform(rz=180) @ xform(z=-t), cuts=cuts, mesh_override=disc, source="mesh"),
        ]
        steps = [Step("disc_a", [], "Start with the first disc."),
                 Step("disc_b", [(p.diameter * 1.6, 0, 0)], "Slide the second disc in, slot to slot.", held=1.5)]
        return Assembly("interlocking-discs", parts, steps, self.min_age_months,
                        notes=["Friction fit only: the discs may separate. Each disc alone is certified."])

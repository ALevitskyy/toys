"""Object permanence box: post a ball through the lid, it rolls out into the tray."""
from __future__ import annotations

from math import cos, radians, sin, tan

from build123d import (Align, Box, Cylinder, Plane, Polygon, Polyline, Pos, RectangleRounded, Sphere, chamfer,
                       extrude, make_face)
from pydantic import Field, field_validator, model_validator

from ..geom import soften, xform
from ..names import DEFAULT_NAME, clean_name, engraving
from ..models import StrictParams, Assembly, Part, Step

ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)
SLOPE = 12.0


class Params(StrictParams):
    name: str = Field(DEFAULT_NAME, max_length=24, description="Name engraved on the back wall; may be empty")
    ball: float = Field(54, ge=48, le=64, description="Ball diameter (mm); must stay above 44.4")
    hole_play: float = Field(5, ge=3, le=10, description="Extra radius of the hole in the lid (mm)")
    wall: float = Field(4, ge=3, le=6)
    tray: float = Field(110, ge=90, le=130, description="Tray length (mm)")
    clearance: float = Field(0.3, ge=0.15, le=0.6, description="Lid fit gap per side (mm)")
    body_colour: str = "#d9b382"
    lid_colour: str = "#3d5a80"
    ball_colour: str = "#c8553d"

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        return clean_name(v)

    @model_validator(mode="after")
    def _sane(self):
        if self.ball + 2 * self.hole_play + 2 * self.wall + 22 + self.tray > 250:
            raise ValueError("box is too long for a 256 mm bed; shorten the tray or the ball")
        return self


class PermanenceBox:
    id = "permanence-box"
    title = "Object permanence box"
    min_age_months = 8
    Params = Params

    def build(self, p: Params) -> Assembly:
        w = p.wall
        hole_r = p.ball / 2 + p.hole_play
        inner = 2 * hole_r + 22                    # leaves 11 mm of lid around the hole
        outer = inner + 2 * w
        opening = p.ball + 10
        ramp_back = 8 + inner * tan(radians(SLOPE))
        height = ramp_back + p.ball + 44
        # Box occupies y in [0, outer]; tray occupies y in [-tray, 0].
        box = Pos(0, outer / 2, 0) * extrude(RectangleRounded(outer, outer, 5), height)
        tray_h = 24
        tray = Pos(0, -p.tray / 2 + 5, 0) * extrude(RectangleRounded(outer, p.tray + 10, 5), tray_h)
        body = soften(box + tray, 1.0)
        # Inside of the box: everything above the sloping floor.
        front, back = w, outer - w
        prof = make_face(Polyline((front, 8), (back, ramp_back), (back, height + 1), (front, height + 1), close=True))
        body -= Pos(-inner / 2, 0, 0) * extrude(Plane.YZ * prof, inner, dir=(1, 0, 0))
        # Doorway with a 45-degree gable, so it prints without support.
        gable = Polygon((-opening / 2, 0), (opening / 2, 0), (opening / 2, p.ball + 2),
                        (0, p.ball + 2 + opening / 2), (-opening / 2, p.ball + 2), align=None)
        body -= Pos(0, w + 0.5, 8 - w * tan(radians(SLOPE))) * extrude(Plane.XZ * gable, w + 1.5)
        # Tray cavity: floor continues the fall toward the front, then levels.
        floor0 = 8 - w * tan(radians(SLOPE))
        tprof = make_face(Polyline((-p.tray + w, 3.2), (-10, 3.2), (0.5, floor0), (0.5, 80), (-p.tray + w, 80), close=True))
        cav = Pos(-inner / 2, 0, 0) * extrude(Plane.YZ * tprof, inner, dir=(1, 0, 0))
        keep_wall = Box(outer + 2, w + 2, 200, align=(Align.CENTER, Align.MIN, Align.MIN))
        body -= cav - keep_wall
        door = Pos(0, 1.2, floor0) * Box(opening, 2.6, p.ball, align=(Align.CENTER, Align.CENTER, Align.MIN))
        body -= door
        try:                                          # ease the doorway
            rim = [e for e in body.edges() if all(abs((e @ t).Y - y) < 1e-4 and abs((e @ t).X) <= opening / 2 + 1e-4
                                                  and (e @ t).Z > floor0 + 1 for t in (0, 0.5, 1) for y in [0.0])
                   and e.length > 5]
            eased = chamfer(rim, 1.0)
            body = eased if eased.is_valid and len(eased.solids()) == 1 else body
        except Exception:                             # OCC may refuse; SF4 then reports the edge
            pass
        cuts = []
        if p.name:
            cuts = [engraving(p.name, 18, outer - 18, 1.0, xform(0, outer, height * 0.55, rx=90, rz=180))]
        # Lid: plate plus a locating lip; printed upside down.
        lip = inner - 2 * p.clearance
        lid = extrude(RectangleRounded(outer, outer, 5), 5) - Pos(0, 0, -1) * Cylinder(hole_r, 30, align=ALIGN)
        lid = soften(lid, 1.0)
        ring = soften(extrude(RectangleRounded(lip, lip, 3), 8) - extrude(RectangleRounded(lip - 8, lip - 8, 2), 8), 1.0)
        lid += Pos(0, 0, 3.9) * ring
        ball = Sphere(p.ball / 2)
        flat = p.ball / 2 - 0.35                     # a small flat so the ball sticks to the bed
        ball = Pos(0, 0, flat) * ball
        ball -= Pos(0, 0, 0) * Box(p.ball, p.ball, 20, align=(Align.CENTER, Align.CENTER, Align.MAX))
        # Ball path, traced backwards from rest in the tray to above the hole.
        r = p.ball / 2
        rest = (0, -p.tray * 0.5, 3.2 + r + 0.6)
        c, s = cos(radians(SLOPE)), sin(radians(SLOPE))
        yc = outer / 2
        z_ramp = 8 + (yc - w) * tan(radians(SLOPE)) + (r + 1.2) / c     # centre height above the ramp
        y_in = -2.0
        z_in = floor0 + (y_in) * tan(radians(SLOPE)) + (r + 1.2) / c + 1.0
        path = [(0, 0, z_in - rest[2]), (0, y_in - rest[1], 0), (0, yc - y_in, z_ramp - z_in + 0.5),
                (0, 0, height + 60)]
        parts = [
            Part("body", body, p.body_colour, cuts=cuts),
            Part("lid", lid, p.lid_colour, xform(0, outer / 2, height + 5.1, rx=180)),
            Part("ball", ball, p.ball_colour, xform(*rest) @ xform(z=-flat), is_ball=True, supports_ok=True),
        ]
        steps = [Step("body", [], "Stand the box on its base."),
                 Step("lid", [(0, 0, 90)], "Press the lid on, hole upward.", held=1.5),
                 Step("ball", path, "Drop the ball in. It rolls out into the tray.")]
        return Assembly("permanence-box", parts, steps, self.min_age_months,
                        notes=["The ball needs removable supports. Sand the support side smooth."])

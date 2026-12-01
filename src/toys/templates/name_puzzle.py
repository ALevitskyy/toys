"""Letters in a board. Long names are split into boards joined by dovetails."""
from __future__ import annotations

from pydantic import Field, field_validator
from shapely.affinity import translate
from shapely.geometry import Polygon, box

from ..geom import from_manifold, prism, text_sketch, to_polygon, xform
from ..names import DEFAULT_NAME, clean_name
from ..models import StrictParams, Assembly, Part, Step

PALETTE = ["#c8553d", "#3d5a80", "#f7c548", "#588b8b", "#6d597a", "#f28f3b"]


class Params(StrictParams):
    name: str = Field(DEFAULT_NAME, min_length=1, max_length=12, description="Latin or Cyrillic letters")
    letter_height: float = Field(64, ge=60, le=90, description="Cap height (mm)")
    thickness: float = Field(14, ge=10, le=20, description="Letter thickness (mm)")
    board: float = Field(12, ge=10, le=18, description="Board thickness (mm)")
    pocket: float = Field(7, ge=4, le=9, description="Pocket depth (mm)")
    clearance: float = Field(0.4, ge=0.2, le=1.0, description="Gap around each letter (mm)")
    joint_clearance: float = Field(0.2, ge=0.1, le=0.4, description="Dovetail gap (mm)")
    max_board: float = Field(240, ge=150, le=250, description="Longest board segment (mm)")
    board_colour: str = "#e8dcc4"

    @field_validator("name")
    @classmethod
    def _letters(cls, v):
        v = clean_name(v, extra="").upper()
        if not v:
            raise ValueError("the name is empty")
        clean_name(v, extra="")          # upper-casing can change letters; check again
        if len(v) > 12:
            raise ValueError("at most 12 letters")
        return v


def letter_outline(ch: str, height: float):
    """(glyph, footprint, backed). Glyphs in several pieces (Й, Ї, Ё, Ä) get a backing plate so that
    the printed letter is ONE piece; the loose dots would otherwise be choking hazards."""
    glyph = to_polygon(text_sketch(ch, height)).simplify(0.01)
    if glyph.geom_type == "Polygon":
        return glyph, glyph, False
    return glyph, glyph.convex_hull, True


def dovetail() -> Polygon:
    """Dovetail pointing to +x from x=0; widens away from the edge, so boards cannot pull apart."""
    return Polygon([(-1, -10), (14, -16), (14, 16), (-1, 10)])


class NamePuzzle:
    id = "name-puzzle"
    title = "Name puzzle"
    min_age_months = 18
    Params = Params

    def build(self, p: Params) -> Assembly:
        gap, margin = 10.0, 12.0
        items = [(ch, *letter_outline(ch, p.letter_height)) for ch in p.name]
        tab, left = 14.0, 24.0                  # the tab must stay clear of the next board's first pocket
        segs, cur, used = [], [], 2 * margin
        for it in items:                        # greedy split; 14 mm is reserved for the tab
            w = it[2].bounds[2] - it[2].bounds[0] + gap
            if cur and used + w > p.max_board - tab:
                segs.append(cur)
                cur, used = [], left + margin
            cur.append(it)
            used += w
        segs.append(cur)
        depth = max(it[2].bounds[3] - it[2].bounds[1] for it in items) + 2 * margin
        parts, steps, letters = [], [], []
        x0 = 0.0
        for si, seg in enumerate(segs):
            start = left if si else margin
            width = sum(i[2].bounds[2] - i[2].bounds[0] for i in seg) + gap * (len(seg) - 1) + start + margin
            outline = box(6, -depth / 2 + 6, width - 6, depth / 2 - 6).buffer(6)
            if si + 1 < len(segs):
                outline = outline.union(translate(dovetail(), width))
            if si > 0:
                outline = outline.difference(
                    translate(dovetail(), -p.joint_clearance).buffer(p.joint_clearance, join_style="mitre"))
            outline = outline.buffer(-1.2).buffer(1.2)        # rounds outer corners only, so gaps never shrink
            board = prism(outline, p.board)
            x = start
            for ch, glyph, foot, backed in seg:
                b = foot.bounds
                lx, ly = x - b[0], -(b[1] + b[3]) / 2
                hole = translate(foot, lx, ly).buffer(p.clearance, join_style="mitre", mitre_limit=3)
                board -= prism(hole, p.board, edge=0).translate((0, 0, p.board - p.pocket))
                for d in (0.2, 0.4, 0.6):                     # ease the pocket's rim
                    board -= prism(hole.buffer(0.8 - d), 4, edge=0).translate((0, 0, p.board - d))
                letters.append((ch, glyph, foot, backed, x0 + lx, ly))
                x += b[2] - b[0] + gap
            mesh = from_manifold(board)
            parts.append(Part(f"board_{si + 1}", None, p.board_colour, xform(x0), mesh_override=mesh, source="mesh"))
            steps.append(Step(f"board_{si + 1}", [] if si == 0 else [(0, 0, 60)],
                              "Lay the first board flat." if si == 0 else "Lower the next board onto the dovetail.", held=2.0))
            x0 += width + p.joint_clearance
        for i, (ch, glyph, foot, backed, lx, ly) in enumerate(letters):
            glyph = glyph.buffer(-0.8).buffer(0.8).intersection(glyph)       # round the outer corners
            m = prism(glyph, p.thickness)
            if backed:
                m = prism(foot, p.pocket - 0.6, edge=0.4) + m
            pid = f"letter_{i + 1}_{ch}"
            parts.append(Part(pid, None, PALETTE[i % len(PALETTE)], xform(lx, ly, p.board - p.pocket + 0.1),
                              mesh_override=from_manifold(m), source="mesh"))
            steps.append(Step(pid, [(0, 0, 50)], f"Fit the letter {ch}.", held=2.5))
        return Assembly("name-puzzle", parts, steps, self.min_age_months)

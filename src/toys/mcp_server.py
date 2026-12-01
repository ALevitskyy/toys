"""MCP server: lets an LLM (for example Claude Code) design toys. It can propose; it cannot change limits or checks."""
from __future__ import annotations

import contextlib
import json
import sys

from mcp.server.mcpserver import Image, MCPServer

from . import OUT, pipeline, roundtrip, sandbox
from .cli import summary
from .templates import TEMPLATES

GUIDE = """You design 3D-printable toys. Work like this:
1. Prefer a template (list_templates, build_from_template). Use build_from_code only if none fits.
2. Read every failure, change the design, and try again; at most 6 rounds. Limits and checks are fixed.
3. Look at the pictures (render) and compare them with the request.
4. When everything passes, call finish. If it will not pass, say so and show what fails. Never call a toy "safe":
   report what was proven, computed, and not checked, and pass on the physical tests.
Ask for the child's age if unknown: under 3 years nothing may come off that fits the small-parts cylinder."""

CODE_GUIDE = """build_from_code expects Python defining build() -> Toy. build123d, manifold3d, shapely and numpy are available.
Part(id, shape, colour="#rrggbb", pose=dict(x,y,z,rx,ry,rz), is_ball=False, supports_ok=False)
  shape is in PRINT orientation, resting on z=0; pose (degrees, then millimetres) moves it to its assembled place.
Step(part, removal=[(dx,dy,dz), ...], hint="...", held=None)
  one per part in assembly order. removal is the path OUT of the final pose; the first part needs none.
  held = largest allowed sideways travel once in place (mm), for lids and joints.
Toy(name, parts, steps, age_months, notes=[])
Rules of thumb: walls >= 2.4 mm, gaps >= 0.2 mm between parts (0.1 mm vertically), loose parts clearly larger than
32 x 32 x 58 mm in some direction, overhangs <= 45 degrees, one connected solid per part, balls >= 48 mm."""

mcp = MCPServer("toys", instructions=GUIDE)


@contextlib.contextmanager
def quiet():
    """stdout belongs to the protocol; native libraries must not write to it."""
    with contextlib.redirect_stdout(sys.stderr):
        yield


def _result(b: pipeline.Build) -> dict:
    return {"toy": b.slug, "verdict": b.report.verdict, "summary": summary(b),
            "problems": [r.model_dump(exclude_none=True) for r in b.report.results if r.status != "pass"],
            "not_checked": b.report.not_checked, "folder": str(b.dir)}


@mcp.tool()
def list_templates() -> list[dict]:
    """Templates with their purpose and youngest age."""
    return [{"id": t.id, "title": t.title, "from_months": t.min_age_months} for t in TEMPLATES.values()]


@mcp.tool()
def describe_template(template: str) -> dict:
    """Parameters of a template: defaults, ranges, meaning."""
    return TEMPLATES[template].Params.model_json_schema()


@mcp.tool()
def build_from_template(template: str, params: dict, toy: str | None = None) -> dict:
    """Build and check a toy. `toy` names the output folder."""
    with quiet():
        try:
            return _result(pipeline.build(template, params, toy))
        except ValueError as e:
            return {"verdict": "refused", "reason": str(e)}


@mcp.tool()
def code_guide() -> str:
    """How to write a free-form design for build_from_code."""
    return CODE_GUIDE


@mcp.tool()
def build_from_code(code: str, toy: str) -> dict:
    """Run a free-form design in the sandbox and check the result."""
    with quiet():
        try:
            a = sandbox.run(code)
            b = pipeline.build("free-form", {}, toy, assembly=a)
        except (sandbox.SandboxError, ValueError) as e:
            return {"verdict": "refused", "reason": str(e)}
        roundtrip.write_assembly(a, b.dir / "assembly.json")
        (b.dir / "design.py").write_text(code, encoding="utf8")
        return _result(b)


@mcp.tool()
def run_checks(toy: str) -> dict:
    """Check a saved toy again, including any frozen Blender edits."""
    with quiet():
        b = roundtrip.load(toy)
        pipeline.save_report(b)
        return _result(b)


@mcp.tool()
def measure(toy: str) -> list[dict]:
    """Size, volume and pose of every part."""
    with quiet():
        b = roundtrip.load(toy)
        return [{"part": p.id, "size_mm": p.mesh.extents.round(2).tolist(), "volume_mm3": round(float(p.mesh.volume), 1),
                 "pose": p.pose.round(3).tolist(), "colour": p.colour} for p in b.assembly.parts]


@mcp.tool()
def render(toy: str) -> list[Image]:
    """Pictures of the finished and the exploded toy."""
    with quiet():
        b = roundtrip.load(toy)
        pipeline.write(b)
        pipeline.render(b, full=False, res=(800, 450))
    return [Image(path=str(b.dir / f)) for f in ("finished.png", "exploded.png")]


@mcp.tool()
def section_view(toy: str, part: str, z: float) -> Image:
    """Cross-section of one part at height z (print orientation)."""
    import io

    from PIL import Image as PIm
    from PIL import ImageDraw

    from .geom import manifold
    with quiet():
        p = roundtrip.load(toy).assembly.part(part)
        polys = manifold(p.mesh).slice(float(z)).to_polygons()
        lo, hi = p.mesh.bounds[:, :2]
        k = 700 / max(hi - lo)
        img = PIm.new("RGB", (760, 760), "white")
        d = ImageDraw.Draw(img)
        for q in polys:
            pts = [(30 + (x - lo[0]) * k, 730 - (y - lo[1]) * k) for x, y in q]
            d.line(pts + pts[:1], fill="#c8553d", width=3)
        buf = io.BytesIO()
        img.save(buf, "PNG")
    return Image(data=buf.getvalue(), format="png")


@mcp.tool()
def import_blender_edit(toy: str) -> list:
    """What the user changed in Blender, with before/after pictures. To re-create reshaped parts, change the
    parameters or code and call match_edit; only a match within 0.3 mm counts as faithful."""
    with quiet():
        d, b = roundtrip.import_edit(toy, "llm")
    out: list = [json.dumps({"edit": d.__dict__, "checks_on_edited_mesh": summary(b)}, ensure_ascii=False)]
    for when in ("before", "after"):
        for f in ("iso.png", "front.png"):
            p = b.dir / "edit" / when / f
            if p.exists():
                out.append(Image(path=str(p)))
    return out


@mcp.tool()
def match_edit(edited_toy: str, candidate_toy: str) -> dict:
    """Does a re-created toy reproduce the user's Blender edit?"""
    with quiet():
        return roundtrip.matches(edited_toy, roundtrip.load(candidate_toy).assembly)


@mcp.tool()
def finish(toy: str) -> dict:
    """Lean proofs, slicing for the printer, assembly video and instructions. Takes a minute or two."""
    with quiet():
        b = roundtrip.load(toy)
        if b.report.verdict != "pass":
            return {**_result(b), "note": "not finished: the checks must pass first"}
        pipeline.write(b)
        pipeline.prove(b)
        pipeline.slice_(b)
        pipeline.render(b)
        return {**_result(b), "files": sorted(p.name for p in b.dir.iterdir() if p.is_file()),
                "physical_tests": b.report.physical_tests}


def main():
    OUT.mkdir(exist_ok=True)
    mcp.run()


if __name__ == "__main__":
    main()

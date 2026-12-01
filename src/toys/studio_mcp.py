"""Tools the design agent has inside a studio session. Run as: python -m toys.studio_mcp <session> <folder>."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
from mcp.server.mcpserver import Image, MCPServer

from .mcp_server import CODE_GUIDE, quiet
from .studio import Session

mcp = MCPServer("studio")
S: Session = None                       # set in main()
MAX_PREVIEWS = 12                       # per agent turn; rendering takes a while


def _params(template: str, params: dict):
    from .templates import TEMPLATES
    if template not in TEMPLATES:
        raise ValueError(f"unknown template; choose from {', '.join(TEMPLATES)}")
    t = TEMPLATES[template]
    return t, t.Params(**params)


@mcp.tool()
def templates() -> list[dict]:
    """Parametric toys and their parameters (defaults, limits, meaning)."""
    from .templates import TEMPLATES
    return [{"id": t.id, "title": t.title, "from_months": t.min_age_months,
             "parameters": t.Params.model_json_schema()["properties"]} for t in TEMPLATES.values()]


@mcp.tool()
def workshop() -> dict:
    """The user's printer and filament spools."""
    from .spec import workshop as w
    return w()


@mcp.tool()
def preferences() -> list[dict]:
    """Everything noted or answered so far in this session."""
    return [e for e in S.events() if e["kind"] in ("preference", "answer") or (e["who"] == "user" and e["kind"] == "message")]


@mcp.tool()
def note_preference(text: str, source: str, strength: str) -> str:
    """Record a preference. source: 'stated' or 'inferred'. strength: 'must', 'strong' or 'weak'."""
    S.note(text, source, strength)
    return "noted"


def _preview(a, label: str, video: bool) -> list:
    from . import preview as pv
    work = S.dir / "work"
    shutil.rmtree(work, ignore_errors=True)
    stills, us = {"view": {"u": 0.0}}, None
    if a.mechanism:
        n = a.mechanism.steps
        stills = {"view": {"u": float(n)}, "mid": {"u": n / 2 - 0.5}}
        us = [0.0] * 12 + list(np.linspace(0, n, 16 * n + 1)) + [float(n)] * 24 if video else None
    with quiet():
        made = pv.render(a, work, stills, us, res=(1100, 620))
    names = [S.put(f, f"{label}-{f.stem}") for f in made]
    out = [json.dumps({"media": names, "note": "use these names in ask() or show()"})]
    out += [Image(path=str(S.media / n)) for n in names if n.endswith(".png")][:1]
    shutil.rmtree(work, ignore_errors=True)
    return out


@mcp.tool()
def preview(template: str, params: dict, label: str, video: bool = False) -> list:
    """Build a template with these parameters and render pictures (and a video, for toys that move). Returns media names.
    Not checked yet: use check() before recommending that anyone print it."""
    try:
        t, p = _params(template, params)
        with quiet():
            a = t.build(p)
        S.add("agent", "design", label=label, template=template, params=p.model_dump())
        return _preview(a, label, video)
    except ValueError as e:
        return [f"refused: {e}"]


@mcp.tool()
def code_guide() -> str:
    """How to write a free-form design for preview_code."""
    return CODE_GUIDE


@mcp.tool()
def preview_code(code: str, label: str) -> list:
    """Render a free-form design. The code runs in an isolated sandbox."""
    from . import sandbox
    try:
        with quiet():
            a = sandbox.run(code)
        S.add("agent", "design", label=label, template="free-form", params={"code": code})
        return _preview(a, label, False)
    except (sandbox.SandboxError, ValueError) as e:
        return [f"refused: {e}"]


@mcp.tool()
def compare(media: list[str], labels: list[str], title: str, columns: int = 2) -> str:
    """Put several pictures on one labelled sheet. Returns its media name."""
    from .preview import sheet
    S._exists(media)
    f = sheet([(lab, S.media / m) for lab, m in zip(labels, media, strict=True)], S.dir / "sheet.png", columns, title)
    name = S.put(f, title)
    f.unlink()
    return name


@mcp.tool()
def show(media: list[str], caption: str) -> str:
    """Put pictures or videos in front of the user."""
    S.show(media, caption)
    return "shown"


@mcp.tool()
def ask(question: str, options: list[dict], recommended: str = "", why: str = "", multi: bool = False) -> str:
    """Ask one question. options: [{label, description, media?}]. The answer arrives in your next turn, so stop after asking."""
    try:
        S.ask(question, options, recommended or None, why, multi)
        return "asked"
    except (ValueError, KeyError, TypeError) as e:
        return f"refused: {e}"


@mcp.tool()
def check(template: str, params: dict, label: str) -> dict:
    """Run every check on a template design: printability, safety, assembly, motion, filament. Takes minutes."""
    from . import pipeline
    from .cli import summary
    try:
        t, p = _params(template, params)
        with quiet():
            b = pipeline.build(template, p.model_dump(), f"studio-{S.id}-{label}")
        return {"verdict": b.report.verdict, "summary": summary(b), "folder": str(b.dir), "not_checked": b.report.not_checked,
                "problems": [r.model_dump(exclude_none=True) for r in b.report.results if r.status != "pass"][:30]}
    except ValueError as e:
        return {"verdict": "refused", "reason": str(e)}


def main():
    global S
    S = Session(sys.argv[1], Path(sys.argv[2]))
    mcp.run()


if __name__ == "__main__":
    main()

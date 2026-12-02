"""What the critic sees: standard pictures of a design, and facts it can trust."""
from __future__ import annotations

import html
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh

from . import ROOT, economy, gallery, mechanism, preview, spec
from .models import Assembly

GRAMS_PER_HOUR = 37.0            # measured on sliced walls; replaced by the slicer's figure once a version is fully built


def facts(a: Assembly, source: str = "") -> dict:
    est = {p.id: economy.estimate(p) for p in a.parts}
    use: dict[str, float] = {}
    for p in a.parts:
        use[spec.NAMES.get(p.colour, p.colour)] = use.get(spec.NAMES.get(p.colour, p.colour), 0) + est[p.id]["grams"]
    ink = sorted({spec.NAMES.get(c, c) for p in a.parts for c, _ in p.inlay})
    grams = sum(e["grams"] for e in est.values())
    kinds: dict[str, int] = {}
    for p in a.parts:
        kinds[p.id.rstrip("0123456789").rstrip("_")] = kinds.get(p.id.rstrip("0123456789").rstrip("_"), 0) + 1
    lo = np.min([p.placed.bounds[0] for p in a.parts], axis=0)
    hi = np.max([p.placed.bounds[1] for p in a.parts], axis=0)
    out = {"verdict": "not checked", "size_mm": [round(float(x)) for x in hi - lo], "parts": len(a.parts), "parts_by_kind": kinds,
           "grams": round(grams), "hours": round(grams / GRAMS_PER_HOUR), "estimated": "grams by a shell model, hours from grams",
           "grams_by_colour": {k: round(v) for k, v in use.items()}, "colours": sorted(set(use) | set(ink)),
           "two_colour_parts": sum(bool(p.inlay) for p in a.parts), "supports_needed": [p.id for p in a.parts if p.supports_ok],
           "assembly_steps": [f"{s.part}: {s.hint}" for s in a.steps], "notes": a.notes, "source": source}
    ang, way, _, h, _ = mechanism.support_angle(a.parts)
    out["balance"] = f"tips after {ang:.0f} degrees (weakest: {way}); centre of mass {h:.0f} mm high"
    if a.mechanism:
        out["floor_clearance_mm"] = {q: round(float(z - mechanism.radius(a.part(q), x, z) - lo[2]), 1) for q, x, z, _ in a.mechanism.spins}
    return out


def pictures(a: Assembly, d: Path, video: bool = True) -> list[Path]:
    n = float(a.mechanism.steps) if a.mechanism else 0.0
    stills = {"1-start": {"u": 0.0}, "2-middle": {"u": 2.5}, "3-name": {"u": n}, "4-third-scene": {"u": 2 * n},
              "5-front": {"u": n, "azim": -90, "elev": 3}, "6-side-low": {"u": n, "azim": -140, "elev": 8}, "7-back": {"u": n, "azim": 62, "elev": 18},
              "8-above": {"u": n, "azim": -100, "elev": 48},
              "9-closeup": {"u": 2.5, "azim": -112, "elev": 14, "focus": [p.id for p in a.parts if p.id in ("crank", "gear_2", "gear_3", "gear_4", "cap_3", "cap_4", "foot_middle")]}}
    if a.mechanism and any(p.id == "crank" for p in a.parts):      # the moment the user worried about: the crank at its lowest
        c = a.part("crank").placed
        low = min(np.arange(0, 1, 1 / 36), key=lambda u: trimesh.transform_points(c.vertices, a.mechanism.poses(float(u))["crank"])[:, 2].min())
        stills["a-crank-down"] = {"u": float(low), "azim": -125, "elev": 5, "focus": [p.id for p in a.parts if p.id in ("crank", "foot_middle", "cap_3", "cap_4")]}
    us = None
    if video and a.mechanism:
        us = [0.0] * 16 + [k / 20 for k in range(1, int(n) * 20 + 1)] + [n] * 30 + [n + k / 10 for k in range(1, int(n) * 10 + 1)] + [2 * n] * 30
    return preview.render(a, d, stills, us, res=(1280, 760), samples=24)


def add(project: str, iteration: int, design: str, template: str, params: dict, label: str, video: bool = True) -> Path:
    from .templates import TEMPLATES
    t = TEMPLATES[template]
    p = t.Params(**params)
    a = t.build(p)
    brief = gallery.HOME / project / "brief.md"
    d = gallery.save(project, iteration, design, template, p.model_dump(), label, facts(a, t.__module__.replace(".", "/")),
                     brief.read_text(encoding="utf8") if brief.exists() else "")
    pictures(a, d, video)
    full_check(next(v for v in gallery.versions(project) if v["dir"] == d))           # a variant is a new machine: never save it unchecked
    preview.sheet([(f.stem, f) for f in sorted(d.glob("[1-9a]-*.png"))], d / "sheet.png", 3, f"{design}, iteration {iteration}", 640)
    return d


def full_check(v: dict) -> dict:
    """Run every check on a saved version and note the outcome in its facts."""
    from . import checks
    from .templates import TEMPLATES
    t = TEMPLATES[v["template"]]
    p = t.Params(**v["params"])
    rep, _ = checks.run(t.build(p), v["template"], v["params"])
    f = v["dir"] / "facts.json"
    fx = json.loads(f.read_text(encoding="utf8"))
    fx["verdict"] = rep.verdict
    fx["checks"] = {s: sum(r.status == s for r in rep.results) for s in ("pass", "warn", "fail", "unknown")}
    fx["check_problems"] = [f"{r.status} {r.check} {r.subject}: {r.explanation}" for r in rep.results if r.status != "pass" and r.check not in ("MO4", "EC2")][:40]
    f.write_text(json.dumps(fx, indent=1, ensure_ascii=False), encoding="utf8")
    return fx


def build_old(v: dict) -> Path:
    """Build a version with the code it was made with, in a git worktree, so that later changes cannot alter it."""
    sha = v["commit"].split("+")[0]
    out = ROOT / "out" / f"{v['project']}-i{v['iteration']:02d}-{v['design']}"
    tree = ROOT / ".tools" / "versions" / sha
    if not tree.exists():
        subprocess.run(["git", "worktree", "add", "--detach", str(tree), sha], cwd=ROOT, check=True, capture_output=True)
    code = ("import json,sys; from toys import pipeline; from pathlib import Path; a=json.load(sys.stdin); "
            "b=pipeline.build(a['t'],a['p'],a['s'],out_root=Path(a['o'])); print(b.report.verdict); "
            "pipeline.slice_(b); pipeline.prove(b); pipeline.render(b)")
    env = {**os.environ, "PYTHONPATH": str(tree / "src")}
    r = subprocess.run([sys.executable, "-c", code], input=json.dumps({"t": v["template"], "p": v["params"], "s": out.name, "o": str(out.parent)}),
                       text=True, encoding="utf8", env=env, cwd=tree)
    if r.returncode:
        raise RuntimeError("the build failed; see the output above")
    return out


def page(project: str | None = None) -> Path:
    """One static page with every version, newest iteration first. No scripts, no network."""
    E = html.escape
    out = []
    by: dict[int, list] = {}
    for v in gallery.versions(project):
        by.setdefault(v["iteration"], []).append(v)
    names = sorted({v["design"] for v in gallery.versions(project)})
    its = sorted(by)
    cell = {(v["design"], v["iteration"]): v for v in gallery.versions(project)}
    head = "".join(f"<th>{i}</th>" for i in its)
    rows = "".join(f"<tr><th>{E(n)}</th>" + "".join(f"<td>{cell[(n, i)]['score'] if (n, i) in cell and cell[(n, i)]['score'] is not None else ''}</td>" for i in its) + "</tr>" for n in names)
    out.append(f"<h2>Critic's score by iteration</h2><div class=scroll><table><tr><th>design</th>{head}</tr>{rows}</table></div>"
               "<p><small>Two critics each round, each judging five designs; differences under about 0.4 are within their disagreement.</small></p>")
    for it in sorted(by, reverse=True):
        out.append(f"<h2>Iteration {it}</h2><div class=grid>")
        for v in sorted(by[it], key=lambda v: -(v["score"] or 0)):
            rel = v["dir"].relative_to(gallery.HOME).as_posix()
            c = v["critiques"][-1] if v["critiques"] else None
            vid = (f"<video src='{rel}/running.mp4' poster='{rel}/3-name.png' controls muted loop preload=none></video>" if (v["dir"] / "running.mp4").exists()
                   else f"<img src='{rel}/3-name.png' alt=''>")
            crit = (f"<p><b>{v['score']}</b> of 10. {E(c['first_impression'])}</p><p><small>Still to gain, says the critic: {v['remaining_gain']}. "
                    f"{E(c['best_next_step'])}</small></p>") if c else "<p><small>not rated</small></p>"
            f = v["facts"]
            out.append(f"<article>{vid}<h3>{E(v['design'])}</h3><p>{E(v['label'])}</p>{crit}<p><small>checks: {E(v['verdict'])} &middot; {f.get('grams', '?')} g &middot; "
                       f"about {f.get('hours', '?')} h &middot; {E(', '.join(f.get('colours', [])))} &middot; <a href='{rel}/sheet.png'>all pictures</a></small></p>"
                       f"<code>/gallery pick {E(gallery.ref(v))}</code></article>")
        out.append("</div>")
    css = ("body{font:16px/1.5 system-ui,sans-serif;margin:24px;background:#f6f4ee;color:#23282f}.grid{display:grid;gap:20px;"
           "grid-template-columns:repeat(auto-fill,minmax(420px,1fr))}article{background:#fff;border:1px solid #d9d4c8;border-radius:10px;padding:14px}"
           "video,img{width:100%;border-radius:8px}h3{margin:8px 0 0}p{margin:4px 0}small{color:#5f656e}code{font-size:13px;background:#eef1f4;padding:3px 6px;border-radius:5px}"
           "table{border-collapse:collapse}td,th{padding:4px 10px;border-bottom:1px solid #d9d4c8;text-align:right}th:first-child{text-align:left}.scroll{overflow-x:auto}"
           "@media(prefers-color-scheme:dark){body{background:#1b1e23;color:#ebe8e0}article{background:#262a31;border-color:#3f454e}small{color:#a3a9b3}code{background:#1b1e23}}")
    f = gallery.HOME / "index.html"
    f.write_text(f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Toy gallery</title><style>{css}</style>"
                 f"<h1>Toy gallery</h1><p>Play a video, then tell Claude <code>/gallery pick ...</code> with the line under the design you like.</p>{''.join(out)}</html>", encoding="utf8")
    return f

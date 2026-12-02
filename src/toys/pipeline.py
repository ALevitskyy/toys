"""From parameters to a checked bundle on disk."""
from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import OUT, blender, checks, economy, lean, slicer, spec, video
from .geom import mesh_hash
from .models import Assembly, Report, seg_json
from .templates import TEMPLATES


@dataclass
class Build:
    slug: str
    dir: Path
    template: str
    title: str
    params: dict
    assembly: Assembly
    report: Report
    certs: dict


def safe_slug(s: str) -> str:
    s = re.sub(r"[^\w-]+", "-", s, flags=re.UNICODE).strip("-_").lower()
    if not s or s in (".", ".."):
        raise ValueError("empty or invalid name for the output folder")
    return s[:60]


def build(template: str, params: dict, slug: str | None = None, assembly: Assembly | None = None,
          out_root: Path = OUT) -> Build:
    """Build and check. Writes meshes, STEP, 3MF, parameters and the report."""
    if assembly is None:
        if template not in TEMPLATES:
            raise ValueError(f"unknown template {template!r}; choose from {', '.join(TEMPLATES)}")
        t = TEMPLATES[template]
        p = t.Params(**params)
        params, title, assembly = p.model_dump(), t.title, t.build(p)
    else:
        title = assembly.name.replace("-", " ").title()
    name = str(params.get("name") or params.get("initial") or "")
    slug = safe_slug(slug or f"{template}-{name}")
    report, certs = checks.run(assembly, template, params)
    d = out_root / slug
    b = Build(slug, d, template, title, params, assembly, report, certs)
    write(b)
    return b


def write(b: Build) -> None:
    for sub in ("stl", "step"):
        shutil.rmtree(b.dir / sub, ignore_errors=True)
        (b.dir / sub).mkdir(parents=True)
    for p in b.assembly.parts:
        p.mesh.export(b.dir / "stl" / f"{p.id}.stl")
        if p.solid is not None:
            from build123d import export_step
            export_step(p.solid, str(b.dir / "step" / f"{p.id}.step"))
    (b.dir / "params.json").write_text(json.dumps({"template": b.template, "params": b.params}, indent=2, ensure_ascii=False),
                                       encoding="utf8")
    if all(p.mesh.is_watertight for p in b.assembly.parts):
        export_3mf(b.assembly, b.dir / "toy.3mf")
    save_report(b)


def save_report(b: Build) -> None:
    (b.dir / "report.json").write_text(b.report.model_dump_json(indent=2), encoding="utf8")
    (b.dir / "report.md").write_text(report_markdown(b), encoding="utf8")


def report_markdown(b: Build) -> str:
    r = b.report
    count = {lv: sum(x.level == lv and x.status == "pass" for x in r.results) for lv in "PCSHT"}
    out = [f"# {b.title}: {r.verdict.upper()}", "",
           f"From {b.assembly.age_months} months. Proven {count['P']}, computed {count['C']}, simulated {count['S']}, "
           f"heuristic {count['H']}, physically tested {count['T']}.", "",
           "| Status | Level | Check | Subject | Result |", "|---|---|---|---|---|"]
    rank = {"fail": 0, "unknown": 1, "warn": 2, "pass": 3}
    for x in sorted(r.results, key=lambda x: (rank[x.status], "PCSHT".index(x.level), x.check)):
        hint = f" *{x.suggestion}*" if x.suggestion and x.status != "pass" else ""
        out.append(f"| {x.status} | {x.level} | {x.check} | {x.subject} | {x.explanation}{hint} |")
    out += ["", "## Not checked", ""] + [f"- {t}" for t in r.not_checked + b.assembly.notes]
    out += ["", "## Physical tests before use", ""] + [f"- [ ] {t}" for t in r.physical_tests]
    out += ["", f"Assembly `{r.assembly_hash[:16]}`, profile `{r.profile_hash[:16]}`. Changing either voids this report."]
    return "\n".join(out) + "\n"


def export_3mf(a: Assembly, path: Path) -> None:
    """Coloured multi-object 3MF with every part in print orientation, laid out in a row."""
    import lib3mf
    from lib3mf import get_wrapper
    w = get_wrapper()
    m = w.CreateModel()
    g = m.AddBaseMaterialGroup()
    x = 0.0
    for p in a.parts:
        o = m.AddMeshObject()
        o.SetName(p.id)
        vs, fs = [], []
        for v in p.mesh.vertices:
            q = lib3mf.Position()
            q.Coordinates[:] = [float(c) for c in v]
            vs.append(q)
        for f in p.mesh.faces:
            t = lib3mf.Triangle()
            t.Indices[:] = [int(i) for i in f]
            fs.append(t)
        o.SetGeometry(vs, fs)
        rgb = [int(p.colour[i:i + 2], 16) for i in (1, 3, 5)]
        o.SetObjectLevelProperty(g.GetResourceID(), g.AddMaterial(p.id, w.RGBAToColor(*rgb, 255)))
        t = w.GetIdentityTransform()
        lo, hi = p.mesh.bounds
        t.Fields[3][0], t.Fields[3][1], t.Fields[3][2] = x - lo[0], -lo[1], -lo[2]
        x += hi[0] - lo[0] + 8
        m.AddBuildItem(o, t)
    m.QueryWriter("3mf").WriteToFile(str(path))


def scene(b: Build) -> dict:
    return {"toy": b.slug, "template": b.template, "params": b.params,
            "parts": [{"id": p.id, "stl": str(b.dir / "stl" / f"{p.id}.stl"), "colour": p.colour,
                       "pose": np.asarray(p.pose).tolist(), "hash": mesh_hash(p.mesh)} for p in b.assembly.parts],
            "steps": [{"part": s.part, "removal": [seg_json(r) for r in s.removal], "hint": s.hint}
                      for s in b.assembly.steps]}


def prove(b: Build, with_motion: bool = True) -> Build:
    if lean.available():
        lean.upgrade(b.report, b.assembly, b.certs, b.dir / "lean", with_motion)
        if b.assembly.mechanism:
            f = b.dir / "print" / "plan.json"
            plan = {"jobs": json.loads(f.read_text(encoding="utf8"))} if f.exists() else None
            got = spec.prove(b.assembly, b.dir / "lean", plan, spec.workshop()["spools"])
            _replace(b, "SP", [r for r in got if r.check.startswith("SP")])
            _merge(b, [r for r in got if not r.check.startswith("SP")])
        save_report(b)
    return b


def _merge(b: Build, res: list) -> None:
    """Lean's word on a check replaces the computed result with the same check and subject."""
    keys = {(r.check, r.subject) for r in res}
    b.report.results = [r for r in b.report.results if (r.check, r.subject) not in keys] + res
    if any(r.status in ("fail", "unknown") for r in res):
        b.report.verdict = "fail"


def _replace(b: Build, prefix: str, res: list) -> None:
    b.report.results = [r for r in b.report.results if not r.check.startswith(prefix)] + res
    if any(r.status in ("fail", "unknown") for r in res):
        b.report.verdict = "fail"


def slice_(b: Build) -> dict:
    if not slicer.available():
        return {}
    if any(p.inlay for p in b.assembly.parts):
        stats = spec.slice_all(b.assembly, b.dir / "print", spec.workshop()["printer"]["filament_profile"])
        res = spec.plan_results(stats, spec.workshop()["spools"])
    else:
        res, stats = slicer.check(b.assembly, b.dir / "stl", b.dir / "print")
    _replace(b, "PR8", [r for r in res if r.check == "PR8"])
    _replace(b, "EC", [r for r in res if r.check != "PR8"] + economy.check(b.assembly)[0])
    (b.dir / "print" / "summary.json").write_text(json.dumps(stats, indent=2), encoding="utf8")
    save_report(b)
    return stats


def render(b: Build, full: bool = True, res=(960, 540)) -> None:
    if blender.available():
        video.render(b.assembly, scene(b), b.dir, full, res)
        if full:
            video.instructions(b.assembly, b.report, b.title, b.dir)


def everything(template: str, params: dict, slug: str | None = None) -> Build:
    b = build(template, params, slug)
    if b.report.verdict == "pass":
        slice_(b)                # first: the Lean budget specification uses the sliced weights
        prove(b)
        render(b)
    return b

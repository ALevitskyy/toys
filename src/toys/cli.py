"""Command line. `toys --help` lists commands."""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import subprocess
import sys
from pathlib import Path

from . import OUT


def summary(b) -> str:
    r = b.report
    lv = {k: sum(x.level == k and x.status == "pass" for x in r.results) for k in "PCSH"}
    out = [f"{b.slug}: {r.verdict.upper()}  (proven {lv['P']}, computed {lv['C']}, simulated {lv['S']}, heuristic {lv['H']})"]
    for x in r.results:
        if x.status != "pass":
            out.append(f"  {x.status:7s} {x.check:5s} {x.subject}: {x.explanation}" + (f" -> {x.suggestion}" if x.suggestion else ""))
    return "\n".join(out)


def cmd_list(_):
    from .templates import TEMPLATES
    for t in TEMPLATES.values():
        print(f"{t.id:20s} {t.title} (from {t.min_age_months} months)")
        for k, f in t.Params.model_fields.items():
            lim = {type(m).__name__.lower(): next(iter(dataclasses.asdict(m).values())) if dataclasses.is_dataclass(m) else m
                   for m in f.metadata}
            print(f"    {k:18s} {f.default!r:12}  {f.description or ''} {lim or ''}")


def _params(pairs):
    out = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        try:
            out[k] = json.loads(v)
        except ValueError:
            out[k] = v
    return out


def cmd_new(a):
    from . import pipeline
    params = _params(a.set)
    if a.name is not None:
        from .templates import TEMPLATES
        key = "name" if a.template not in TEMPLATES or "name" in TEMPLATES[a.template].Params.model_fields else "initial"
        params[key] = a.name if key == "name" else a.name[:1]
    b = pipeline.build(a.template, params, a.slug)
    if b.report.verdict == "pass" and not a.quick:
        pipeline.prove(b)
        pipeline.slice_(b)
        pipeline.render(b)
    print(summary(b))
    print(f"files: {b.dir}")
    return 0 if b.report.verdict == "pass" else 1


def cmd_all(a):
    from .templates import TEMPLATES
    code = 0
    for t in TEMPLATES:
        a.template, a.slug, a.set, a.quick = t, None, [], False
        code |= cmd_new(a)
    return code


def cmd_check(a):
    from . import pipeline, roundtrip
    b = roundtrip.load(a.slug)
    if not a.quick:
        pipeline.prove(b)
        pipeline.slice_(b)
    pipeline.save_report(b)
    print(summary(b))
    return 0 if b.report.verdict == "pass" else 1


def cmd_design(a):
    from . import pipeline, roundtrip, sandbox
    try:
        asm = sandbox.run(Path(a.file).read_text(encoding="utf8"))
    except sandbox.SandboxError as e:
        print(e)
        return 1
    b = pipeline.build("free-form", {}, a.slug or asm.name, assembly=asm)
    roundtrip.write_assembly(asm, b.dir / "assembly.json")
    (b.dir / "design.py").write_text(Path(a.file).read_text(encoding="utf8"), encoding="utf8")
    if b.report.verdict == "pass" and not a.quick:
        pipeline.prove(b)
        pipeline.slice_(b)
        pipeline.render(b)
    print(summary(b))
    return 0 if b.report.verdict == "pass" else 1


def cmd_import(a):
    from . import roundtrip
    d, b = roundtrip.import_edit(a.slug, a.mode)
    print(json.dumps(dataclasses.asdict(d), indent=2, ensure_ascii=False))
    print(summary(b))
    return 1 if d.rejected else 0


def cmd_blender(a):
    from . import blender, pipeline, roundtrip
    b = OUT / pipeline.safe_slug(a.slug)
    if not (b / "toy.blend").exists():
        roundtrip.save_blend(roundtrip.load(a.slug))
    subprocess.Popen([str(blender.BLENDER), "--disable-autoexec", str(b / "toy.blend"), "--python", str(blender.HERE / "addon.py")],
                     env={**os.environ, "TOYS_PYTHON": sys.executable})


def cmd_video(a):
    from . import pipeline, roundtrip
    pipeline.render(roundtrip.load(a.slug))


def cmd_calibrate(_):
    from . import calibration
    print(calibration.make())


def cmd_web(a):
    from . import web
    web.serve(a.port)


def cmd_studio(a):
    from . import studio
    studio.serve(a.name, a.port, a.agent)


def cmd_record(a):
    from . import record
    if a.transcript:
        print(record.import_transcript(Path(a.transcript)))
    for d in sorted(record.HOME.glob("*/events.jsonl")):
        ev = [json.loads(x) for x in d.read_text(encoding="utf8").splitlines()]
        print(d.parent.name, json.dumps(record.summary(ev), ensure_ascii=False))


def cmd_gallery(a):
    from . import dossier, gallery, preview
    vs = gallery.versions(a.project)
    if a.action == "list":
        print(gallery.table(sorted(vs, key=lambda v: -(v["score"] or 0))))
    elif a.action == "best":
        print(gallery.table(gallery.best(a.project, a.per)))
    elif a.action == "show":
        v = gallery.find(a.names[0])
        print(json.dumps({k: v[k] for k in ("design", "label", "params", "score", "remaining_gain", "commit", "facts", "critiques")}, indent=1, ensure_ascii=False))
        print("
".join(str(f) for f in sorted(v["dir"].glob("*.*"))))
    elif a.action == "compare":
        items = [(f"{gallery.ref(v)}  {v['score'] or ''}", v["dir"] / "3-name.png") for v in map(gallery.find, a.names)]
        print(preview.sheet(items, gallery.HOME / "compare.png", 2, "Side by side"))
    elif a.action == "pick":
        print(json.dumps(gallery.pick(a.names[0], a.comment or ""), indent=1, ensure_ascii=False))
    elif a.action == "build":
        print(dossier.build_old(gallery.find(a.names[0])))
    elif a.action == "check":
        print(json.dumps(dossier.full_check(gallery.find(a.names[0])).get("check_problems"), indent=1))
    elif a.action == "critique":
        print(gallery.add_critique(gallery.find(a.names[0])["dir"], json.loads(Path(a.names[1]).read_text(encoding="utf8"))))
    elif a.action == "page":
        print(dossier.page(a.project))
    elif a.action == "add":
        params = {}
        for kv in a.set or []:
            k, _, v = kv.partition("=")
            params[k] = v
        print(dossier.add(a.names[0], a.iteration, a.names[1], a.template, params, a.label or a.names[1]))


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf8", errors="replace")
    p = argparse.ArgumentParser(prog="toys", description="Generate and verify 3D-printable toys")
    sub = p.add_subparsers(required=True)

    def add(name, fn, help_, *args):
        q = sub.add_parser(name, help=help_)
        for names, kw in args:
            q.add_argument(*names, **kw)
        q.set_defaults(fn=fn)
    quick = (["--quick"], dict(action="store_true", help="skip Lean, slicing and rendering"))
    slug = (["slug"], dict(help="folder name under out/"))
    add("list", cmd_list, "templates and their parameters")
    add("new", cmd_new, "build a toy from a template", (["template"], {}), (["--name"], dict(help="name to put on the toy")),
        (["--set"], dict(action="append", metavar="KEY=VALUE")), (["--slug"], {}), quick)
    add("all", cmd_all, "build every template", (["--name"], {}))
    add("check", cmd_check, "re-check a saved toy", slug, quick)
    add("design", cmd_design, "build a free-form design file in the sandbox", (["file"], {}), (["--slug"], {}), quick)
    add("blender", cmd_blender, "open a toy in Blender with the Toys panel", slug)
    add("import", cmd_import, "bring Blender edits back", slug,
        (["--mode"], dict(choices=["diff", "params", "freeze", "llm"], default="diff")))
    add("video", cmd_video, "render the assembly video and instructions", slug)
    add("calibrate", cmd_calibrate, "make the clearance calibration print")
    add("web", cmd_web, "local web page for picking and tweaking toys", (["--port"], dict(type=int, default=8765)))
    add("studio", cmd_studio, "design a toy in a conversation with pictures and videos", (["name"], dict(help="session name")),
        (["--port"], dict(type=int, default=8766)),
        (["--agent"], dict(choices=["claude", "none"], default="claude", help="claude: runs the local claude command and uses your plan")))
    add("record", cmd_record, "list recorded design conversations", (["transcript"], dict(nargs="?", help="import a Claude Code transcript")))
    add("gallery", cmd_gallery, "saved design versions: see, compare, pick",
        (["action"], dict(choices=["list", "best", "show", "compare", "pick", "build", "check", "critique", "page", "add"])), (["names"], dict(nargs="*")),
        (["--project"], {}), (["--per"], dict(choices=["iteration", "design"], default="iteration")), (["--comment"], {}),
        (["--iteration"], dict(type=int)), (["--template"], dict(default="gear-name-wall")), (["--set"], dict(action="append")), (["--label"], {}))
    a = p.parse_args(argv)
    try:
        return a.fn(a) or 0
    except (ValueError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

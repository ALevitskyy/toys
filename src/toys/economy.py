"""Filament and time economy: is each part as light as it can sensibly be, and what does printing it really cost?

The question "should this part be hollow?" has a counter-intuitive answer on an FDM printer: the slicer already fills
the inside with sparse infill, and a cavity adds walls. So a cavity pays only if
    infill density x cavity volume  >  shell thickness x cavity surface.
EC2 evaluates exactly that for the largest cavity that leaves thick walls.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import numpy as np
from manifold3d import JoinType

from . import slicer
from .geom import manifold, mesh_hash
from .models import Assembly, CheckResult, Part

DENSITY = 1.26e-3              # g per mm3, between PLA and PETG
CLASSES = {                    # wall loops, infill, why
    "strong": (4, 0.30, "gears, crank, pins: carry torque"),
    "frame": (3, 0.12, "chassis, beams, feet: carry the toy"),
    "light": (2, 0.10, "panels, prisms, landscape, crest: carry no load"),
}
LINE, SHELL_Z = 0.42, 0.9      # line width; mean thickness of top and bottom shells
MIN_WALL = 4.0                 # a cavity must leave at least this much material around it


def kind(p: Part) -> str:
    if re.match(r"(gear|crank|middle_wheel|pin|cap|keeper)", p.id):
        return "strong"
    return "frame" if re.match(r"(chassis|beam|foot)", p.id) else "light"


def estimate(p: Part) -> dict:
    """Grams if solid, grams as printed, and the saving from the best cavity. Layer by layer, from the exact mesh."""
    m = p.mesh
    loops, infill, _ = CLASSES[kind(p)]
    wall, man, step = loops * LINE, manifold(m), 1.0
    inner = core = core_edge = 0.0
    caps = 0.0
    last = None
    for z in np.arange(step / 2, m.extents[2], step):
        s = man.slice(float(m.bounds[0, 2] + z))
        inside = s.offset(-wall, JoinType.Round)
        inner += inside.area() * step
        c = s.offset(-(MIN_WALL + wall), JoinType.Round)
        if SHELL_Z + MIN_WALL < z < m.extents[2] - SHELL_Z - MIN_WALL:
            core += c.area() * step
            core_edge += sum(float(np.linalg.norm(np.diff(np.vstack([q, q[:1]]), axis=0), axis=1).sum()) for q in c.to_polygons()) * step
            caps = max(caps, c.area())
        last = s
    del last
    n = m.face_normals
    flat = float(m.area_faces[np.abs(n[:, 2]) > 0.7].sum())                    # needs solid top or bottom layers
    solid_inside = min(inner, flat * SHELL_Z)
    grams = (m.volume - inner + solid_inside + infill * (inner - solid_inside)) * DENSITY
    gain = (infill * core - wall * core_edge - 2 * SHELL_Z * caps) * DENSITY
    return {"solid": m.volume * DENSITY, "grams": grams, "cavity_gain": gain, "infill": infill, "loops": loops,
            "infill_grams": infill * (inner - solid_inside) * DENSITY}


def check(a: Assembly) -> tuple[list[CheckResult], dict]:
    from .checks import R
    out, cache, est = [], {}, {}
    for p in a.parts:
        key = (mesh_hash(p.mesh), kind(p))
        est[p.id] = cache.setdefault(key, None) or estimate(p)
        cache[key] = est[p.id]
    groups: dict[tuple, list[str]] = {}
    for p in a.parts:
        groups.setdefault((mesh_hash(p.mesh), kind(p)), []).append(p.id)
    total, solid = sum(e["grams"] for e in est.values()), sum(e["solid"] for e in est.values())
    out.append(R("EC1", "toy", total <= 0.75 * solid, "S", f"about {total:.0f} g of filament; solid it would be {solid:.0f} g "
                 f"({1 - total / solid:.0%} saved by printing sparse)", measured=total, limit=0.75 * solid))
    for ids in groups.values():
        e = est[ids[0]]
        name = ids[0] + (f" and {len(ids) - 1} more" if len(ids) > 1 else "")
        bad = e["cavity_gain"] > 5
        out.append(R("EC2", name, "warn" if bad else "pass", "S",
                     f"{e['grams']:.0f} g each, {e['grams'] / e['solid']:.0%} of solid. A cavity inside would "
                     + (f"save about {e['cavity_gain']:.0f} g" if bad else "save nothing: its extra walls weigh more than the sparse infill it replaces"),
                     measured=e["cavity_gain"], limit=5.0, suggestion="Hollow it, or cut a window through it." if bad else None))
    return out, est


# ---- multi-colour slicing ------------------------------------------------------------------------
NS = 'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"'


def _mesh_xml(m) -> str:
    v = "".join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in m.vertices)
    t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
    return f"<mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh>"


def write_project(parts: list[Part], colours: list[str], path: Path) -> None:
    """Bambu-style 3MF: one object per toy part, one sub-part per colour with its filament slot."""
    from .geom import from_manifold, snap
    objs, items, conf, oid = [], [], [], 1
    for n, p in enumerate(parts):
        body = manifold(p.mesh)
        subs = []
        for colour, m in p.inlay:
            body = body - manifold(m)
            subs.append((colour, m))
        subs.insert(0, (p.colour, snap(from_manifold(body))))
        ids = []
        for colour, m in subs:
            objs.append(f'<object id="{oid}" type="model">{_mesh_xml(m)}</object>')
            ids.append((oid, colour))
            oid += 1
        comp = "".join(f'<component objectid="{i}"/>' for i, _ in ids)
        objs.append(f'<object id="{oid}" type="model"><components>{comp}</components></object>')
        x, y = 35 + (n % 3) * 68, 45 + (n // 3) * 86
        items.append(f'<item objectid="{oid}" transform="1 0 0 0 1 0 0 0 1 {x} {y} 0" printable="1"/>')
        rows = "".join(f'<part id="{i}" subtype="normal_part"><metadata key="name" value="{p.id}-{k}"/>'
                       f'<metadata key="extruder" value="{colours.index(c) + 1}"/></part>' for k, (i, c) in enumerate(ids))
        conf.append(f'<object id="{oid}"><metadata key="name" value="{p.id}"/><metadata key="extruder" value="{colours.index(p.colour) + 1}"/>{rows}</object>')
        oid += 1
    model = f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" {NS}><resources>{"".join(objs)}</resources><build>{"".join(items)}</build></model>'
    types = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)
        z.writestr("Metadata/model_settings.config", f'<?xml version="1.0" encoding="UTF-8"?><config>{"".join(conf)}</config>')


def _filaments(work: Path, colours: list[str], filament: str) -> list[Path]:
    files = []
    for i, c in enumerate(colours):
        d = slicer._flat("filament", filament)
        d.pop("inherits", None)
        d.pop("include", None)
        d.update({"from": "User", "name": f"toy filament {i + 1}", "filament_settings_id": [f"toy filament {i + 1}"], "filament_colour": [c.upper()]})
        f = work / f"fil{i + 1}.json"
        f.write_text(json.dumps(d), encoding="utf8")
        files.append(f)
    return files


def slice_job(parts: list[Part], out3mf: Path, work: Path, cls: str, filament: str, timeout: int = 900) -> dict:
    """Slice one print. Multi-colour parts go through a project file; the rest as plain meshes."""
    work, out3mf = work.resolve(), out3mf.resolve()        # the slicer runs inside `work`
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    loops, infill, _ = CLASSES[cls]
    sup = any(p.supports_ok for p in parts)
    prof = slicer.profiles(work, parts[0].colour, sup)
    d = json.loads(prof["process"].read_text(encoding="utf8"))
    d.update(wall_loops=str(loops), sparse_infill_density=f"{infill:.0%}", sparse_infill_pattern="gyroid", top_shell_layers="5", bottom_shell_layers="4")
    prof["process"].write_text(json.dumps(d), encoding="utf8")
    colours = list(dict.fromkeys([p.colour for p in parts] + [c for p in parts for c, _ in p.inlay]))
    fils = _filaments(work, colours, filament)
    cmd = [str(slicer.STUDIO), "--load-settings", f"{prof['machine']};{prof['process']}", "--load-filaments", ";".join(map(str, fils)),
           "--curr-bed-type", "Textured PEI Plate", "--slice", "0", "--outputdir", str(work), "--export-3mf", out3mf.name]
    if any(p.inlay for p in parts):
        proj = work / "project.3mf"
        write_project(parts, colours, proj)
        cmd += ["--arrange", "1", str(proj)]
    else:
        for p in parts:
            p.mesh.export(work / f"{p.id}.stl")
        cmd += ["--arrange", "1", *(str(work / f"{p.id}.stl") for p in parts)]
    res = work / "result.json"
    try:
        subprocess.run(cmd, cwd=work, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "slicer timed out"}
    if not res.exists():
        return {"ok": False, "error": "slicer crashed (no result.json)"}
    r = json.loads(res.read_text(encoding="utf8"))
    made = work / out3mf.name
    if r.get("return_code") != 0 or not made.exists():
        return {"ok": False, "error": r.get("error_string", "no output")}
    made.replace(out3mf)
    plates = r["sliced_plates"]
    use = {c: 0.0 for c in colours}
    for pl in plates:
        for f in pl.get("filaments", []):
            i = int(f.get("id", f.get("filament_id", 1))) - 1 if str(f.get("id", "1")).isdigit() else 0
            if 0 <= i < len(colours):
                use[colours[i]] += f.get("total_used_g", 0)
    hours = sum(pl.get("total_predication", pl.get("main_predication", 0)) for pl in plates) / 3600
    model = sum(f.get("main_used_g", f.get("total_used_g", 0)) for pl in plates for f in pl.get("filaments", []))
    total = sum(f.get("total_used_g", 0) for pl in plates for f in pl.get("filaments", []))
    return {"ok": True, "error": "", "grams": total, "model_grams": model, "hours": hours, "plates": len(plates), "use": use,
            "colours": colours, "raw": plates if len(plates) < 2 else plates[:1]}

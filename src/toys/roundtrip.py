"""Bring Blender edits back. See PLAN.md section 8."""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import trimesh

from . import OUT, blender, checks, pipeline
from .geom import manifold, mesh_hash, snap
from .models import Assembly, Part, Step, seg_from_json, seg_json
from .templates import TEMPLATES


@dataclass
class EditDiff:
    params: dict = field(default_factory=dict)       # changed sliders
    moved: dict = field(default_factory=dict)        # part -> distance, angle
    recoloured: dict = field(default_factory=dict)
    reshaped: dict = field(default_factory=dict)     # part -> measurements
    added: list = field(default_factory=list)
    deleted: list = field(default_factory=list)
    rejected: list = field(default_factory=list)     # reasons the edit cannot be used

    @property
    def empty(self) -> bool:
        return not (self.params or self.moved or self.recoloured or self.reshaped or self.added or self.deleted
                    or self.rejected)


def load(slug: str, root: Path = OUT) -> pipeline.Build:
    """Rebuild a saved toy from its parameters, then re-apply any frozen meshes."""
    d = root / pipeline.safe_slug(slug)
    saved = json.loads((d / "params.json").read_text(encoding="utf8"))
    a = None
    if saved["template"] in TEMPLATES:
        t = TEMPLATES[saved["template"]]
        a = t.build(t.Params(**saved["params"]))
    else:
        a = read_assembly(d / "assembly.json")
    frozen = d / "frozen.json"
    if frozen.exists():
        apply_frozen(a, json.loads(frozen.read_text(encoding="utf8")))
    rep, certs = checks.run(a, saved["template"], saved["params"])
    return pipeline.Build(d.name, d, saved["template"], a.name.replace("-", " ").title(), saved["params"], a, rep, certs)


def write_assembly(a: Assembly, path: Path) -> None:
    path.write_text(json.dumps({
        "name": a.name, "age_months": a.age_months, "notes": a.notes,
        "parts": [{"id": p.id, "colour": p.colour, "pose": np.asarray(p.pose).tolist(), "is_ball": p.is_ball,
                   "supports_ok": p.supports_ok, "v": p.mesh.vertices.tolist(), "f": p.mesh.faces.tolist()} for p in a.parts],
        "steps": [{"part": s.part, "removal": [seg_json(r) for r in s.removal], "hint": s.hint, "held": s.held}
                  for s in a.steps]}), encoding="utf8")


def read_assembly(path: Path) -> Assembly:
    j = json.loads(path.read_text(encoding="utf8"))
    parts = [Part(p["id"], None, p["colour"], np.array(p["pose"], float), p["is_ball"], p["supports_ok"], "mesh",
                  trimesh.Trimesh(np.array(p["v"], float), np.array(p["f"], int), process=False)) for p in j["parts"]]
    steps = [Step(s["part"], [seg_from_json(r) for r in s["removal"]], s["hint"], s["held"]) for s in j["steps"]]
    return Assembly(j["name"], parts, steps, j["age_months"], notes=j["notes"])


def apply_frozen(a: Assembly, frozen: dict) -> None:
    for pid, f in frozen.items():
        p = a.part(pid)
        if "v" in f:
            p.mesh_override = trimesh.Trimesh(np.array(f["v"], float), np.array(f["f"], int), process=False)
            p.solid, p.cuts, p.source, p._mesh = None, [], "mesh", None
        if "pose" in f:
            p.pose = np.array(f["pose"], float)
        if "colour" in f:
            p.colour = f["colour"]


def diff(b: pipeline.Build) -> tuple[EditDiff, dict, dict]:
    """(what changed, raw data to freeze, new parameter values)."""
    tmp = b.dir / "edit" / "raw"
    shutil.rmtree(tmp, ignore_errors=True)
    blender.run("extract.py", str(tmp), blend=b.dir / "toy.blend")
    ex = json.loads((tmp / "extract.json").read_text(encoding="utf8"))
    d, raw, seen = EditDiff(), {}, {}
    newp = dict(b.params)
    for k, v in ex["params"].items():
        if k in b.params and v != b.params[k]:
            d.params[k] = {"from": b.params[k], "to": v}
            newp[k] = v
    for e in ex["parts"]:
        pid = e["id"]
        if pid is None:
            d.added.append(e["name"])
            continue
        if pid in seen:
            d.added.append(f"{e['name']} (copy of {pid})")
            continue
        seen[pid] = e
        try:
            p = b.assembly.part(pid)
        except StopIteration:
            d.added.append(e["name"])
            continue
        j = json.loads((tmp / e["file"]).read_text())
        m = snap(trimesh.Trimesh(np.array(j["v"], float).reshape(-1, 3), np.array(j["f"], int).reshape(-1, 3), process=False))
        if not len(m.faces):
            d.rejected.append(f"{pid}: the mesh is empty")
            continue
        s = np.array(e["scale"])
        ratio = float((m.extents / p.mesh.extents).max())
        if (s <= 0).any():
            d.rejected.append(f"{pid}: mirrored with a negative scale; apply the scale and flip the normals")
            continue
        if ratio > 50 or ratio < 0.02:
            d.rejected.append(f"{pid}: {ratio:g} times its old size; this looks like a unit mistake (1 unit = 1 mm)")
            continue
        pose = np.array(e["pose"])
        moved = float(np.linalg.norm(pose[:3, 3] - p.pose[:3, 3]))
        ang = float(np.degrees(np.arccos(np.clip((np.trace(pose[:3, :3].T @ p.pose[:3, :3]) - 1) / 2, -1, 1))))
        if moved > 0.005 or ang > 0.05:
            d.moved[pid] = {"distance_mm": round(moved, 3), "angle_deg": round(ang, 2)}
            raw.setdefault(pid, {})["pose"] = pose.tolist()
        if e["colour"] and max(abs(int(e["colour"][i:i + 2], 16) - int(p.colour[i:i + 2], 16)) for i in (1, 3, 5)) > 2:
            d.recoloured[pid] = {"from": p.colour, "to": e["colour"]}
            raw.setdefault(pid, {})["colour"] = e["colour"]
        if mesh_hash(m) != mesh_hash(p.mesh) and not same_shape(m, p.mesh):
            if not m.is_watertight or not m.is_winding_consistent:
                d.rejected.append(f"{pid}: the edited mesh is not closed, or has flipped faces; fix it in Blender "
                                  "(Mesh > Clean Up > Fill Holes, then Normals > Recalculate Outside)")
                continue
            d.reshaped[pid] = describe(p.mesh, m)
            raw.setdefault(pid, {}).update(v=m.vertices.tolist(), f=m.faces.tolist())
    d.deleted = [p.id for p in b.assembly.parts if p.id not in seen]
    return d, raw, newp


def same_shape(a: trimesh.Trimesh, b: trimesh.Trimesh, tol: float = 0.002) -> bool:
    """Blender stores 32-bit floats, so an untouched mesh can come back a hair different."""
    if len(a.vertices) != len(b.vertices) or len(a.faces) != len(b.faces):
        return False
    from scipy.spatial import cKDTree
    return bool(cKDTree(a.vertices).query(b.vertices)[0].max() < tol and cKDTree(b.vertices).query(a.vertices)[0].max() < tol)


def describe(old: trimesh.Trimesh, new: trimesh.Trimesh) -> dict:
    a, b = manifold(old), manifold(new)
    plus, minus = b - a, a - b

    def regions(m):
        out = []
        for c in sorted(m.decompose(), key=lambda c: -c.volume())[:8]:
            if c.volume() > 0.05:
                bb = np.array(c.bounding_box())
                out.append({"volume_mm3": round(c.volume(), 2), "min": bb[:3].round(2).tolist(), "max": bb[3:].round(2).tolist()})
        return out
    return {"old_size": old.extents.round(3).tolist(), "new_size": new.extents.round(3).tolist(),
            "added_mm3": round(plus.volume(), 2), "removed_mm3": round(minus.volume(), 2),
            "added_regions": regions(plus), "removed_regions": regions(minus)}


def compare(a: trimesh.Trimesh, b: trimesh.Trimesh) -> dict:
    """How closely a re-created part matches an edited one: worst surface distance and volume difference."""
    ma, mb = manifold(a), manifold(b)
    sym = (ma - mb).volume() + (mb - ma).volume()
    worst = 0.0
    for x, y in ((a, b), (b, a)):
        pts, _ = trimesh.sample.sample_surface_even(x, 1500, seed=1)
        worst = max(worst, float(trimesh.proximity.closest_point(y, np.vstack([pts, x.vertices[:1500]]))[1].max()))
    return {"max_distance_mm": round(worst, 3), "difference_mm3": round(sym, 2),
            "difference_share": round(sym / max(b.volume, 1e-9), 5)}


def matches(edited_slug: str, candidate: Assembly, tol_mm: float = 0.3, root: Path = OUT) -> dict:
    """Accept a re-expression only if every reshaped part matches the user's mesh within tolerance."""
    raw = json.loads((root / pipeline.safe_slug(edited_slug) / "edit" / "raw.json").read_text(encoding="utf8"))
    out = {"accepted": True, "parts": {}}
    ids = {p.id for p in candidate.parts}
    for pid, f in raw.items():
        if "v" not in f:
            continue
        if pid not in ids:
            out["accepted"], out["parts"][pid] = False, "missing from the candidate"
            continue
        m = trimesh.Trimesh(np.array(f["v"]), np.array(f["f"]), process=False)
        c = compare(candidate.part(pid).mesh, m)
        ok = c["max_distance_mm"] <= tol_mm
        out["parts"][pid] = {**c, "ok": ok}
        out["accepted"] &= ok
    return out


def import_edit(slug: str, mode: str = "diff", root: Path = OUT) -> tuple[EditDiff, pipeline.Build]:
    """mode: diff (report only), params (rebuild from sliders), freeze (keep edited meshes), llm (diff + pictures)."""
    b = load(slug, root)
    d, raw, newp = diff(b)
    e = b.dir / "edit"
    e.mkdir(exist_ok=True)
    (e / "diff.json").write_text(json.dumps(d.__dict__, indent=2, ensure_ascii=False), encoding="utf8")
    (e / "raw.json").write_text(json.dumps(raw), encoding="utf8")
    if d.rejected and mode != "params":
        return d, b
    if mode == "params":
        (b.dir / "frozen.json").unlink(missing_ok=True)
        b = pipeline.build(b.template, newp, b.slug, out_root=root)
        save_blend(b)
        return d, b
    if d.deleted or d.added:
        d.rejected.append("parts were added or deleted; describe that to the LLM, which must add them to the design and plan")
        (e / "diff.json").write_text(json.dumps(d.__dict__, indent=2, ensure_ascii=False), encoding="utf8")
        if mode == "freeze":
            return d, b
    apply_frozen(b.assembly, raw)
    b.report, b.certs = checks.run(b.assembly, b.template, b.params)
    (e / "report.json").write_text(b.report.model_dump_json(indent=2), encoding="utf8")
    if mode == "llm":
        blender.run("shots.py", str(e / "after"), blend=b.dir / "toy.blend")
        before = load(slug, root)
        (e / "before").mkdir(exist_ok=True)
        save_blend(before, e / "before")
        blender.run("shots.py", str(e / "before"), blend=e / "before" / "toy.blend")
    if mode == "freeze":
        old = b.dir / "frozen.json"
        merged = json.loads(old.read_text(encoding="utf8")) if old.exists() else {}
        for k, v in raw.items():
            merged.setdefault(k, {}).update(v)
        old.write_text(json.dumps(merged), encoding="utf8")
        pipeline.write(b)
        save_blend(b)
    return d, b


def save_blend(b: pipeline.Build, where: Path | None = None) -> None:
    where = where or b.dir
    if not (b.dir / "stl").exists() or where != b.dir:
        (where / "stl").mkdir(parents=True, exist_ok=True)
    s = pipeline.scene(b)
    for p, q in zip(s["parts"], b.assembly.parts):
        f = where / "stl" / f"{q.id}.stl"
        f.parent.mkdir(parents=True, exist_ok=True)
        q.mesh.export(f)
        p["stl"] = str(f)
    f = where / "scene_blend.json"
    f.write_text(json.dumps({**s, "mode": "blend", "res": [960, 540]}), encoding="utf8")
    blender.run("render_scene.py", str(f), str(where))

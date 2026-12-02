"""Hand certificates to Lean and upgrade report entries to level P when, and only when, Lean accepts them.

Trust base: the Lean kernel (choking, plan) or the Lean compiler (motion), the specifications in lean/*.lean,
and this file's mapping from parts to theorem statements. Motion certificates speak about surfaces; that two
solids whose surfaces never touch and which end up apart never overlapped is standard topology, not formalised.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import trimesh

from . import ROOT, certificate, motion
from .models import Assembly, Report

LEAN_DIR = ROOT / "lean"
EXE = ".exe" if os.name == "nt" else ""
AXIOMS = {"propext", "Classical.choice", "Quot.sound"}


def _lake() -> tuple[str, dict] | None:
    local = ROOT / ".tools" / "elan" / "bin" / f"lake{EXE}"
    if local.exists():
        return str(local), {**os.environ, "ELAN_HOME": str(ROOT / ".tools" / "elan")}
    found = shutil.which("lake")
    return (found, dict(os.environ)) if found else None


def available() -> bool:
    return _lake() is not None and (LEAN_DIR / ".lake").exists()


def build() -> None:
    """(Re)build the proofs and the checker, so a changed or broken proof can never go unnoticed."""
    lake, env = _lake()
    for target in ([], ["motioncheck"]):
        r = subprocess.run([lake, "build", *target], cwd=LEAN_DIR, env=env, capture_output=True, text=True, encoding="utf8")
        if r.returncode:
            raise RuntimeError(f"Lean build failed:\n{r.stdout[-2000:]}\n{r.stderr[-1000:]}")
        if "declaration uses 'sorry'" in r.stdout or "sorryAx" in r.stdout:
            raise RuntimeError("the Lean development contains 'sorry'")


def check_choking(certs: dict[str, certificate.Certificate | None], out: Path, plan: list[str], parts: list[str]):
    """(proved part ids, plan proved, log)."""
    lake, env = _lake()
    names = {pid: f"part_{i}" for i, (pid, c) in enumerate(certs.items()) if c}
    body = ["import ToyCert", "open ToyCert", "set_option maxRecDepth 1000000", "set_option maxHeartbeats 0", ""]
    body += [certificate.to_lean(n, certs[pid]) for pid, n in names.items()]
    idx = {p: i for i, p in enumerate(parts)}
    plan_l, parts_l = [idx[p] for p in plan], list(range(len(parts)))
    body.append(f"theorem plan_complete : List.Perm {plan_l} {parts_l} := by decide +kernel\n#print axioms plan_complete\n")
    f = out / "Choking.lean"
    f.write_text("\n".join(body), encoding="utf8")
    r = subprocess.run([lake, "env", "lean", str(f)], cwd=LEAN_DIR, env=env, capture_output=True, text=True, encoding="utf8")
    log = r.stdout + r.stderr
    ok: set[str] = set()
    if r.returncode == 0 and "error" not in log:
        for m in re.finditer(r"'(\w+)' depends on axioms: \[([^\]]*)\]", log):
            if {a.strip() for a in m[2].split(",")} <= AXIOMS:
                ok.add(m[1])
        ok |= set(re.findall(r"'(\w+)' does not depend on any axioms", log))
    (out / "choking.log").write_text(log, encoding="utf8")
    return {pid for pid, n in names.items() if f"{n}_cannot_fit" in ok}, "plan_complete" in ok, log


def check_motion(a: Assembly, out: Path) -> dict[str, dict]:
    """Per step: whether every segment against every already placed part was certified and accepted."""
    for old in out.glob("*.motion"):
        old.unlink()
    tris = {p.id: motion.to_um(p.placed) for p in a.parts}
    placed, files, info = [], {}, {}
    for i, s in enumerate(a.steps):
        if placed:
            stats = {"segments": 0, "leaves": 0, "missing": []}
            pos = np.zeros(3, np.int64)
            here = {q: motion.to_um(s.flex[q].placed) if q in s.flex else tris[q] for q in [*placed, s.part]}
            mover = here[s.part]
            for j, seg in enumerate(s.removal):
                if isinstance(seg[0], str):                     # a turn about a line parallel to y: the turn checker
                    _, centre, axis, deg = seg
                    if tuple(np.round(axis, 9)) != (0, 1, 0) or deg <= 0 or pos.any():
                        stats["missing"].append(f"segment {j + 1} (a turn the checker does not cover)")
                    else:
                        r = motion.turn_params(int(round(centre[0] * 1000)), int(round(centre[2] * 1000)), deg)
                        for q in placed:
                            c = motion.search_turn(mover, here[q], r)
                            stats["segments"] += 1
                            if c is None:
                                stats["missing"].append(f"segment {j + 1} against {q}")
                                continue
                            stats["leaves"] += c.leaves
                            f = out / f"m{i}_{j}_{placed.index(q)}.motion"
                            f.write_text(c.text(), encoding="ascii")
                            files[str(f)] = s.part
                    m = trimesh.transformations.rotation_matrix(np.radians(deg), np.asarray(axis, float), np.asarray(centre, float))
                    mover = np.round(trimesh.transform_points((mover / 1000).reshape(-1, 3), m).reshape(-1, 3, 3) * 1000).astype(np.int64)
                    continue
                end = pos + np.round(np.array(seg) * 1000).astype(np.int64)
                for q in placed:
                    c = motion.search(mover, here[q], pos, end)
                    stats["segments"] += 1
                    if c is None:
                        stats["missing"].append(f"segment {j + 1} against {q}")
                        continue
                    stats["leaves"] += c.leaves
                    f = out / f"m{i}_{j}_{placed.index(q)}.motion"
                    f.write_text(c.text(), encoding="ascii")
                    files[str(f)] = s.part
                pos = end
            info[s.part] = {**stats, "accepted": bool(s.removal) and not stats["missing"], "files": 0}
        placed.append(s.part)
    exe = LEAN_DIR / ".lake" / "build" / "bin" / f"motioncheck{EXE}"
    accepted: set[str] = set()
    names = list(files)
    for k in range(0, len(names), 40):
        r = subprocess.run([str(exe), *names[k:k + 40]], capture_output=True, text=True, encoding="utf8")
        accepted |= {line[7:] for line in r.stdout.splitlines() if line.startswith("ACCEPT ")}
    for f, part in files.items():
        info[part]["files"] += 1
        if f not in accepted:
            info[part]["accepted"] = False
    return info


def upgrade(rep: Report, a: Assembly, certs, out: Path, with_motion: bool = True) -> Report:
    out.mkdir(parents=True, exist_ok=True)
    build()
    proved, plan_ok, _ = check_choking(certs, out, [s.part for s in a.steps], [p.id for p in a.parts])
    moves = check_motion(a, out) if with_motion else {}
    for r in rep.results:
        if r.check == "SF1" and r.status == "pass":
            if r.subject in proved:
                r.level, r.explanation = "P", r.explanation + "; accepted by the Lean kernel"
            else:                                    # Python said yes, Lean did not: never let that pass
                r.status, r.explanation = "fail", "Lean rejected this certificate"
        elif r.check == "AS2" and r.status == "pass" and plan_ok:
            r.level = "P"
        elif r.check == "AS3" and r.status == "pass" and r.subject in moves:
            m = moves[r.subject]
            if m["accepted"]:
                r.level = "P"
                r.explanation += f"; proved for the whole motion ({m['leaves']} separating planes, Lean-verified checker)"
            elif m["missing"]:
                r.explanation += "; no Lean certificate for " + ", ".join(m["missing"][:3])
            else:
                r.status, r.explanation = "fail", "Lean rejected the motion certificate"
    for r in rep.results:
        if r.check == "SF3" and r.status == "pass":
            parts = [x for x in rep.results if x.check == "SF1"]
            if parts and all(x.level == "P" and x.status == "pass" for x in parts):
                r.level = "P"
    if any(r.status in ("fail", "unknown") for r in rep.results):
        rep.verdict = "fail"
    return rep

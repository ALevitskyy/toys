"""Common-sense specifications proved in Lean (lean/ToySpec.lean), and the print plan they talk about.

What Lean proves is about the numbers in the generated file. Where those numbers come from (mesh volumes, the slicer)
is trusted, and each report line says so.
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import tomllib
from pathlib import Path

import numpy as np

from . import ROOT, economy, lean
from .checks import R
from .models import Assembly

TILT = 15.0                          # degrees the toy must withstand
INFILL_RANGE = (0.25, 1.0)           # each part may weigh anything from 25% to 100% of its solid mass
WASTE = 0.20
NAMES = {"#f4f2ec": "white", "#1b1b1d": "black", "#f08a24": "orange", "#2467b3": "blue", "#3f9b57": "green"}


# ---- print plan ------------------------------------------------------------------------------------
def jobs(a: Assembly) -> list[tuple[str, str, list]]:
    """(name, class, parts): one print job per body colour and strength class; inlaid parts together."""
    g: dict[tuple, list] = {}
    for p in a.parts:
        g.setdefault((p.colour, economy.kind(p), bool(p.inlay), p.supports_ok), []).append(p)
    out = []
    for (colour, cls, inlay, _), ps in g.items():
        size = 6 if inlay else 40          # six two-colour parts leave room for the wipe tower
        for i in range(0, len(ps), size):
            tag = "panels" if inlay else cls
            out.append((f"{len(out) + 1}-{NAMES.get(colour, colour.strip('#'))}-{tag}", cls, ps[i:i + size]))
    return out


def slice_all(a: Assembly, out: Path, filament: str = "Bambu PLA Basic @BBL X1C") -> dict:
    out.mkdir(parents=True, exist_ok=True)
    plan = []
    todo = list(jobs(a))
    while todo:
        name, cls, ps = todo.pop(0)
        r = economy.slice_job(ps, out / f"{name}.gcode.3mf", out / "work", cls, filament)
        if not r["ok"] and "conflict" in (r.get("error") or "") and len(ps) > 1:     # too crowded for the wipe tower: halve it
            half = (len(ps) + 1) // 2
            todo[:0] = [(f"{name}a", cls, ps[:half]), (f"{name}b", cls, ps[half:])]
            continue
        raw = r.pop("raw", [])
        r["changes"] = sum(p.get("filament_change_times", 0) for p in raw)
        plan.append({"job": name, "class": cls, "parts": [p.id for p in ps], **r})
    (out / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf8")
    return {"jobs": plan}


def workshop() -> dict:
    return tomllib.loads((ROOT / "profiles" / "workshop.toml").read_text(encoding="utf8"))


def plan_results(plan: dict, owned: dict[str, float] | None = None) -> list:
    js = plan["jobs"]
    out = [R("PR8", j["job"], j["ok"], "S", f"slices for the P1S: {j['grams']:.0f} g, {j['hours']:.1f} h, {j['plates']} plate(s), "
             f"{j['changes']} filament changes" if j["ok"] else f"slicing failed: {j['error']}") for j in js]
    good = [j for j in js if j["ok"]]
    if len(good) < len(js) or not js:                       # totals over some of the prints would look better than they are
        return out + [R("EC3", "print plan", "unknown", "S", "not every print could be sliced, so nothing can be said about totals")]
    total, model = sum(j["grams"] for j in good), sum(j["model_grams"] for j in good)
    waste = 1 - model / total if total else 0
    out.append(R("EC3", "purge and prime waste", waste <= WASTE, "S", f"{total - model:.0f} of {total:.0f} g is flushed between colours "
                 f"({waste:.0%})", measured=waste, limit=WASTE))
    use: dict[str, float] = {}
    for j in good:
        for c, g in j["use"].items():
            use[c] = use.get(c, 0) + g
    for c, g in use.items():
        have = (owned or {}).get(NAMES.get(c, c), 0)
        out.append(R("EC4", f"{NAMES.get(c, c)} filament", "pass" if g <= have else "warn", "S", f"needs {g:.0f} g of {have:.0f} g on the shelf",
                     measured=g, limit=have, suggestion=None if g <= have else "Print some hidden parts in another colour, or buy a spool."))
    lo, hi = min((j["hours"] for j in good), default=0), max((j["hours"] for j in good), default=0)
    out.append(R("EC5", "print time", "pass", "S", f"{sum(j['hours'] for j in good):.0f} h in {sum(j['plates'] for j in good)} plates; "
                 f"jobs of {lo:.1f} to {hi:.1f} h"))
    return out


# ---- Lean ------------------------------------------------------------------------------------------
def balance_data(a: Assembly, tilt: float = TILT):
    from scipy.spatial import ConvexHull
    bodies = []
    for p in a.parts:
        mg = p.mesh.volume * 1.25                                       # mm3 to mg if solid
        c = np.round(p.placed.center_mass * 1000).astype(int)
        bodies.append((int(math.floor(mg * INFILL_RANGE[0])), int(math.ceil(mg * INFILL_RANGE[1])), *map(int, c)))
    z0 = min(p.placed.bounds[0, 2] for p in a.parts)
    pts = np.vstack([p.placed.vertices[p.placed.vertices[:, 2] < z0 + 0.05][:, :2] for p in a.parts])
    hull = ConvexHull(pts)
    edges, zi = [], int(math.floor(z0 * 1000))
    for nx, ny, off in hull.equations:                                 # outward normal: nx x + ny y + off <= 0
        a_, b_ = int(round(nx * 1e6)), int(round(ny * 1e6))
        k = int(math.ceil(math.tan(math.radians(tilt)) * 1e6)) + 2
        c = int(math.floor(-off * 1e9)) - 400_000 + k * zi             # 0.4 um of slack covers the rounding of the normal
        edges.append((a_, b_, k, c))
    return edges, bodies


def pull_data(a: Assembly):
    """For the tipping spec: bodies with mass ranges from the shell-model estimate (the slicer agrees within 0.75 to 1.35),
    and for every edge of the footprint a pull at the top edge, outward across that edge, as a body of negative mass whose
    lever is the height of the top. Returns (edge, pull body) pairs, the bodies, and per direction (way, needed N, worst N)."""
    from scipy.spatial import ConvexHull
    import tomllib as _t
    loads = _t.loads((ROOT / "profiles" / "materials.toml").read_text(encoding="utf8"))["loads"]
    bodies = []
    for p in a.parts:
        g = economy.estimate(p)["grams"]
        c = p.placed.center_mass
        bodies.append((int(math.floor(g / 1.35 * 1000)), int(math.ceil(g / 0.75 * 1000)), *map(int, np.round(c * 1000))))
    z0 = min(p.placed.bounds[0, 2] for p in a.parts)
    top = max(p.placed.bounds[1, 2] for p in a.parts) - z0
    pts = np.vstack([p.placed.vertices[p.placed.vertices[:, 2] < z0 + 0.05][:, :2] for p in a.parts])
    hull = ConvexHull(pts)
    pairs, worst = [], {}
    for nx, ny, off in hull.equations:
        way = "forward" if ny < -0.7 else "backward" if ny > 0.7 else "sideways"
        need = loads["tip_forward"] if way == "forward" else loads["tip_other"]
        a_, b_ = int(round(nx * 1e6)), int(round(ny * 1e6))
        c = int(math.floor(-off * 1e9)) - 400_000
        e = (a_, b_, 0, c)
        # a point on the edge, moved inward by the height of the top: margin = height (in the edge's units)
        k = int(np.argmin(np.abs(pts @ np.array([nx, ny]) + off)))
        px, py = pts[k] - np.array([nx, ny]) * top
        mg = int(math.ceil(need / 9.81e-3 * 1000))
        pull = (-mg, -mg, int(round(px * 1000)), int(round(py * 1000)), 0)
        moment = sum(lo * (c - (a_ * x + b_ * y)) for lo, hi, x, y, z in bodies) / 1e9 / 1000 * 9.81e-3  # N mm, lightest masses
        got = moment / top
        prev = worst.get(way)
        worst[way] = (need, got if prev is None else min(prev[1], got))
        pairs.append((e, pull))
    return pairs, bodies, [(w, n, g) for w, (n, g) in worst.items()]


def _bodies(bodies):
    i = lambda x: f"({x})" if x < 0 else str(x)
    return "[" + ", ".join("⟨" + ", ".join(i(x) for x in b) + "⟩" for b in bodies) + "]"


def lean_source(a: Assembly, plan: dict | None, owned: dict[str, float]) -> tuple[str, dict[str, str]]:
    m, claims = a.mechanism, {}
    s = ["import ToySpec", "open ToySpec", "set_option maxRecDepth 100000", ""]
    edges, bodies = balance_data(a)
    s += [f"def edges : List Edge := {_bodies(edges)}", f"def bodies : List Body := {_bodies(bodies)}",
          "theorem toy_balanced : Balanced edges bodies := balanced_sound (by decide +kernel)", "#print axioms toy_balanced", ""]
    claims["toy_balanced"] = (f"stands on every slope up to {TILT:.0f} degrees, whatever the infill of each part "
                              f"({INFILL_RANGE[0]:.0%} to {INFILL_RANGE[1]:.0%} of solid, independently)")
    pairs, pbodies, ways = pull_data(a)
    rows = ", ".join("(" + _bodies([e])[1:-1] + ", " + _bodies([pb])[1:-1] + ")" for e, pb in pairs)
    s += [f"def pbodies : List Body := {_bodies(pbodies)}", f"def pulls : List (Edge × Body) := [{rows}]",
          "theorem toy_stays : Stays pbodies pulls := stays_sound (by decide +kernel)", "#print axioms toy_stays", ""]
    claims["toy_stays"] = ("does not tip when pulled at the top edge with " + ", ".join(f"{n:g} N {w}" for w, n, _ in ways)
                           + ", whatever each part weighs within 0.75 to 1.35 of its estimate")
    if m is not None and getattr(m, "gears", None):
        drivers, driven = m.gears
        n = m.steps
        s += [f"theorem toy_ratio : OneTurnOnePlace {list(drivers)} {list(driven)} {n} := by decide", "#print axioms toy_ratio",
              f"theorem toy_order : ∀ j k : Nat, j ≤ {n} → k < {n} → moved {n} j k = if k < j then 1 else 0 :=\n"
              f"  fun j k hj hk => spells_in_order {n} (by decide) j k hj hk", "#print axioms toy_order",
              f"theorem toy_scenes : ∀ s k : Nat, k < {n} → shown {n} {m.scenes} ({n} * s) k = s % {m.scenes} :=\n"
              f"  fun s k hk => scene_complete {n} {m.scenes} (by decide) s k hk", "#print axioms toy_scenes", ""]
        claims["toy_ratio"] = f"tooth counts {drivers} driving {driven}: one turn of the crank moves the machine on by exactly one letter"
        claims["toy_order"] = "letters appear strictly left to right, one per turn, none twice"
        claims["toy_scenes"] = f"after any number of complete rounds all {n} places show the same scene, for ever"
    if m is not None and m.spins:
        from .mechanism import radius
        floor = math.floor(min(p.placed.bounds[0, 2] for p in a.parts) * 1000)
        rows = [(math.floor(z * 1000), math.ceil(radius(a.part(q), x, z) * 1000) + 1, math.ceil(c * 1000)) for q, x, z, c in m.spins]
        s += [f"def spins : List Spin := {_bodies(rows)}",
              f"theorem toy_spins : ∀ p ∈ spins, ClearsFloor ({floor}) p := clears_sound (by decide +kernel)", "#print axioms toy_spins", ""]
        claims["toy_spins"] = (f"at every angle, all {len(rows)} turning wheels and the crank stay clear of the floor "
                               f"(wheels {min(c for *_, c in m.spins):g} mm, knob {max(c for *_, c in m.spins):g} mm so that knuckles fit)")
    if plan and plan["jobs"] and all(j["ok"] for j in plan["jobs"]):
        good = [j for j in plan["jobs"] if j["ok"]]
        cols = {c: i for i, c in enumerate(dict.fromkeys(c for j in good for c in j["use"]))}
        rows = ", ".join("⟨[" + ", ".join(f"({cols[c]}, {math.ceil(g * 1000)})" for c, g in j["use"].items()) + "]⟩" for j in good)
        own = [cols[c] for c in cols if NAMES.get(c, c) in owned]
        s += [f"def jobs : List Job := [{rows}]", f"theorem toy_loadable : Loadable 4 {own} jobs := by decide +kernel", "#print axioms toy_loadable"]
        claims["toy_loadable"] = "every print needs at most 4 colours at once, all of them spools you own"
        bud = ", ".join(f"({cols[c]}, {int(owned[NAMES[c]] * 1000)})" for c in cols if NAMES.get(c) in owned)
        s += [f"theorem toy_budget : WithinBudget [{bud}] jobs := by decide +kernel", "#print axioms toy_budget", ""]
        claims["toy_budget"] = "all prints together fit in " + ", ".join(f"{owned[NAMES[c]]:.0f} g {NAMES[c]}" for c in cols if NAMES.get(c) in owned)
    if getattr(a, "robust", None) is not None:
        from . import robust
        extra, more = robust.lean_source(a.robust, list(owned))
        s += ["", "-- robustness: loads, the clutch, fits under printing error, nothing loose, the plan, printed parts only"] + extra
        claims.update(more)
    return "\n".join(s), claims


def prove(a: Assembly, out: Path, plan: dict | None = None, owned: dict[str, float] | None = None) -> list:
    """Level P only for what Lean accepted; anything else is reported as a failure, never dropped."""
    owned = owned or {}
    src, claims = lean_source(a, plan, owned)
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    f = out / "Spec.lean"
    f.write_text(src, encoding="utf8")
    lean.build()
    lake, env = lean._lake()
    r = subprocess.run([lake, "env", "lean", str(f)], cwd=lean.LEAN_DIR, env=env, capture_output=True, text=True, encoding="utf8")
    log = r.stdout + r.stderr
    (out / "spec.log").write_text(log, encoding="utf8")
    bad = {m[1] for m in re.finditer(r"'(\w+)' depends on axioms: \[([^\]]*)\]", log) if not {x.strip() for x in m[2].split(",")} <= lean.AXIOMS}
    seen = set(re.findall(r"'(\w+)' (?:depends on axioms|does not depend)", log)) - bad
    broken = _failed(src, log)
    res = []
    trust = {"toy_balanced": " (volumes and centroids taken from the meshes)", "toy_spins": " (radii taken from the meshes)", "toy_budget": " (weights taken from the slicer)",
             "toy_loadable": " (colours taken from the slicer)"}
    i = 0
    for name, text in claims.items():
        ok = name in seen and name not in broken
        if isinstance(text, tuple):                       # a robustness claim: it upgrades (or fails) the check it belongs to
            check, subject, words = text
            res.append(R(check, subject, ok, "P" if ok else "C", words + ("; proved in Lean" if ok else ": Lean did NOT accept this")))
            continue
        i += 1
        res.append(R(f"SP{i}", name.replace("toy_", ""), ok, "P" if ok else "C",
                     text + trust.get(name, "") + ("; proved in Lean" if ok else ": Lean did NOT accept this")))
    return res


def _failed(src: str, log: str) -> set[str]:
    """Names of theorems whose lines carry an error."""
    lines, bad = src.split("\n"), set()
    for m in re.finditer(r"Spec\.lean:(\d+):\d+: error", log):
        for k in range(int(m[1]) - 1, -1, -1):
            t = re.match(r"theorem (\w+)", lines[k])
            if t:
                bad.add(t[1])
                break
    return bad

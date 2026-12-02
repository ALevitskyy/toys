"""Robustness: what a child, a stuck crank and an imperfect printer can do to a toy, and why it survives.

Nothing here simulates. Each claim is a bound: a stress, strain or torque written as `c * x1 * ... / (y1 * ...)`, every
factor a range (the load, a length after printing error, stiffness, strength, friction), evaluated at its worst corner.
Lean (lean/ToySpec.lean: `Ratio`, `AtMost`, `AtLeast`) checks the arithmetic and that no other corner is worse. Clearances
and the parts that hold each part in place are measured on the meshes; Lean checks that they survive printing error
(`KeepsGap`) and that nothing is left loose (`AllHeld`). The formulas themselves (Lewis, beam bending, Castigliano for a
curved arm) are textbook models and are trusted, which is why the results start at level H and become P only for the
arithmetic.
"""
from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np

from . import ROOT

DIRS = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
DIR_NAMES = ["+x (right)", "-x (left)", "+y (back)", "-y (front)", "+z (up)", "-z (down)"]


def materials() -> dict:
    return tomllib.loads((ROOT / "profiles" / "materials.toml").read_text(encoding="utf8"))


def q(x: float) -> Fraction:
    """A short exact number, rounded the safe way is the caller's job."""
    return Fraction(str(round(float(x), 4)))


@dataclass
class Factor:
    lo: float
    hi: float
    what: str


def F(lo, hi, what) -> Factor:
    return Factor(float(lo), float(hi), what)


def dim(nominal: float, what: str, err: float, sides: int = 2) -> Factor:
    """A printed dimension: each of its `sides` surfaces may be off by `err`."""
    return F(nominal - sides * err, nominal + sides * err, what)


PI = F(3.1415, 3.1416, "pi")


@dataclass
class Bound:
    check: str
    subject: str
    title: str                     # what it means, in plain words
    c: float
    num: list[Factor]
    den: list[Factor]
    limit: float
    most: bool = True              # True: the quantity is at most `limit`; False: at least
    unit: str = "MPa"
    level: str = "H"
    note: str = ""

    def _f(self):
        c = q(self.c)
        num = [(q(f.lo), q(f.hi)) for f in self.num]
        den = [(q(f.lo), q(f.hi)) for f in self.den]
        return c, num, den

    def worst(self) -> float:
        c, num, den = self._f()
        v = c
        for lo, hi in num:
            v *= hi if self.most else lo
        for lo, hi in den:
            v /= lo if self.most else hi
        return float(v)

    def ok(self) -> bool:
        return bool(self.worst() <= self.limit if self.most else self.worst() >= self.limit)

    def lean(self, name: str) -> tuple[str, str]:
        c, num, den = self._f()
        iv = lambda xs: "[" + ", ".join(f"⟨{_r(lo)}, {_r(hi)}⟩" for lo, hi in xs) + "]"
        labels = " * ".join(f.what for f in self.num) or "1"
        dlabels = " * ".join(f.what for f in self.den) or "1"
        d = f"/-- {self.title}: {_r(c)} * ({labels}) / ({dlabels}) -/\ndef {name} : Ratio := ⟨{_r(c)}, {iv(num)}, {iv(den)}⟩"
        how = "AtMost" if self.most else "AtLeast"
        t = f"theorem {name}_ok : {how} {name} ({_r(q(self.limit))}) := {'atMost' if self.most else 'atLeast'}_sound (by decide +kernel)"
        return d, t


def _r(x: Fraction) -> str:
    x = Fraction(x)
    return f"({x.numerator}/{x.denominator})" if x.denominator != 1 else (f"({x.numerator})" if x < 0 else str(x.numerator))


# ---- textbook formulas as bounds -----------------------------------------------------------------------------
def stress(check, subject, title, kind: str, load: Factor, lever: Factor | None, dims: dict, strength: tuple, sf: float, note=""):
    """`kind`: round (32 M / (pi d^3)), rect (6 M / (b h^2)), shear (F / A as a product of lengths), tension (F / A).
    The bound is SF * stress <= the lowest strength."""
    num = [load] + ([lever] if lever else [])
    if kind == "round":
        c, den = 32 * sf, [PI, dims["d"], dims["d"], dims["d"]]
    elif kind == "rect":
        c, den = 6 * sf, [dims["b"], dims["h"], dims["h"]]
    elif kind == "lewis":
        c, den = sf, [dims["b"], dims["m"], dims["Y"]]
    else:
        c, den = sf, list(dims["area"])
    c *= dims.get("c", 1.0)
    num += dims.get("num", [])
    den += dims.get("den", [])
    return Bound(check, subject, title, c, num, den, strength[0], True, "MPa", note=note)


# ---- what geometry says ---------------------------------------------------------------------------------------
def near_pairs(a, reach: float = 1.0):
    from .checks import _box_gap
    from .geom import manifold
    mans = {p.id: manifold(p.placed) for p in a.parts}
    ids = list(mans)
    boxes = {k: v.bounding_box() for k, v in mans.items()}
    out = {}
    for i, x in enumerate(ids):
        for y in ids[i + 1:]:
            if _box_gap(boxes[x], boxes[y]) < reach:
                g = mans[x].min_gap(mans[y], reach)
                if g < reach:
                    out[(x, y)] = g
    return out, mans


def moving_together(a, x: str, y: str) -> bool:
    """True if the mechanism never moves one relative to the other."""
    m = a.mechanism
    if m is None:
        return True
    for u in np.linspace(0.1, m.steps * m.scenes, 23):
        ps = m.poses(float(u))
        if not np.allclose(ps.get(x, np.eye(4)), ps.get(y, np.eye(4)), atol=1e-6):
            return False
    return True


def holders(a, mans: dict, limit: float = 3.0, only=None):
    """For every part (or those in `only`) and every axis direction: the part that stops it within `limit` mm, or None."""
    from .checks import _box_gap, travel
    boxes = {k: v.bounding_box() for k, v in mans.items()}
    out = {}
    for p in a.parts:
        if only is not None and p.id not in only:
            continue
        me = mans[p.id]
        cand = [k for k in mans if k != p.id and _box_gap(boxes[p.id], boxes[k]) < limit + 0.5]
        for di, d in enumerate(DIRS):
            t = travel(me, [mans[k] for k in cand], d, limit)
            if t >= limit:
                out[(p.id, di)] = None
                continue
            moved = me.translate((d * (t + 0.03)).tolist())
            gaps = [(moved.min_gap(mans[k], 0.5), k) for k in cand]
            out[(p.id, di)] = min(gaps)[1]
    return out


# ---- results and Lean --------------------------------------------------------------------------------------------
@dataclass
class Robust:
    bounds: list[Bound] = field(default_factory=list)
    fits: list[tuple[str, float, float, str]] = field(default_factory=list)     # subject, gap mm, need mm, why
    err: float = 0.075
    held: dict = field(default_factory=dict)                                      # (part, dir) -> blocking part or None
    order: list[str] = field(default_factory=list)
    free: dict = field(default_factory=dict)                                      # part -> insertion path found free
    parts: list[str] = field(default_factory=list)
    colours: dict = field(default_factory=dict)
    disclosures: list = field(default_factory=list)                              # (check, subject, ok, text): limits stated, not proved


def results(rb: Robust) -> list:
    from .checks import R
    out = []
    for b in rb.bounds:
        w = b.worst()
        rel = "at most" if b.most else "at least"
        out.append(R(b.check, b.subject, b.ok(), b.level, f"{b.title}: worst case {w:.3g} {b.unit}, must be {rel} {b.limit:.3g} {b.unit}"
                     + (f" ({b.note})" if b.note else ""), measured=w, limit=b.limit))
    bad = [(s, g, n, why) for s, g, n, why in rb.fits if g - 2 * rb.err < n]
    worst = min(rb.fits, key=lambda f: f[1] - 2 * rb.err - f[2], default=None)
    if worst:
        out.append(R("RB4", "fits under printing error", not bad, "C",
                     f"{len(rb.fits)} clearances and overlaps keep what they need when both surfaces are off by {rb.err} mm; tightest: "
                     f"{worst[0]} ({worst[3]}), {worst[1]:.3f} mm in the model" if not bad else
                     "not enough room for printing error: " + "; ".join(f"{s} has {g:.3f} mm, needs {n + 2 * rb.err:.3f} ({why})" for s, g, n, why in bad[:5]),
                     measured=worst[1] - 2 * rb.err - worst[2], limit=0.0))
    for check, subject, ok, text in rb.disclosures:
        out.append(R(check, subject, "pass" if ok else "warn", "H", text))
    if rb.order:
        missing = sorted(set(rb.parts) - set(rb.order)) + sorted({p for p in rb.order if rb.order.count(p) > 1})
        blocked = [p for p in rb.order if not rb.free.get(p)]
        out.append(R("RB6", "assembly plan", not missing and not blocked, "C",
                     f"every one of the {len(rb.parts)} parts is added once, along a path found free" if not missing and not blocked
                     else f"missing or repeated: {missing[:5]}; blocked: {blocked[:5]}"))
    if rb.colours:
        out.append(R("RB7", "printed parts only", True, "C", f"{len(rb.parts)} printed parts in " + ", ".join(sorted(set(rb.colours.values())))
                     + "; nothing else to buy"))
    loose = [(p, d) for (p, d), h in rb.held.items() if h is None]
    if rb.held:
        out.append(R("RB5", "nothing comes loose", not loose, "C",
                     f"every one of the {len(rb.parts)} parts, pushed in any of the six directions, runs into another part within 3 mm"
                     if not loose else "free to move away: " + "; ".join(f"{p} {DIR_NAMES[d]}" for p, d in loose[:8])))
    return out


def lean_source(rb: Robust, owned: list[str]) -> tuple[list[str], dict[str, str]]:
    s, claims = [], {}
    for i, b in enumerate(rb.bounds):
        name = f"rb{i}_" + "".join(ch if ch.isalnum() else "_" for ch in b.subject)[:40]
        d, t = b.lean(name)
        s += [d, t, f"#print axioms {name}_ok", ""]
        claims[f"{name}_ok"] = (b.check, b.subject, b.title + (" (formula and the ranges of its inputs are trusted; Lean checks the worst case)"))
    if rb.fits:
        um = lambda x: int(math.floor(x * 1000))
        rows = ", ".join(f"⟨{um(g)}, {int(math.ceil(n * 1000))}⟩" for _, g, n, _ in rb.fits)
        s += [f"def fits : List Fit := [{rows}]", f"theorem fits_ok : KeepsGap {int(round(rb.err * 1000))} fits := keepsGap_sound (by decide +kernel)",
              "#print axioms fits_ok", ""]
        claims["fits_ok"] = ("RB4", "fits under printing error", f"all {len(rb.fits)} clearances, running gaps and snap overlaps keep what they need "
                             f"with every printed surface up to {rb.err} mm off (gaps measured on the meshes)")
    idx = {p: i for i, p in enumerate(rb.parts)}
    if rb.held and all(h is not None for h in rb.held.values()):
        rows = ", ".join(f"({idx[p]}, {d}, {idx[h]})" for (p, d), h in rb.held.items())
        s += [f"def stops : List (Nat × Nat × Nat) := [{rows}]", f"theorem held_ok : AllHeld {len(rb.parts)} stops := by decide +kernel",
              "#print axioms held_ok", ""]
        claims["held_ok"] = ("RB5", "nothing comes loose", f"in the finished toy each of the {len(rb.parts)} parts is stopped by another part "
                             "in all six directions (which part stops which is measured on the meshes)")
    if rb.order:
        order = ", ".join(str(idx[p]) for p in rb.order)
        free = ", ".join("true" if rb.free.get(p, False) else "false" for p in rb.order)
        s += [f"theorem plan_ok : PlanBuilds {len(rb.parts)} [{order}] [{free}] := by decide +kernel", "#print axioms plan_ok", ""]
        claims["plan_ok"] = ("RB6", "assembly plan", f"the plan adds each of the {len(rb.parts)} parts exactly once and every step's path "
                             "was found free (the paths are checked on the meshes, snaps flexed as they are while they go in)")
    if rb.colours:
        cols = sorted(set(rb.colours.values()) | set(owned))
        ci = {c: i for i, c in enumerate(cols)}
        bom = ", ".join(f"⟨true, {ci[rb.colours[p]]}⟩" for p in rb.parts)
        s += [f"theorem printed_ok : PrintedOnly {[ci[c] for c in owned]} [{bom}] := by decide +kernel", "#print axioms printed_ok", ""]
        claims["printed_ok"] = ("RB7", "printed parts only", f"the parts list is {len(rb.parts)} printed parts in "
                                + ", ".join(sorted(set(rb.colours.values()))) + "; nothing else: no screws, glue, metal springs or magnets")
    return s, claims

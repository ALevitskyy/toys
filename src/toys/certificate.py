"""Untrusted search for 'this part cannot fit the small-parts cylinder' certificates.

The certificate format and its soundness proof live in lean/ToyCert.lean (theorem check_sound).
`check` mirrors the Lean checker in exact Python integers, so float search is never trusted even
without Lean; running the Lean kernel removes trust in this file altogether.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

N = 4096
D2 = 31750**2
H2 = 57150**2
MARGIN = 0.97   # certify a part 3% smaller than nominal, to cover printing error

Tree = tuple    # ("long", i, j) | ("wide", i, j) | ("split", a, b, c, d)


@dataclass
class Certificate:
    verts: list[tuple[int, int, int]]
    trees: list[Tree]
    leaves: int


def support_vertices(m: trimesh.Trimesh, n: int = 160) -> list[tuple[int, int, int]]:
    """Some hull vertices. Using fewer is sound: if those cannot fit, neither can the part."""
    v = np.asarray(m.convex_hull.vertices)
    if len(v) > n // 2:
        k = np.arange(n) + 0.5
        phi, th = np.arccos(1 - 2 * k / n), np.pi * (1 + 5**0.5) * k
        d = np.c_[np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)]
        d = np.vstack([d, np.eye(3), -np.eye(3)])
        v = v[np.unique((v @ d.T).argmax(axis=0))]
    return [tuple(int(x) for x in p) for p in np.unique(np.round(v * 1000 * MARGIN), axis=0)]


def _q(a, b):
    return min(a * a, b * b) if a >= 0 or b <= 0 else 0


def search(m: trimesh.Trimesh, maxdepth: int = 9) -> Certificate | None:
    """A certificate, or None. None means 'treat as a choking hazard'."""
    verts = support_vertices(m)
    count = 0
    trees = []
    for s in range(3):
        v = np.array([[p[(k + s) % 3] for k in range(3)] for p in verts], float)
        i, j = np.triu_indices(len(v), 1)
        w = v[i] - v[j]
        n2 = (w**2).sum(1) - D2

        def rec(a0, a1, b0, b1, d):
            nonlocal count
            lo = w[:, 0] * N + np.minimum(w[:, 1] * a0, w[:, 1] * a1) + np.minimum(w[:, 2] * b0, w[:, 2] * b1)
            hi = w[:, 0] * N + np.maximum(w[:, 1] * a0, w[:, 1] * a1) + np.maximum(w[:, 2] * b0, w[:, 2] * b1)
            mx = N * N + max(a0 * a0, a1 * a1) + max(b0 * b0, b1 * b1)
            mn = N * N + _q(a0, a1) + _q(b0, b1)
            long = np.where((lo >= 0) | (hi <= 0), np.minimum(lo * lo, hi * hi), 0) / (H2 * mx)
            k = int(long.argmax())
            if long[k] > 1 + 1e-6:
                count += 1
                return ("long", int(i[k]), int(j[k]))
            wide = np.where(n2 > 0, n2 * mn / np.maximum(np.maximum(lo * lo, hi * hi), 1), 0)
            k = int(wide.argmax())
            if wide[k] > 1 + 1e-6:
                count += 1
                return ("wide", int(i[k]), int(j[k]))
            if d == maxdepth:
                return None
            ma, mb = (a0 + a1) // 2, (b0 + b1) // 2
            kids = []
            for c in ((a0, ma, b0, mb), (a0, ma, mb, b1), (ma, a1, b0, mb), (ma, a1, mb, b1)):
                t = rec(*c, d + 1)
                if t is None:
                    return None
                kids.append(t)
            return ("split", *kids)

        t = rec(-N, N, -N, N, 0)
        if t is None:
            return None
        trees.append(t)
    cert = _compact(Certificate(verts, trees, count))
    return cert if check(cert) else None


def _compact(c: Certificate) -> Certificate:
    used: dict[int, int] = {}

    def walk(t):
        if t[0] == "split":
            return ("split", *[walk(x) for x in t[1:]])
        return (t[0], *[used.setdefault(k, len(used)) for k in t[1:]])
    trees = [walk(t) for t in c.trees]
    return Certificate([c.verts[k] for k in used], trees, c.leaves)


def check(c: Certificate) -> bool:
    """Exact integer re-check; same algorithm as `ToyCert.check` in Lean."""
    def chk(vs, t, a0, a1, b0, b1):
        if t[0] == "split":
            m, n = (a0 + a1) // 2, (b0 + b1) // 2
            return (chk(vs, t[1], a0, m, b0, n) and chk(vs, t[2], a0, m, n, b1)
                    and chk(vs, t[3], m, a1, b0, n) and chk(vs, t[4], m, a1, n, b1))
        if not (0 <= t[1] < len(vs) and 0 <= t[2] < len(vs)):
            return False
        w = [p - q for p, q in zip(vs[t[1]], vs[t[2]])]
        lo = w[0] * N + min(w[1] * a0, w[1] * a1) + min(w[2] * b0, w[2] * b1)
        hi = w[0] * N + max(w[1] * a0, w[1] * a1) + max(w[2] * b0, w[2] * b1)
        if t[0] == "long":
            return H2 * (N * N + max(a0 * a0, a1 * a1) + max(b0 * b0, b1 * b1)) < _q(lo, hi)
        k = sum(x * x for x in w) - D2
        return k >= 0 and max(lo * lo, hi * hi) < k * (N * N + _q(a0, a1) + _q(b0, b1))
    return all(chk([tuple(p[(k + s) % 3] for k in range(3)) for p in c.verts], c.trees[s], -N, N, -N, N)
               for s in range(3))


def to_lean(name: str, c: Certificate) -> str:
    def s(t):
        if t[0] == "split":
            return ".split " + " ".join(f"({s(x)})" for x in t[1:])
        return f".{t[0]} {t[1]} {t[2]}"
    vs = ",".join(f"⟨{a},{b},{d}⟩" for a, b, d in c.verts)
    return (f"def {name}_v : List V := [{vs}]\n"
            f"theorem {name}_cannot_fit : CannotFit {name}_v :=\n  check_sound (c0 := {s(c.trees[0])})\n"
            f"    (c1 := {s(c.trees[1])})\n    (c2 := {s(c.trees[2])}) (by decide +kernel)\n"
            f"#print axioms {name}_cannot_fit\n")

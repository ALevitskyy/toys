"""Untrusted search for collision-free-motion certificates; format and proof in lean/Motion*.lean.

All numbers are integers in micrometres. `chk` mirrors the Lean checker exactly.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import trimesh

LEAF_DIRS = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)


def to_um(m: trimesh.Trimesh) -> np.ndarray:
    """(n,3,3) integer triangles."""
    return np.round(np.asarray(m.triangles) * 1000).astype(np.int64)


def order(tris: np.ndarray) -> np.ndarray:
    """Arrange triangles so that halving the list again and again gives spatially compact groups."""
    cen = tris.sum(1)
    out = np.arange(len(tris))

    def rec(lo, hi):
        if hi - lo < 2:
            return
        c = cen[out[lo:hi]]
        ax = int(np.argmax(c.max(0) - c.min(0)))
        out[lo:hi] = out[lo:hi][np.argsort(c[:, ax], kind="stable")]
        mid = (lo + hi) // 2
        rec(lo, mid)
        rec(mid, hi)
    rec(0, len(tris))
    return tris[out]


@dataclass
class Motion:
    a: np.ndarray            # moving triangles, ordered
    b: np.ndarray            # fixed triangles, ordered
    o: np.ndarray            # start offset
    e: np.ndarray            # end offset
    tokens: list[str]
    leaves: int

    def text(self) -> str:
        num = lambda x: " ".join(map(str, np.asarray(x).reshape(-1).tolist()))  # noqa: E731
        return "\n".join([str(len(self.a)), num(self.a), str(len(self.b)), num(self.b), num(self.o), num(self.e),
                          " ".join(self.tokens)]) + "\n"


def search(a: np.ndarray, b: np.ndarray, o, e, max_nodes: int = 400_000) -> Motion | None:
    a, b = order(a), order(b)
    o, e = np.array(o, np.int64), np.array(e, np.int64)
    tokens: list[str] = []
    nodes = leaves = 0

    def plane(va, vb, d, oo, ee):
        n = np.round(d * 65536).astype(np.int64)
        top = int((va @ n).max()) + max(int(n @ oo), int(n @ ee))
        bot = int((vb @ n).min())
        return (n, bot) if top < bot else None

    def separate(va, vb, oo, ee):
        lo, hi = va.min(0) + np.minimum(oo, ee), va.max(0) + np.maximum(oo, ee)
        blo, bhi = vb.min(0), vb.max(0)
        gaps = np.array([blo - hi, lo - bhi])
        side, ax = np.unravel_index(int(gaps.argmax()), gaps.shape)
        if gaps[side, ax] > 0:
            d = np.zeros(3)
            d[ax] = 1.0 if side == 0 else -1.0
            return plane(va, vb, d, oo, ee)
        # Gilbert's algorithm: shortest vector between the hulls of the swept A and of B
        sa = np.concatenate([va + oo, va + ee]).astype(float)
        fb = vb.astype(float)
        w = fb.mean(0) - sa.mean(0)
        for _ in range(30):
            n = np.linalg.norm(w)
            if n < 1e-6:
                return None
            d = w / n
            pa, pb = sa @ d, fb @ d
            ia, ib = int(pa.argmax()), int(pb.argmin())
            if pa[ia] < pb[ib] - 2:
                got = plane(va, vb, d, oo, ee)
                if got:
                    return got
            s = fb[ib] - sa[ia]
            diff = w - s
            den = diff @ diff
            if den < 1e-9:
                return None
            t = np.clip((w @ diff) / den, 0, 1)
            if t < 1e-9:
                return None
            w = w - t * diff
        return None

    def sat(t, u, oo, ee):
        """Separating-axis test, complete for a swept triangle (a prism) against a triangle."""
        ea = [*(np.roll(t, -1, axis=0) - t).astype(float), (ee - oo).astype(float)]
        eb = list((np.roll(u, -1, axis=0) - u).astype(float))
        pairs = [(x, y) for i, x in enumerate(ea) for y in ea[i + 1:]] + [(x, y) for x in ea for y in eb]
        pairs += [(eb[0], eb[1])]
        normals = [np.cross(x, y) for x, y in pairs]
        normals += [np.cross(n, y) for n in normals for y in ea + eb]        # coplanar configurations
        best = None
        for n in normals:
            ln = np.linalg.norm(n)
            if ln < 1e-9:
                continue
            for d in (n / ln, -n / ln):
                gap = (u @ d).min() - (t @ d).max() - max(oo @ d, ee @ d)
                if best is None or gap > best[0]:
                    best = (gap, d)
        return plane(t, u, best[1], oo, ee) if best and best[0] > 0 else None

    def rec(al, ah, bl, bh, oo, ee, tdepth):
        nonlocal nodes, leaves
        nodes += 1
        if nodes > max_nodes:
            return False
        ta, tb = a[al:ah], b[bl:bh]
        va, vb = ta.reshape(-1, 3), tb.reshape(-1, 3)
        got = separate(va, vb, oo, ee)
        if got:
            n, c = got
            tokens.append(f"s {n[0]} {n[1]} {n[2]} {c}")
            leaves += 1
            return True
        da, db = np.ptp(va, axis=0).max(), np.ptp(vb, axis=0).max()
        if ah - al > 1 and (da >= db or bh - bl == 1):
            mid = (al + ah) // 2
            tokens.append(f"a {mid - al}")
            return rec(al, mid, bl, bh, oo, ee, tdepth) and rec(mid, ah, bl, bh, oo, ee, tdepth)
        if bh - bl > 1:
            mid = (bl + bh) // 2
            tokens.append(f"b {mid - bl}")
            return rec(al, ah, bl, mid, oo, ee, tdepth) and rec(al, ah, mid, bh, oo, ee, tdepth)
        got = sat(ta[0], tb[0], oo, ee)
        if got:
            n, c = got
            tokens.append(f"s {n[0]} {n[1]} {n[2]} {c}")
            leaves += 1
            return True
        if tdepth < 12 and not ((oo + ee) % 2).any():
            m = (oo + ee) // 2
            tokens.append(f"t {m[0]} {m[1]} {m[2]}")
            return rec(al, ah, bl, bh, oo, m, tdepth + 1) and rec(al, ah, bl, bh, m, ee, tdepth + 1)
        return False

    if not rec(0, len(a), 0, len(b), o, e, 0):
        return None
    return Motion(a, b, o, e, tokens, leaves)


def chk(m: Motion) -> bool:
    it = iter(" ".join(m.tokens).split())

    def rec(a, b, o, e):
        k = next(it)
        if k == "s":
            n = np.array([int(next(it)) for _ in range(3)])
            c = int(next(it))
            pa = a.reshape(-1, 3) @ n
            return bool((pa + n @ o < c).all() and (pa + n @ e < c).all() and (b.reshape(-1, 3) @ n >= c).all())
        if k == "a":
            i = int(next(it))
            x = rec(a[:i], b, o, e)
            return rec(a[i:], b, o, e) and x
        if k == "b":
            i = int(next(it))
            x = rec(a, b[:i], o, e)
            return rec(a, b[i:], o, e) and x
        mid = np.array([int(next(it)) for _ in range(3)])
        if (2 * mid != o + e).any():
            return False
        x = rec(a, b, o, mid)
        return rec(a, b, mid, e) and x
    return rec(m.a, m.b, m.o, m.e)


# ---- turns about a line parallel to y (lean/MotionCheck.lean `chkTurn`) --------------------------------------------
@dataclass
class Turning:
    a: np.ndarray            # moving triangles, ordered, micrometres
    b: np.ndarray            # fixed triangles, ordered
    turn: tuple              # (cx, cz, tn, td, cn, sn, d)
    tokens: list[str]
    leaves: int

    def text(self) -> str:
        num = lambda x: " ".join(map(str, np.asarray(x).reshape(-1).tolist()))  # noqa: E731
        return "\n".join(["turn " + " ".join(map(str, self.turn)), str(len(self.a)), num(self.a), str(len(self.b)), num(self.b),
                          " ".join(self.tokens)]) + "\n"


def turn_params(cx_um: int, cz_um: int, degrees: float, d: int = 100_000, td: int = 1_000_000):
    """Bounds for a turn of up to `degrees` (rounded up): cos >= cn/d, sin <= sn/d, exactly as the checker demands."""
    import math
    tn = math.ceil(math.radians(degrees) * td)
    cn = (d * (2 * td * td - tn * tn)) // (2 * td * td)
    sn = -(-tn * d // td)
    return (cx_um, cz_um, tn, td, cn, sn, d)


def corners(t: np.ndarray, r) -> np.ndarray:
    """Corner images (scaled by d) of every vertex of triangles t: shape (n, 12, 3), exact integers."""
    cx, cz, _, _, cn, sn, d = r
    v = t.reshape(-1, 3).astype(object)
    out = []
    for a, b in ((cn, 0), (d, 0), (cn, sn), (d, sn)):
        out.append(np.stack([d * cx + a * (v[:, 0] - cx) + b * (v[:, 2] - cz), d * v[:, 1], d * cz + a * (v[:, 2] - cz) - b * (v[:, 0] - cx)], 1))
    return np.stack(out, 1).reshape(len(t), 12, 3) if len(t) else np.zeros((0, 12, 3), object)


def search_turn(a: np.ndarray, b: np.ndarray, r, max_nodes: int = 400_000) -> Turning | None:
    """Certificate that `a`, turning by up to the angle in `r`, never touches `b`: planes with every corner image of a
    group of moving triangles below, and the (scaled) fixed triangles on or above. Splits groups until planes are found."""
    a, b = order(a), order(b)
    d = r[6]
    ca = corners(a, r)
    fb = b.astype(object) * d
    tokens: list[str] = []
    nodes = leaves = 0

    def plane(pa, pb, dirn):
        n = [int(x) for x in np.round(dirn * 65536)]
        top = max(n[0] * p[0] + n[1] * p[1] + n[2] * p[2] for p in pa)
        bot = min(n[0] * p[0] + n[1] * p[1] + n[2] * p[2] for p in pb)
        return (n, bot) if top < bot else None

    def separate(pa, pb):
        fa, fbb = pa.astype(float), pb.astype(float)
        lo, hi, blo, bhi = fa.min(0), fa.max(0), fbb.min(0), fbb.max(0)
        gaps = np.array([blo - hi, lo - bhi])
        side, ax = np.unravel_index(int(gaps.argmax()), gaps.shape)
        if gaps[side, ax] > 0:
            dv = np.zeros(3)
            dv[ax] = 1.0 if side == 0 else -1.0
            got = plane(pa, pb, dv)
            if got:
                return got
        w = fbb.mean(0) - fa.mean(0)
        for _ in range(60):
            nrm = np.linalg.norm(w)
            if nrm < 1e-6:
                return None
            dv = w / nrm
            qa, qb = fa @ dv, fbb @ dv
            ia, ib = int(qa.argmax()), int(qb.argmin())
            if qa[ia] < qb[ib]:
                got = plane(pa, pb, dv)
                if got:
                    return got
            s_ = fbb[ib] - fa[ia]
            diff = w - s_
            den = diff @ diff
            if den < 1e-9:
                return None
            t = np.clip((w @ diff) / den, 0, 1)
            if t < 1e-12:
                return None
            w = w - t * diff
        return None

    def rec(al, ah, bl, bh):
        nonlocal nodes, leaves
        nodes += 1
        if nodes > max_nodes:
            return False
        pa, pb = ca[al:ah].reshape(-1, 3), fb[bl:bh].reshape(-1, 3)
        got = separate(pa, pb)
        if got:
            n, c = got
            tokens.append(f"s {n[0]} {n[1]} {n[2]} {c}")
            leaves += 1
            return True
        da, db = np.ptp(pa.astype(float), axis=0).max(), np.ptp(pb.astype(float), axis=0).max()
        if ah - al > 1 and (da >= db or bh - bl == 1):
            mid = (al + ah) // 2
            tokens.append(f"a {mid - al}")
            return rec(al, mid, bl, bh) and rec(mid, ah, bl, bh)
        if bh - bl > 1:
            mid = (bl + bh) // 2
            tokens.append(f"b {mid - bl}")
            return rec(al, ah, bl, mid) and rec(al, ah, mid, bh)
        got = sat(pa, pb)
        if got:
            n, c = got
            tokens.append(f"s {n[0]} {n[1]} {n[2]} {c}")
            leaves += 1
            return True
        return False

    def sat(pa, pb):
        """One moving triangle (its 12 corner images) against one fixed triangle: try the normals of every pair of edges."""
        P, Q = pa.astype(float), pb.astype(float)
        tri = [P[k * 3:(k + 1) * 3] for k in range(4)] + [Q]
        edges = [t[(m + 1) % 3] - t[m] for t in tri for m in range(3)] + [P[x] - P[y] for x in range(12) for y in range(x)]
        best = None
        for i, e1 in enumerate(edges):
            for e2 in edges[i + 1:]:
                nn = np.cross(e1, e2)
                ln = np.linalg.norm(nn)
                if ln < 1e-9:
                    continue
                for dv in (nn / ln, -nn / ln):
                    gap = (Q @ dv).min() - (P @ dv).max()
                    if best is None or gap > best[0]:
                        best = (gap, dv)
        return plane(pa, pb, best[1]) if best and best[0] > 0 else None

    if not rec(0, len(a), 0, len(b)):
        return None
    return Turning(a, b, r, tokens, leaves)

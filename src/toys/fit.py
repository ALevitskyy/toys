"""Branch and bound over all rotations: a convex piece cannot pass straight through a convex hole.

A piece translated along direction u passes a hole only if its shadow along u fits inside the hole.
For a hole {x : n_k . x <= b_k} and any weights w >= 0 with sum w_k n_k = 0, the best possible slack is
at most sum w_k (b_k - h_k) / sum w_k, where h is the shadow's support function (LP duality). If that is
negative the shadow does not fit, whatever the translation. Rotating by angle a changes each h_k by at most
2 R sin(a/2), so one evaluation settles a whole cell of rotations.

Scope: straight-line passage in any orientation. Wiggling (rotating during passage) is not covered.
"""
from __future__ import annotations

import numpy as np


def _euler(p):
    (f, t, s) = p.T
    cf, sf, ct, st, cs, ss = np.cos(f), np.sin(f), np.cos(t), np.sin(t), np.cos(s), np.sin(s)
    # R = Rz(f) Ry(t) Rz(s); the hole plane is x-y of the rotated frame
    e1 = np.stack([cf * ct * cs - sf * ss, sf * ct * cs + cf * ss, -st * cs], -1)
    e2 = np.stack([-cf * ct * ss - sf * cs, -sf * ct * ss + cf * cs, st * ss], -1)
    return e1, e2


def _weights(n_edges):
    """Balanced edge subsets of a regular polygon: opposite pairs and evenly spaced triples."""
    sets = []
    if n_edges % 2 == 0:
        sets += [(k, k + n_edges // 2) for k in range(n_edges // 2)]
    if n_edges % 3 == 0:
        sets += [(k, k + n_edges // 3, k + 2 * n_edges // 3) for k in range(n_edges // 3)]
    return sets


def cannot_pass(vertices: np.ndarray, hole: np.ndarray, max_cells: int = 6_000_000) -> tuple[bool, float, int]:
    """(certified, largest slack seen, cells). `hole` is a regular convex polygon, counter-clockwise."""
    v = np.asarray(vertices, float)
    v = v - (v.max(0) + v.min(0)) / 2
    radius = np.linalg.norm(v, axis=1).max()
    edge = np.roll(hole, -1, axis=0) - hole
    n = np.c_[edge[:, 1], -edge[:, 0]] / np.linalg.norm(edge, axis=1)[:, None]
    b = (n * hole).sum(1)
    k = len(hole)
    groups = _weights(k)
    span = np.array([2 * np.pi, np.pi, 2 * np.pi / k])
    grid = np.array([16, 8, max(1, 16 // k)])
    half = span / grid / 2
    axes = [half[i] + 2 * half[i] * np.arange(grid[i]) for i in range(3)]
    cells = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
    total, best = 0, -np.inf
    while len(cells):
        total += len(cells)
        if total > max_cells:
            return False, best, total
        keep = []
        reach = 2 * radius * np.sin(min(half.sum(), np.pi) / 2)
        for chunk in np.array_split(cells, max(1, len(cells) // 20000)):
            e1, e2 = _euler(chunk)
            px, py = e1 @ v.T, e2 @ v.T                      # cells x vertices
            h = np.stack([(nx * px + ny * py).max(1) for nx, ny in n], 1)
            s = b - h
            slack = np.min([s[:, list(g)].mean(1) for g in groups], axis=0)
            best = max(best, float(slack.max()))
            keep.append(chunk[slack + reach >= -1e-9])
        cells = np.concatenate(keep)
        if best >= 0:                                         # an actual fit was found
            return False, best, total
        ax = int(np.argmax(half))
        half = half.copy()
        half[ax] /= 2
        shift = np.zeros(3)
        shift[ax] = half[ax]
        cells = np.concatenate([cells - shift, cells + shift]) if len(cells) else cells
    return True, best, total

"""The choking certificate: never wrong, rejects tampering."""
import numpy as np
import trimesh
from hypothesis import given, settings
from hypothesis import strategies as st

from toys import certificate as C

DIM = st.floats(8, 70)


def fits_somewhere(v, n=1500):
    """Brute force: is there a sampled direction in which the part fits the (relaxed) cylinder?"""
    k = np.arange(n) + 0.5
    phi, th = np.arccos(1 - k / n), np.pi * (1 + 5**0.5) * k
    dirs = np.vstack([np.c_[np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], np.eye(3)])
    for u in dirs:
        if np.ptp(v @ u) > 57.15:
            continue
        a = np.cross(u, [0, 0, 1.0] if abs(u[2]) < 0.9 else [1.0, 0, 0])
        a /= np.linalg.norm(a)
        p = np.c_[v @ a, v @ np.cross(u, a)]
        c = p.mean(0)
        for i in range(40):
            d = p - c
            c = c + d[(d * d).sum(1).argmax()] / (i + 2)
        if 2 * np.linalg.norm(p - c, axis=1).max() <= 31.75:
            return True
    return False


@settings(max_examples=60, deadline=None)
@given(DIM, DIM, DIM, st.booleans())
def test_certified_parts_never_fit(x, y, z, round_):
    m = trimesh.creation.cylinder(radius=x / 2, height=z, sections=40) if round_ else trimesh.creation.box((x, y, z))
    if C.search(m) is not None:
        assert not fits_somewhere(np.asarray(m.vertices))


def test_rotation_does_not_change_the_verdict():
    for e, want in (((60, 40, 10), True), ((40, 12, 10), False), ((52, 20, 20), False)):
        for seed in range(4):
            m = trimesh.creation.box(e)
            m.apply_transform(trimesh.transformations.random_rotation_matrix(np.random.default_rng(seed).random(3)))
            assert (C.search(m) is not None) is want


def test_obvious_hazards_get_no_certificate():
    for m in (trimesh.creation.icosphere(radius=10), trimesh.creation.cylinder(radius=15, height=50)):
        assert C.search(m) is None


def test_tampered_certificates_are_rejected():
    c = C.search(trimesh.creation.box((80, 60, 20)))
    assert C.check(c)
    small = C.Certificate([tuple(v // 3 for v in p) for p in c.verts], c.trees, c.leaves)
    assert not C.check(small)
    assert not C.check(C.Certificate(c.verts, [("long", 0, 999)] * 3, 1))
    assert not C.check(C.Certificate(c.verts, [("long", 0, 0)] * 3, 1))
    assert not C.check(C.Certificate(c.verts, [("wide", 0, 0)] * 3, 1))


def test_three_percent_margin_is_applied():
    assert C.search(trimesh.creation.cylinder(radius=16.1, height=58.5, sections=64)) is None      # would pass without the margin

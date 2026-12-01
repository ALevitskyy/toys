"""Lean must accept true claims and reject false ones."""
import subprocess

import numpy as np
import pytest
import trimesh

from toys import certificate, checks, lean, motion
from toys.templates import TEMPLATES

pytestmark = pytest.mark.skipif(not lean.available(), reason="Lean not set up")


@pytest.fixture(scope="module", autouse=True)
def built():
    lean.build()


def choking(tmp_path, certs, plan=("a",), parts=("a",)):
    return lean.check_choking(certs, tmp_path, list(plan), list(parts))


def test_accepts_a_true_claim(tmp_path):
    ok, plan, log = choking(tmp_path, {"a": certificate.search(trimesh.creation.box((80, 60, 20)))})
    assert ok == {"a"} and plan, log


@pytest.mark.parametrize("kind", ["shrunk", "empty", "index", "self"])
def test_rejects_false_choking_claims(tmp_path, kind):
    c = certificate.search(trimesh.creation.box((80, 60, 20)))
    bad = {"shrunk": certificate.Certificate([tuple(v // 4 for v in p) for p in c.verts], c.trees, c.leaves),
           "empty": certificate.Certificate([], c.trees, c.leaves),
           "index": certificate.Certificate(c.verts, [("wide", 0, 99)] * 3, 3),
           "self": certificate.Certificate(c.verts, [("wide", 1, 1)] * 3, 3)}[kind]
    assert choking(tmp_path, {"a": bad})[0] == set()


def test_one_bad_part_does_not_hide_behind_a_good_one(tmp_path):
    good = certificate.search(trimesh.creation.box((80, 60, 20)))
    bad = certificate.Certificate([(0, 0, 0)] * 8, good.trees, good.leaves)
    assert choking(tmp_path, {"a": good, "b": bad}, "ab", "ab")[0] == set()


def test_rejects_incomplete_plans(tmp_path):
    c = {"a": certificate.search(trimesh.creation.box((80, 60, 20)))}
    assert choking(tmp_path, c, ["a"], ["a", "b"])[1] is False
    assert choking(tmp_path, c, ["a", "a"], ["a", "b"])[1] is False


def exe(tmp_path, m):
    f = tmp_path / "x.motion"
    f.write_text(m.text() if isinstance(m, motion.Motion) else m, encoding="ascii")
    r = subprocess.run([str(lean.LEAN_DIR / ".lake/build/bin" / f"motioncheck{lean.EXE}"), str(f)], capture_output=True, text=True)
    return r.stdout.split()[0]


def boxes(dx):
    a, b = trimesh.creation.box((10, 10, 10)), trimesh.creation.box((10, 10, 10))
    b.apply_translation((dx, 0, 0))
    return motion.to_um(a), motion.to_um(b)


def test_motion_accepts_a_clear_path_and_python_agrees(tmp_path):
    m = motion.search(*boxes(12), (0, 0, 0), (0, 0, 50000))
    assert motion.chk(m) and exe(tmp_path, m) == "ACCEPT"


def test_no_certificate_for_a_blocked_path():
    assert motion.search(*boxes(12), (0, 0, 0), (30000, 0, 0)) is None
    assert motion.search(*boxes(12), (0, 0, 0), (4000, 0, 0)) is None
    assert motion.search(*boxes(5), (0, 0, 0), (0, 0, 50000)) is None            # already overlapping


@pytest.mark.parametrize("kind", ["longer path", "other path", "moved obstacle", "plane shifted", "truncated", "extra", "garbage"])
def test_motion_rejects_tampering(tmp_path, kind):
    a, b = boxes(12)
    m = motion.search(a, b, (0, 0, 0), (0, 0, 50000))
    text = m.text()
    if kind == "longer path":
        m.e = np.array([30000, 0, 0])
        text = m.text()
    elif kind == "other path":
        m.e = np.array([0, 0, 50000]) + np.array([2500, 0, 0])
        text = m.text()
    elif kind == "moved obstacle":
        m.b = m.b - np.array([4000, 0, 0])
        text = m.text()
    elif kind == "plane shifted":
        head, toks = text.rsplit("\n", 2)[0], m.tokens[0].split()
        toks[-1] = str(int(toks[-1]) + 10**9)
        text = head + "\n" + " ".join(toks) + "\n"
    elif kind == "truncated":
        text = text[: len(text) // 2]
    elif kind == "extra":
        text += " 5"
    elif kind == "garbage":
        text = "hello"
    assert exe(tmp_path, text) in ("REJECT", "ERROR")


def test_real_toy_reaches_level_p(tmp_path):
    t = TEMPLATES["interlocking-discs"]
    a = t.build(t.Params())
    rep, certs = checks.run(a, t.id, {})
    rep = lean.upgrade(rep, a, certs, tmp_path)
    assert all(r.level == "P" for r in rep.results if r.check in ("SF1", "SF3", "AS2", "AS3"))


def test_lean_rejection_fails_the_report(tmp_path):
    t = TEMPLATES["interlocking-discs"]
    a = t.build(t.Params())
    rep, certs = checks.run(a, t.id, {})
    forged = {k: certificate.Certificate([tuple(v // 4 for v in p) for p in c.verts], c.trees, c.leaves) for k, c in certs.items()}
    rep = lean.upgrade(rep, a, forged, tmp_path, with_motion=False)
    assert rep.verdict == "fail" and any("Lean rejected" in r.explanation for r in rep.results)


def test_proofs_contain_no_shortcuts():
    for f in lean.LEAN_DIR.glob("*.lean"):
        text = f.read_text(encoding="utf8")
        for word in ("sorry", "axiom ", "native_decide", "unsafe", "implemented_by", "@[extern"):
            assert word not in text, (f.name, word)

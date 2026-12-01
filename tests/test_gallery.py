"""Saved versions, critiques, picks."""
import json

import pytest

from toys import dossier, gallery


def critique(score, sev="minor", left=1.0):
    return {"first_impression": "ok", "scores": {k: score for k in gallery.WEIGHTS}, "strengths": [], "would_regret": "x", "best_next_step": "y",
            "remaining_gain": left, "cannot_tell": [], "new_lessons": [], "issues": [{"severity": sev, "area": "look", "what": "w", "change": "c", "gain": 1}]}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(gallery, "HOME", tmp_path / "g")
    monkeypatch.setattr(gallery, "CALIBRATION", tmp_path / "c" / "cal.jsonl")
    for it, name, s in ((1, "a", 5), (1, "b", 7), (2, "a", 8), (2, "b", 6)):
        d = gallery.save("wall", it, name, "t", {"x": 1}, name, {"verdict": "pass"}, "brief")
        gallery.add_critique(d, critique(s))


def test_weights_sum_to_one():
    assert abs(sum(gallery.WEIGHTS.values()) - 1) < 1e-9


def test_versions_are_never_overwritten():
    with pytest.raises(ValueError):
        gallery.save("wall", 1, "a", "t", {}, "", {}, "")


def test_blocker_caps_the_score():
    assert gallery.overall(critique(9)) == 9
    assert gallery.overall(critique(9, "blocker")) == 4


def test_bad_critiques_are_refused():
    d = gallery.find("i01/a")["dir"]
    for change in ({"scores": {"look": 11}}, {"issues": [{"severity": "huge", "what": "x", "change": "y"}]}, {"issues": [{"severity": "minor"}]}):
        with pytest.raises(ValueError):
            gallery.add_critique(d, {**critique(5), **change})
    with pytest.raises(ValueError):
        gallery.add_critique(d, {"scores": {}})


def test_best():
    assert [gallery.ref(v) for v in gallery.best("wall")] == ["wall/i01/b", "wall/i02/a"]
    assert [gallery.ref(v) for v in gallery.best("wall", "design")] == ["wall/i02/a", "wall/i01/b"]


def test_several_critics_are_averaged():
    d = gallery.find("i01/a")["dir"]
    gallery.add_critique(d, critique(7))
    assert gallery.find("i01/a")["score"] == 6


def test_find_and_pick():
    assert gallery.find("a")["iteration"] == 2 and gallery.find("wall/i01/b")["score"] == 7
    with pytest.raises(ValueError):
        gallery.find("zebra")
    r = gallery.pick("i02/b", "softer colours")
    assert r["critic_rank"] == 3 and r["critic_best"] == "wall/i02/a"
    gallery.pick("a")
    assert len(gallery.CALIBRATION.read_text().splitlines()) == 2
    assert json.loads((gallery.HOME / "wall" / "picked.json").read_text())["picked"] == "wall/i02/a"


def test_page_escapes_text():
    d = gallery.save("wall", 3, "evil", "t", {}, "<script>alert(1)</script>", {"verdict": "<b>"}, "")
    gallery.add_critique(d, {**critique(5), "first_impression": "<img onerror=x>"})
    html = dossier.page("wall").read_text(encoding="utf8")
    assert "<script" not in html and "<img onerror" not in html and "&lt;script" in html

"""Every template, at its defaults, at parameter extremes, and with many names."""
import pytest
from pydantic import ValidationError

from toys import checks
from toys.names import clean_name
from toys.templates import TEMPLATES

PR1 = ("PR1", "PR1b", "PR1c", "PR2")


def verdict(tid, **kw):
    t = TEMPLATES[tid]
    p = t.Params(**kw)
    rep, _ = checks.run(t.build(p), tid, p.model_dump())
    return rep.verdict, [(r.check, r.subject, r.explanation) for r in rep.results if r.status in ("fail", "unknown")]


CASES = [(tid, {}) for tid in TEMPLATES] + [
    ("interlocking-discs", {"diameter": 68, "thickness": 13.2, "initial": "I"}),
    ("interlocking-discs", {"diameter": 110, "thickness": 20, "clearance": 0.6, "initial": "Ж"}),
    ("ring-stacker", {"rings": 3, "smallest": 76, "step": 6, "height": 16}),
    ("ring-stacker", {"rings": 6, "smallest": 76, "step": 20, "height": 30, "name": "Олександра"}),
    ("ring-stacker", {"name": ""}),
    ("permanence-box", {"ball": 48, "tray": 90, "wall": 3}),
    ("permanence-box", {"ball": 64, "tray": 110, "wall": 4, "name": "Ізабель"}),
    ("shape-sorter", {"circle": 48, "square": 40, "triangle": 56, "length": 50, "play": 0.6}),
    ("shape-sorter", {"name": "Анна-Марія"}),
    ("name-puzzle", {"name": "Ізабель"}),
    ("name-puzzle", {"name": "ЇЙЁ"}),
    ("name-puzzle", {"name": "ÄÉÖ"}),
    ("name-puzzle", {"name": "I"}),
    ("name-puzzle", {"name": "Jill", "letter_height": 90}),
]


@pytest.mark.parametrize("tid,kw", CASES, ids=[f"{t}-{i}" for i, (t, _) in enumerate(CASES)])
def test_template_is_safe_or_refuses(tid, kw):
    """Either the parameters are refused up front, or the toy passes. Never a silent bad toy."""
    try:
        v, bad = verdict(tid, **kw)
    except ValidationError:
        return
    assert v == "pass", bad


@pytest.mark.parametrize("name", ["Isabel", "ISABEL", "Ізабель", "Max", "Zoë", "Łucja", "Юлія", "Anna-Maria",
                                  "O'Neill", "Фёдор", "Đorđe"])
def test_names_accepted(name):
    assert clean_name(name) == name


@pytest.mark.parametrize("name", ["R2D2", "太郎", "Ιωάννα", "A😀", "<script>", "a/b", "x‮y"])
def test_names_refused(name):
    with pytest.raises(ValueError):
        clean_name(name)


@pytest.mark.parametrize("ch", list("ABCDEFGHIJKLMNOPQRSTUVWXYZАБВГҐДЕЄЁЖЗИІЇЙКЛМНОПРСТУФХЦЧШЩЬЮЯЭЫЪ"))
def test_every_letter_is_one_safe_piece(ch):
    t = TEMPLATES["name-puzzle"]
    a = t.build(t.Params(name=ch))
    letter = a.parts[-1]
    assert letter.mesh.is_volume and letter.mesh.body_count == 1
    assert all(c is not None for c in checks.certificates(a).values())


def test_name_too_long_is_refused_with_a_reason():
    t = TEMPLATES["ring-stacker"]
    with pytest.raises(ValueError, match="too long to engrave"):
        t.build(t.Params(name="Wilhelmina Maximiliana", rings=3, smallest=76, step=6))
    with pytest.raises(ValidationError):
        TEMPLATES["name-puzzle"].Params(name="Maximilianaaa")


def test_unknown_parameter_is_refused():
    with pytest.raises(ValidationError):
        TEMPLATES["ring-stacker"].Params(safety_off=True)

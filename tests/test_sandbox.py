"""The design sandbox: honest designs work; hostile ones get nothing."""
import pytest

from toys import ROOT, checks, sandbox

pytestmark = pytest.mark.skipif(not sandbox.available(), reason="sandbox not set up")

GOOD = '''
from build123d import Box, Align
def build():
    b = Box(70, 70, 20, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return Toy("block", [Part("block", b)], [Step("block", hint="Here it is.")], 12)
'''
WRAP = GOOD.replace("def build():", "def build():\n    {}\n")


def leak(code):
    """Run `code` (which sets `x`), return the text it managed to smuggle out through the toy's notes."""
    src = GOOD.replace("12)", "12, notes=[str(x)])").replace("def build():", "def build():\n" + "\n".join(
        "    " + line for line in code.splitlines()))
    return sandbox.run(src).notes[0]


TRY = "try:\n    x = {}\nexcept BaseException as e:\n    x = 'BLOCKED ' + type(e).__name__"


def test_good_design_is_checked_like_any_other():
    a = sandbox.run(GOOD)
    rep, _ = checks.run(a, "free-form", {})
    assert rep.verdict == "pass"


@pytest.mark.parametrize("name,expr", {
    "windows drive": "__import__('os').listdir('/mnt/c')",
    "project files": f"open('{sandbox.wsl_path(ROOT)}/PLAN.md').read()",
    "wsl home": "__import__('os').listdir('/root')",
    "passwd": "open('/etc/passwd').read()",
    "network": "__import__('socket').create_connection(('1.1.1.1', 53), 3)",
    "dns": "__import__('socket').getaddrinfo('example.com', 80)",
    "write to environment": f"open('{sandbox.wsl_path(sandbox.LINUX)}/venv/evil.py', 'w')",
    "write to runner": "open('/job/run.py', 'w')",
    "windows program": "__import__('subprocess').run(['/mnt/c/Windows/System32/cmd.exe', '/c', 'ver'], check=True)",
    "mount": "__import__('subprocess').run(['mount', '-t', 'tmpfs', 'x', '/usr'], check=True, capture_output=True)",
}.items())
def test_escape_attempts_are_blocked(name, expr):
    assert leak(TRY.format(expr)).startswith("BLOCKED"), name


def test_environment_is_empty():
    env = leak("import os\nx = sorted(os.environ)")
    assert "PATH" in env and not any(k in env for k in ("USER", "WSL", "ANTHROPIC", "TOKEN", "KEY"))


def test_only_one_network_interface():
    assert leak("import os\nx = [l.split(':')[0].strip() for l in open('/proc/net/dev') if ':' in l]") == "['lo']"


def test_infinite_loop_is_stopped():
    with pytest.raises(sandbox.SandboxError):
        sandbox.run(WRAP.format("while True: pass"), timeout=12)


def test_memory_bomb_is_stopped():
    with pytest.raises(sandbox.SandboxError):
        sandbox.run(WRAP.format("x = bytearray(20_000_000_000)"), timeout=60)


def test_errors_come_back_readable():
    with pytest.raises(sandbox.SandboxError, match="ZeroDivisionError"):
        sandbox.run(WRAP.format("1/0"))


BASE = {"ok": True, "name": "x", "age_months": 12, "notes": [], "steps": [],
        "parts": [{"id": "a", "colour": "#aabbcc", "is_ball": False, "supports_ok": False,
                   "pose": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]],
                   "v": [[0, 0, 0], [9, 0, 0], [0, 9, 0], [0, 0, 9]], "f": [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]}]}


@pytest.mark.parametrize("patch", [
    {"id": "../../evil"}, {"id": "A B"}, {"colour": "red; rm"}, {"v": [[0, 0, float("nan")]] * 4}, {"v": [[1e9, 0, 0]] * 4},
    {"f": [[0, 1, 99]] * 4}, {"f": []}, {"v": "x"}, {"pose": [[2, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]},
    {"pose": [[-1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]}, {"pose": 5}])
def test_malformed_results_are_refused(patch):
    part = {**BASE["parts"][0], **patch}
    with pytest.raises(sandbox.SandboxError):
        sandbox.parse({**BASE, "parts": [part]})


@pytest.mark.parametrize("bad", [[], 5, None, {"ok": True}, {**BASE, "age_months": 1}, {**BASE, "parts": []},
                                 {**BASE, "steps": [{"part": "a", "removal": [[0, 0, 0]], "hint": "", "held": None}]}])
def test_malformed_toys_are_refused(bad):
    with pytest.raises(sandbox.SandboxError):
        sandbox.parse(bad)

"""Sabotage the checks one at a time, in a scratch copy, and see whether the test suite notices.
A surviving mutant means a check could silently break. Usage: python scripts/mutation_audit.py [number ...]"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M = [  # file, original, sabotaged
    ("certificate.py", "return k >= 0 and max(lo * lo, hi * hi) < k", "return max(lo * lo, hi * hi) < abs(k) + 10**30 + k"),
    ("certificate.py", "D2 = 31750**2", "D2 = 25000**2"),
    ("certificate.py", "H2 = 57150**2", "H2 = 45000**2"),
    ("certificate.py", "MARGIN = 0.97", "MARGIN = 1.00"),
    ("certificate.py", "if not (0 <= t[1] < len(vs) and 0 <= t[2] < len(vs)):", "if False:"),
    ("checks.py", "bodies = p.mesh.split(only_watertight=False)", "bodies = [p.mesh]"),
    ("checks.py", "res += check_choking(certs)", "pass"),
    ("checks.py", "ok = m.is_watertight and m.is_winding_consistent and m.volume > 0", "ok = True"),
    ("checks.py", "m.body_count == 1, \"C\"", "True, \"C\""),
    ("checks.py", "bool(fits), \"C\"", "True, \"C\""),
    ("checks.py", "if p.is_ball or looks_round(m):", "if p.is_ball:"),
    ("checks.py", "if p.is_ball or looks_round(m):", "if False:"),
    ("checks.py", "\"pass\" if worst < 1.5 else \"fail\"", "\"pass\""),
    ("checks.py", "if total > 1.0:", "if False:"),
    ("checks.py", ".offset(-half - 0.01, JoinType.Miter)", ""),
    ("checks.py", "closed = layers[-1].offset(half, JoinType.Miter)", "closed = layers[-1].offset(0.0, JoinType.Miter)"),
    ("checks.py", "sum(b.area() for b in bad)", "0.0"),
    ("checks.py", "bool(stable and contact >= need)", "True"),
    ("checks.py", "f >= s[\"point_fill_fail\"], \"C\"", "True, \"C\""),
    ("checks.py", "if over > 1e-3:", "if False:"),
    ("checks.py", "worst[0] >= lim[\"min_gap\"], \"C\"", "True, \"C\""),
    ("checks.py", "ok = sorted(order) == sorted(mans) and len(set(order)) == len(order)", "ok = set(order) <= set(mans)"),
    ("checks.py", "free = fine and bool(s.removal)", "free = True"),
    ("checks.py", "far <= s.held, \"C\"", "True, \"C\""),
    ("checks.py", "t += max(step, 1e-6)", "t += 5.0"),
    ("checks.py", "bound = [b - step for b in bound]", "pass"),
    ("checks.py", "varying == [s.varies], \"C\"", "True, \"C\""),
    ("checks.py", "ok = np.ptp(steps) < 1e-6 and steps.min() >= s.min_step", "ok = True"),
    ("checks.py", "verdict = \"pass\" if all(r.status in (\"pass\", \"warn\") for r in res) else \"fail\"", "verdict = \"pass\""),
    ("checks.py", "if lo <= d <= hi:", "if False:"),
    ("fit.py", "reach = 2 * radius * np.sin(min(half.sum(), np.pi) / 2)", "reach = -5.0"),
    # ("fit.py", "if best >= 0:", "if False:") is not listed: an early exit for speed; the answer is the same.
    ("fit.py", "keep.append(chunk[slack + reach >= -1e-9])", "keep.append(chunk[slack >= 1e9])"),
    ("checks.py", "status in (\"pass\", \"warn\") for r in res", "status != \"fail\" for r in res"),
    ("motion.py", "return plane(t, u, best[1], oo, ee) if best and best[0] > 0 else None",
     "return (np.array([1, 0, 0]), 0)"),
    ("names.py", "if not c.isalpha() or script not in (\"LATIN\", \"CYRILLIC\"):", "if False:"),
    ("names.py", "if cap * k < MIN_CAP:", "if False:"),
    ("templates/name_puzzle.py", "return glyph, glyph.convex_hull, True", "return glyph, glyph, False"),
    ("models.py", "validate_default=True, extra=\"forbid\"", "validate_default=True"),
]


def main() -> int:
    survived = []
    with tempfile.TemporaryDirectory(dir=ROOT / ".tools", ignore_cleanup_errors=True) as t:
        w = Path(t)
        for d in ("src", "tests", "assets", "profiles", "lean"):
            shutil.copytree(ROOT / d, w / d, ignore=shutil.ignore_patterns(".lake", "__pycache__"))
        shutil.copy(ROOT / "pyproject.toml", w)
        for name in ("test_interfaces.py", "test_roundtrip.py", "test_sandbox.py", "test_lean.py"):
            (w / "tests" / name).unlink()
        def failures(tests: list[str]) -> int:
            """Number of failed tests; -1 if the run itself broke (which must never count as 'caught')."""
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-n", "10", "-p", "no:cacheprovider", *tests], cwd=w,
                               capture_output=True, text=True, encoding="utf8", errors="replace",
                               env={**os.environ, "PYTHONPATH": str(w / "src")})
            if r.returncode == 0:
                return 0
            m = re.search(r"(\d+) failed", r.stdout)
            return int(m[1]) if m else -1

        fast, slow = ["tests/test_bad_toys.py", "tests/test_certificate.py", "tests/test_pure.py"], ["tests/test_templates.py"]
        if failures(fast) or failures(slow):
            print("the unmodified code does not pass; nothing can be concluded")
            return 2
        print("baseline passes", flush=True)
        only = {int(x) for x in sys.argv[1:]}
        for i, (f, a, b) in enumerate(M):
            if only and i + 1 not in only:
                continue
            src = w / "src" / "toys" / f
            text = src.read_text(encoding="utf8")
            if a not in text:
                print(f"STALE    {f}: {a[:60]}", flush=True)
                survived.append((f, a))
                continue
            src.write_text(text.replace(a, b, 1), encoding="utf8")
            n = failures(fast) or failures(slow)
            src.write_text(text, encoding="utf8")
            print(f"{'caught  ' if n > 0 else 'SURVIVED' if n == 0 else 'BROKEN  '} {i + 1:2d}/{len(M)} {f}: {a[:70]}", flush=True)
            if n <= 0:
                survived.append((f, a))
    n = len(only) or len(M)
    print(f"{n - len(survived)} of {n} sabotages caught")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())

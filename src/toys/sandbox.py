"""Run LLM-written design code in an isolated Linux process.

Isolation is bubblewrap inside WSL: new user, mount, pid, ipc, uts, cgroup and NETWORK namespaces; a read-only
/usr and Python environment; no Windows drives, no home directory, no environment variables, no WSL interop
socket; memory, CPU-time, process and file-size limits; a wall-clock timeout. The result is JSON, validated
here before use. There is deliberately NO fallback that runs the code unsandboxed.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import trimesh

from . import ROOT
from .models import Assembly, Part, Step

LINUX = ROOT / ".tools" / "linux"
RUNNER = Path(__file__).with_name("sandbox_runner.py")
MAX_RESULT = 120_000_000
MAX_PARTS, MAX_TRIS = 60, 400_000
DISTRO = os.environ.get("TOYS_WSL_DISTRO", "archlinux")


class SandboxError(RuntimeError):
    pass


def wsl_path(p: Path) -> str:
    p = p.resolve()
    return f"/mnt/{p.drive[0].lower()}{p.as_posix()[2:]}"


def available() -> bool:
    return (LINUX / "venv").exists() and (LINUX / "py").exists()


def command(job: Path, timeout: int) -> list[str]:
    tools = wsl_path(LINUX)
    limits = ["prlimit", "--as=6000000000", f"--cpu={timeout}", "--nproc=256", "--fsize=200000000", "--core=0"]
    bw = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--uid", "65534", "--gid", "65534",
          "--clearenv", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
          "--symlink", "usr/bin", "/bin", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
          "--ro-bind", f"{tools}/py", f"{tools}/py", "--ro-bind", f"{tools}/venv", f"{tools}/venv",
          "--ro-bind", f"{wsl_path(job)}/design.py", "/job/design.py", "--ro-bind", wsl_path(RUNNER), "/job/run.py",
          "--bind", f"{wsl_path(job)}/out", "/out", "--chdir", "/tmp",
          "--setenv", "HOME", "/tmp", "--setenv", "PATH", "/usr/bin", "--setenv", "OMP_NUM_THREADS", "2",
          "--setenv", "OPENBLAS_NUM_THREADS", "2", "--setenv", "PYTHONDONTWRITEBYTECODE", "1",
          f"{tools}/venv/bin/python", "-I", "/job/run.py"]
    return ["wsl.exe", "-d", DISTRO, "--exec", "timeout", "-k", "5", str(timeout), *limits, *bw]


def run(code: str, timeout: int = 180) -> Assembly:
    if not available():
        raise SandboxError("sandbox not set up; run scripts/setup_sandbox.sh inside WSL")
    if len(code) > 200_000:
        raise SandboxError("design code is too long")
    (ROOT / ".tools" / "jobs").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / ".tools" / "jobs", ignore_cleanup_errors=True) as t:
        job = Path(t)
        (job / "design.py").write_text(code, encoding="utf8", newline="\n")
        (job / "out").mkdir()
        try:
            r = subprocess.run(command(job, timeout), capture_output=True, timeout=timeout + 60)
        except subprocess.TimeoutExpired as e:
            raise SandboxError(f"design timed out after {timeout} s") from e
        f = job / "out" / "result.json"
        if f.is_symlink() or not f.is_file():
            why = "timed out" if r.returncode in (124, 137) else "was stopped or crashed"
            err = (r.stderr or b"").decode("utf8", "replace").replace("\0", "")[-600:]
            raise SandboxError(f"design {why} (exit {r.returncode}) {err}".strip())
        if f.stat().st_size > MAX_RESULT:
            raise SandboxError("design produced too much geometry")
        try:
            j = json.loads(f.read_text(encoding="utf8"))
        except (ValueError, UnicodeDecodeError) as e:
            raise SandboxError("design returned malformed data") from e
    return parse(j)


def _num(x, lo=-5000.0, hi=5000.0) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not lo <= x <= hi:
        raise SandboxError(f"bad number {str(x)[:40]!r}")
    return float(x)


def parse(j) -> Assembly:
    """Everything here came from untrusted code: check types, sizes and ranges."""
    if not isinstance(j, dict):
        raise SandboxError("design returned malformed data")
    if not j.get("ok"):
        raise SandboxError("design raised an error:\n" + str(j.get("error"))[:3000])
    try:
        parts, seen = [], set()
        if not 1 <= len(j["parts"]) <= MAX_PARTS:
            raise SandboxError(f"a toy needs 1 to {MAX_PARTS} parts")
        for p in j["parts"]:
            pid = p["id"]
            if not isinstance(pid, str) or not re.fullmatch(r"[a-z0-9_]{1,40}", pid) or pid in seen:
                raise SandboxError("part ids must be unique, lower-case letters, digits and underscores")
            seen.add(pid)
            if not isinstance(p["colour"], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", p["colour"]):
                raise SandboxError(f"{pid}: colour must look like #aabbcc")
            v, f = np.array(p["v"], dtype=float), np.array(p["f"], dtype=np.int64)
            if v.ndim != 2 or v.shape[1] != 3 or f.ndim != 2 or f.shape[1] != 3 or not 4 <= len(f) <= MAX_TRIS:
                raise SandboxError(f"{pid}: empty, malformed or too detailed mesh")
            if not np.isfinite(v).all() or np.abs(v).max() > 5000 or f.min() < 0 or f.max() >= len(v):
                raise SandboxError(f"{pid}: coordinates out of range")
            pose = np.array([[_num(c) for c in row] for row in p["pose"]], float)
            if pose.shape != (4, 4) or np.abs(pose[:3, :3] @ pose[:3, :3].T - np.eye(3)).max() > 1e-6 \
                    or np.linalg.det(pose[:3, :3]) < 0:
                raise SandboxError(f"{pid}: pose must be a rotation and a translation")
            parts.append(Part(pid, None, p["colour"].lower(), pose, p["is_ball"] is True, p["supports_ok"] is True, "mesh",
                              trimesh.Trimesh(v, f, process=False)))
        steps = []
        for s in j["steps"]:
            if len(s["removal"]) > 20:
                raise SandboxError("a step has too many path segments")
            rem = [tuple(_num(c) for c in r) for r in s["removal"]]
            if any(len(r) != 3 or max(map(abs, r)) < 0.01 for r in rem):
                raise SandboxError("path segments must be non-zero 3D vectors")
            steps.append(Step(str(s["part"])[:40], rem, str(s["hint"])[:160],
                              None if s["held"] is None else _num(s["held"], 0, 50)))
        age = int(_num(j["age_months"], 6, 1200))
        return Assembly(str(j["name"])[:60], parts, steps, age, notes=[str(n)[:300] for n in j["notes"][:20]])
    except SandboxError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise SandboxError(f"design returned malformed data ({type(e).__name__}: {str(e)[:120]})") from e

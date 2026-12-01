"""Blender side: rendering, round trip and the add-on. Pinned to Blender 5.1."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

BLENDER = Path(os.environ.get("TOYS_BLENDER", r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"))
HERE = Path(__file__).parent


def available() -> bool:
    return BLENDER.exists()


def run(script: str, *args: str, blend: Path | None = None, timeout: int = 3600) -> str:
    """Run one of our scripts headless. .blend files are opened with auto-run of embedded scripts disabled."""
    cmd = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1"]
    if blend:
        cmd.append(str(blend))
    cmd += ["-P", str(HERE / script), "--", *args]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"Blender failed on {script}:\n{(r.stdout + r.stderr)[-2500:]}")
    return r.stdout

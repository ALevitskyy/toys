"""Design previews from real CAD: quick stills, contact sheets of variants, and a video of the machine running."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import blender
from .models import Assembly
from .video import _font

FPS = 24


def scene(a: Assembly, work: Path) -> dict:
    work.mkdir(parents=True, exist_ok=True)
    parts = []
    for p in a.parts:
        f = work / f"{p.id}.stl"
        p.mesh.export(f)
        inlay = []
        for k, (c, m) in enumerate(p.inlay):
            g = work / f"{p.id}-i{k}.stl"
            m.export(g)
            inlay.append([c, str(g)])
        parts.append({"id": p.id, "stl": str(f), "colour": p.colour, "pose": np.asarray(p.pose).tolist(), "inlay": inlay})
    return {"parts": parts}


def frames_for(a: Assembly, us) -> list[dict]:
    if a.mechanism is None:
        return [{}]
    return [{k: np.asarray(m).tolist() for k, m in a.mechanism.poses(float(u)).items()} for u in us]


def render(a: Assembly, out: Path, stills: dict[str, dict], video: list[float] | None = None, res=(1280, 720), samples=16) -> list[Path]:
    """stills: name -> {u, azim, elev, only}. video: positions u, one per frame."""
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    shutil.rmtree(work, ignore_errors=True)
    us = [s.get("u", 0.0) for s in stills.values()]
    n = len(us)
    order = []
    if video:
        uniq = sorted(set(video))
        at = {u: n + i for i, u in enumerate(uniq)}
        us += uniq
        order = [at[u] for u in video]
    sp = scene(a, work)
    sp |= {"frames": frames_for(a, us), "res": list(res), "samples": samples,
           "stills": {k: {**s, "frame": i if a.mechanism else 0} for i, (k, s) in enumerate(stills.items())}}
    if video:
        sp["video"] = {"order": order, "res": [960, 540]}
    f = work / "scene.json"
    f.write_text(json.dumps(sp), encoding="utf8")
    shutil.rmtree(out / "frames", ignore_errors=True)
    blender.run("render_motion.py", str(f), str(out))
    made = [out / f"{k}.png" for k in stills]
    if video:
        mp4 = out / "running.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(out / "frames" / "%05d.png"), "-pix_fmt", "yuv420p",
                        "-crf", "20", str(mp4)], check=True)
        shutil.rmtree(out / "frames", ignore_errors=True)
        made.append(mp4)
    shutil.rmtree(work, ignore_errors=True)
    return made


def sheet(items: list[tuple[str, Path]], out: Path, columns: int = 2, title: str = "", width: int = 900) -> Path:
    """Labelled contact sheet, so that variants can be compared and named in a conversation."""
    ims = [Image.open(p).convert("RGB") for _, p in items]
    h = round(width * ims[0].height / ims[0].width)
    bar, top = 54, 70 if title else 0
    rows = (len(items) + columns - 1) // columns
    c = Image.new("RGB", (columns * width + (columns + 1) * 12, top + rows * (h + bar + 12) + 12), "#22262c")
    d = ImageDraw.Draw(c)
    if title:
        d.text((24, 16), title, font=_font(34), fill="white")
    for i, ((label, _), im) in enumerate(zip(items, ims)):
        x, y = 12 + (i % columns) * (width + 12), top + 12 + (i // columns) * (h + bar + 12)
        c.paste(im.resize((width, h), Image.LANCZOS), (x, y))
        d.text((x + 10, y + h + 8), label, font=_font(30), fill="white")
    out.parent.mkdir(parents=True, exist_ok=True)
    c.save(out)
    return out

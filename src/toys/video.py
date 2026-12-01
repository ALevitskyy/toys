"""Assembly video and printable instructions from the frames Blender rendered."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import blender
from .geom import FONT
from .models import Assembly, Report

FPS = 24


def _font(size):
    return ImageFont.truetype(FONT, size)


def _caption(img: Image.Image, text: str) -> Image.Image:
    img = img.convert("RGB")
    w, h = img.size
    bar = int(h / 8) // 2 * 2
    canvas = Image.new("RGB", (w, h + bar), (30, 34, 42))      # captions sit below the picture, never over it
    canvas.paste(img, (0, 0))
    img, h = canvas, h + bar
    d = ImageDraw.Draw(img)
    size = int(bar * 0.46)
    while d.textlength(text, font=_font(size)) > w * 0.94 and size > 10:
        size -= 1
    d.text((w / 2, h - bar / 2), text, font=_font(size), fill="white", anchor="mm")
    return img


def render(a: Assembly, scene: dict, out: Path, full: bool = True, res=(960, 540)) -> None:
    scene = {**scene, "res": [res[0], res[1] * 8 // 9], "mode": "full" if full else "stills", "frames_per_step": 26, "hold": 14, "turntable": 48}
    shutil.rmtree(out / "frames", ignore_errors=True)
    f = out / "scene.json"
    f.write_text(json.dumps(scene), encoding="utf8")
    blender.run("render_scene.py", str(f), str(out))
    if full:
        encode(a, out)


def encode(a: Assembly, out: Path) -> None:
    timeline = json.loads((out / "timeline.json").read_text())
    n, caps = len(a.steps), out / "captioned"
    shutil.rmtree(caps, ignore_errors=True)
    caps.mkdir()
    k, last = 0, {}
    for index, step, repeat in timeline:
        text = (f"Step {step + 1} of {n}:  {a.steps[step].hint}" if step < n else "Finished. Check every part before play.")
        img = _caption(Image.open(out / "frames" / f"{index:05d}.png"), text)
        first = caps / f"{k:05d}.png"
        img.save(first, compress_level=1)
        for r in range(1, repeat):
            shutil.copyfile(first, caps / f"{k + r:05d}.png")
        k += repeat
        last[step] = out / "frames" / f"{index:05d}.png"
    for s in range(n):
        shutil.copyfile(last[s], out / f"step_{s + 1:02d}.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(caps / "%05d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart",
                    str(out / "assembly.mp4")], check=True)
    shutil.rmtree(caps)
    shutil.rmtree(out / "frames")


def instructions(a: Assembly, rep: Report, title: str, out: Path) -> Path:
    """A4 PDF: cover, part list, two steps per page, then the safety page."""
    W, H, M = 1240, 1754, 90
    pages = []

    def page():
        img = Image.new("RGB", (W, H), "white")
        pages.append(img)
        return img, ImageDraw.Draw(img)

    def para(d, text, y, size=26, fill="#222", width=W - 2 * M, x=M, gap=1.35):
        f, line = _font(size), ""
        for word in text.split():
            if d.textlength(line + word, font=f) > width:
                d.text((x, y), line, font=f, fill=fill)
                y += int(size * gap)
                line = ""
            line += word + " "
        d.text((x, y), line, font=f, fill=fill)
        return y + int(size * gap)

    img, d = page()
    y = para(d, title, M, 64)
    y = para(d, f"From {a.age_months} months, with an adult present.", y + 10, 30, "#555")
    for pic in ("finished.png", "exploded.png"):
        p = Image.open(out / pic).convert("RGB")
        p.thumbnail((W - 2 * M, 480))
        img.paste(p, (M, y + 20))
        y += p.size[1] + 40
    y = para(d, "Parts", y + 10, 38)
    for part in a.parts[:14]:
        d.rectangle((M, y + 4, M + 30, y + 30), fill=part.colour, outline="#888")
        e = part.mesh.extents
        para(d, f"{part.id.replace('_', ' ')}   {e[0]:.0f} x {e[1]:.0f} x {e[2]:.0f} mm", y, 24, x=M + 46)
        y += 36
    for i in range(0, len(a.steps), 2):
        img, d = page()
        y = M
        for j in range(i, min(i + 2, len(a.steps))):
            y = para(d, f"{j + 1}.  {a.steps[j].hint}", y, 36) + 10
            f = out / f"step_{j + 1:02d}.png"
            if f.exists():
                p = Image.open(f).convert("RGB")
                p.thumbnail((W - 2 * M, 620))
                img.paste(p, (M, y))
                y += p.size[1] + 50
    img, d = page()
    y = para(d, "Before you give it to a child", M, 44)
    key = [r for r in rep.results if r.check in ("SF1", "AS2", "AS3")]
    how = "failed" if any(r.status != "pass" for r in key) else "proved" if all(r.level == "P" for r in key) else "computed"
    claim = {"failed": "DO NOT USE: the checks on swallowable parts or assembly did not pass. ",
             "proved": "A machine-checked proof shows that the intact parts cannot fit the small-parts cylinder and that the "
                       "toy can be assembled. ",
             "computed": "Calculations (not machine-checked proofs) show that the intact parts cannot fit the small-parts "
                         "cylinder and that the toy can be assembled. "}[how]
    y = para(d, claim + "Nothing here shows that a print will not break. Do these tests on the real thing:", y + 10, 25)
    for t in rep.physical_tests:
        y = para(d, "-  " + t, y + 8, 24)
    y = para(d, "Not checked", y + 24, 34)
    for t in rep.not_checked + a.notes:
        y = para(d, "-  " + t, y + 6, 22, "#444")
    f = out / "instructions.pdf"
    pages[0].save(f, save_all=True, append_images=pages[1:], resolution=150)
    return f

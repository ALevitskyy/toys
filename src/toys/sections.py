"""Cut-away drawings: slice the assembled toy with a plane and draw every part it cuts, in its own colour. Inspection
needs to see inside a joint (a hook behind its lip, a barb behind its wall); renders only show the outside."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .video import _font


def _tint(colour: str, n: int) -> str:
    """Neighbouring parts of one colour get slightly different shades, so a cut shows where one ends."""
    c = np.array([int(colour[i:i + 2], 16) for i in (1, 3, 5)], float)
    k = (-0.12, 0.0, 0.12, 0.24)[n % 4]
    c = c + (255 - c) * k if k > 0 else c * (1 + k)
    return "#" + "".join(f"{int(min(255, max(0, v))):02x}" for v in c)


def cut(a, origin, normal, u, box2d, title: str, out: Path, px_per_mm: float = 12.0, only=None) -> Path:
    """Plane through `origin` with `normal`; `u` points right in the drawing. box2d = (u0, v0, u1, v1), mm in the plane.
    A 1 mm grid is drawn so gaps can be judged."""
    origin, normal, u = (np.asarray(x, float) for x in (origin, normal, u))
    normal /= np.linalg.norm(normal)
    u = u - np.dot(u, normal) * normal
    u /= np.linalg.norm(u)
    v = np.cross(u, normal)
    u0, v0, u1, v1 = box2d
    W, H = int((u1 - u0) * px_per_mm), int((v1 - v0) * px_per_mm)
    img = Image.new("RGB", (W, H + 40), "#e6e9ee")
    d = ImageDraw.Draw(img)
    for k in range(int(np.ceil(u0)), int(u1) + 1):
        x = (k - u0) * px_per_mm
        d.line([(x, 40), (x, H + 40)], fill="#d4d8de" if k % 5 else "#b9bfc8", width=1)
    for k in range(int(np.ceil(v0)), int(v1) + 1):
        y = 40 + (v1 - k) * px_per_mm
        d.line([(0, y), (W, y)], fill="#d4d8de" if k % 5 else "#b9bfc8", width=1)
    to_px = lambda p: [((x - u0) * px_per_mm, 40 + (v1 - y) * px_per_mm) for x, y in p]
    labels = []
    for n, p in enumerate(a.parts):
        if only is not None and p.id not in only:
            continue
        s = p.placed.section(plane_origin=origin, plane_normal=normal)
        if s is None:
            continue
        rel = s.vertices - origin
        pts2 = np.c_[rel @ u, rel @ v]
        inside = (pts2[:, 0] > u0) & (pts2[:, 0] < u1) & (pts2[:, 1] > v0) & (pts2[:, 1] < v1)
        if not inside.any():
            continue
        from shapely.geometry import Polygon as SP
        shape = None
        for ent in s.entities:                                   # loops combine even-odd: a hole is a loop inside a loop
            ring = pts2[ent.points]
            if len(ring) > 2:
                q = SP(ring).buffer(0)
                shape = q if shape is None else shape.symmetric_difference(q)
        for poly in getattr(shape, "geoms", [shape]) if shape is not None else []:
            if poly.is_empty or not hasattr(poly, "exterior"):
                continue
            d.polygon(to_px(np.array(poly.exterior.coords)), fill=_tint(p.colour, n), outline="#7a8088")
            for hole in poly.interiors:
                d.polygon(to_px(np.array(hole.coords)), fill="#e6e9ee", outline="#202326")
        c = pts2[inside].mean(0)
        labels.append((p.id, to_px([c])[0]))
    f = _font(13)
    for pid, (x, y) in labels:
        w = d.textlength(pid, font=f)
        d.rectangle([x - w / 2 - 3, y - 9, x + w / 2 + 3, y + 9], fill="#ffffffcc")
        d.text((x - w / 2, y - 8), pid, fill="#111", font=f)
    d.rectangle([0, 0, W, 40], fill="#23282f")
    d.text((10, 10), title + "   (grid 1 mm, bold every 5 mm)", fill="#f4f2ec", font=_font(16))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def wall_sections(a, out: Path) -> list[Path]:
    """The joints of the gear name wall that robustness depends on."""
    from .templates import gear_name_wall as g
    cx, cz = g.COMP
    kx, kz = g.CRANK
    th_posts = getattr(a, "posts", (90, 205, 335))
    fa = th_posts[g.finger_post(th_posts)]
    p, rv, tv = g._post_frame(fa)
    gx3 = g.gx(2)
    P = np.array([gx3 + p[0], 0, p[1]])
    return [
        cut(a, (cx, 0.0, cz), (0, 1, 0), (1, 0, 0), (-40, -40, 40, 40), "Clutch, cut across the middle wheel: two spring arms, bumps in V-notches",
            out / "s1-clutch.png", 9.0, {"middle_wheel", "clutch_spring", "chassis_left"}),
        cut(a, (kx, 0.0, kz), (0, 0, 1), (0, 1, 0), (-90, -40, 45, 40), "Crank, cut along its axle: knob, arm, collar behind the landscape, keyed gear, bushing",
            out / "s2-crank.png", 7.0),
        cut(a, (cx, 0.0, cz), (0, 0, 1), (0, 1, 0), (-30, -35, 15, 35), "Middle wheel, cut along its peg: pinion with flange, spring, ring, all held by the landscape",
            out / "s3-middle.png", 10.0),
        cut(a, tuple(P), (rv[0], 0, rv[1]), (0, 1, 0), (-36, -8, -14, 8), "Cap lock, cut through a post: hook behind the lip of the gear; spring finger beside the post",
            out / "s4-caplock.png", 30.0),
        cut(a, (-200.0, 22.0, -90.5), (0, 0, 1), (1, 0, 0), (-42, -14, 52, 14), "Left foot pin, cut through one prong: head outside, barb behind the frame's wall",
            out / "s5-footpin.png", 9.0),
        cut(a, (4.0, 22.0, -93.0), (1, 0, 0), (0, 1, 0), (-38, -17, 36, 13), "Middle foot, cut through its pin: in from the back, barbs in a pocket in the frame",
            out / "s6-midfoot.png", 9.0),
        cut(a, (72.0, 0.0, g.PIN_Z), (-1, 0, 0), (0, 1, 0), (-30, -13, 50, 13), "Beam pin, cut along it: head flush in the front of the beam, barbs clicked out behind it",
            out / "s7-beampin.png", 10.0),
    ]

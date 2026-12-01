"""Free-form design: a car that comes apart. Chassis, cabin and two one-piece wheelsets; all parts are large."""
from manifold3d import Manifold
from shapely.geometry import Point, box

from toy_api import Part, Step, Toy

L, W, H = 130.0, 46.0, 26.0        # chassis
AX, WHEEL, TW = 12.0, 46.0, 15.0   # axle diameter, wheel diameter, wheel thickness
GAP = 0.5


def prism(poly, height, edge=1.2):
    """Extrude with edges eased in 0.2 mm steps."""
    from manifold3d import CrossSection, FillRule
    import numpy as np
    out = None
    for k in range(int(round(edge / 0.2)) + 1):
        p = poly.buffer(-(edge - 0.2 * k)) if edge - 0.2 * k > 1e-9 else poly
        rings = []
        for g in getattr(p, "geoms", [p]):
            rings += [np.array(g.exterior.coords)[:-1]] + [np.array(h.coords)[:-1] for h in g.interiors]
        s = Manifold.extrude(CrossSection(rings, FillRule.EvenOdd), height - 0.4 * k).translate((0, 0, 0.2 * k))
        out = s if out is None else out + s
    return out


def rounded(w, d, r):
    return box(-w / 2 + r, -d / 2 + r, w / 2 - r, d / 2 - r).buffer(r, quad_segs=10)


def build():
    # Chassis prints upside down: its top rests on the bed and the axle slots open upward.
    chassis = prism(rounded(L, W, 8), H, 1.6)
    slot = AX + 2 * GAP
    for x in (-38, 38):
        chassis -= prism(box(x - slot / 2, -W, x + slot / 2, W), H, 0).translate((0, 0, H - 17))
    peg_w, peg_d = 22.0, 22.0
    # A through-hole: a blind socket would need a 22 mm bridge in mid-air (the checker rejected that).
    chassis -= prism(rounded(peg_w + 0.6, peg_d + 0.6, 4), H + 2, 0).translate((0, 0, -1))
    for k in (0.2, 0.4, 0.6):                      # ease both rims of the hole
        rim = prism(rounded(peg_w + 2.2 - 2 * k, peg_d + 2.2 - 2 * k, 4.6), 4, 0)
        chassis -= rim.translate((0, 0, k - 4)) + rim.translate((0, 0, H - k))
    # Cabin prints upside down on its roof, peg upward.
    cabin = prism(rounded(64, W, 10), 34, 1.6)
    cabin += prism(rounded(peg_w, peg_d, 4), 10.5, 0.8).translate((0, 0, 33.2))
    # Wheelset prints standing on one wheel; the upper wheel needs removable supports.
    wheel = prism(Point(0, 0).buffer(WHEEL / 2, quad_segs=32), TW, 1.6)
    inner = W + 2.0
    ws = wheel + prism(Point(0, 0).buffer(AX / 2, quad_segs=24), inner + 2 * TW - 2, 0).translate((0, 0, 1)) \
        + wheel.translate((0, 0, TW + inner))
    z_axle = -0.0
    z_ch = z_axle - (17 - AX / 2 - GAP) + H          # chassis top height when the axle touches nothing
    half = TW + inner / 2
    return Toy("take-apart-car", [
        Part("chassis", chassis, "#3d5a80", dict(z=z_ch, rx=180)),
        Part("cabin", cabin, "#c8553d", dict(z=z_ch + 34.1, rx=180)),
        Part("wheels_front", ws, "#2b2a27", dict(x=38, y=half, z=z_axle, rx=90), supports_ok=True),
        Part("wheels_back", ws, "#2b2a27", dict(x=-38, y=half, z=z_axle, rx=90), supports_ok=True),
    ], [
        Step("chassis", [], "Hold the chassis with the slots facing down."),
        Step("cabin", [(0, 0, 60)], "Push the cabin into its socket.", held=1.5),
        Step("wheels_front", [(0, 0, -80)], "Slide the front wheels up into their slot."),
        Step("wheels_back", [(0, 0, -80)], "Slide the back wheels up into their slot."),
    ], 18, ["Wheels lift out when the car is picked up; that is intended for a take-apart toy."])

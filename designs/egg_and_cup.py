"""Free-form design: egg and cup, a classic two-handed fitting exercise."""
import numpy as np
from manifold3d import CrossSection, Manifold

from toy_api import Part, Step, Toy


def build():
    r, tall, flat = 25.0, 70.0, 11.0
    # Egg profile: blunt at the bottom, standing on a small flat.
    t = np.linspace(0, np.pi, 90)
    z = tall / 2 * (1 - np.cos(t))
    rad = r * np.sin(t) * (1 + 0.16 * np.cos(t))
    z0 = float(np.interp(flat, rad[:30], z[:30]))
    keep = z > z0
    prof = np.vstack([[0, 0], [flat, 0], np.c_[rad[keep], z[keep] - z0][:-1], [0, tall - z0]])
    egg = Manifold.revolve(CrossSection([prof]), 96)
    # Cup: a rounded block whose hollow is the egg grown by 0.8 mm, taken to half height, with a drain hole.
    h = 34.0
    ring = np.array([[0, 0], [36.4, 0], [38, 1.6], [38, h - 2], [36, h], [0, h]])
    outer = Manifold.revolve(CrossSection([ring]), 120)
    grown = prof + np.c_[np.where(prof[:, 0] > 0, 0.8, 0), np.zeros(len(prof))]
    hollow = Manifold.revolve(CrossSection([grown]), 96).translate((0, 0, 6))
    hollow += Manifold.revolve(CrossSection([np.array([[0, 0], [7.5, 0], [7.5, 20], [0, 20]])]), 48).translate((0, 0, -1))
    mouth = float(np.interp(h - 6, (z[keep] - z0)[:60], rad[keep][:60])) + 0.8
    flare = np.array([[0, h - 1.6], [mouth, h - 1.6], [mouth + 1.8, h + 0.2], [0, h + 0.2]])
    base = np.array([[0, -0.2], [8.9, -0.2], [7.5, 1.2], [0, 1.2]])
    cup = outer - hollow - Manifold.revolve(CrossSection([flare]), 96) - Manifold.revolve(CrossSection([base]), 48)
    return Toy("egg-and-cup", [
        Part("cup", cup, "#e8dcc4"),
        Part("egg", egg, "#f7c548", dict(z=6.1), supports_ok=True),
    ], [
        Step("cup", [], "Put the cup on the table."),
        Step("egg", [(0, 0, 90)], "Set the egg in the cup.", held=2.5),
    ], 9, ["The hole under the cup lets air through, so the cup cannot seal over a mouth."])

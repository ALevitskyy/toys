"""Geometry helpers shared by templates and checks."""
from __future__ import annotations

import hashlib

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh

from . import ROOT

FONT = str(ROOT / "assets" / "fonts" / "Andika-Bold.ttf")
GRID = 1e-3  # 1 micrometre


def snap(m: trimesh.Trimesh) -> trimesh.Trimesh:
    """Round to the 1 um grid, merge equal vertices, drop triangles that collapsed."""
    v = np.round(np.asarray(m.vertices) / GRID) * GRID
    out = trimesh.Trimesh(v, m.faces, process=False)
    out.merge_vertices()
    f = out.faces
    keep = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    out.update_faces(keep)
    out.remove_unreferenced_vertices()
    return out


def tessellate(shape, tol: float = 0.05, ang: float = 0.15) -> trimesh.Trimesh:
    v, f = shape.tessellate(tol, ang)
    return snap(trimesh.Trimesh(np.array([tuple(p) for p in v]), np.array(f), process=False))


def manifold(m: trimesh.Trimesh) -> Manifold:
    return Manifold(Mesh(np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.uint32)))


def xform(x=0.0, y=0.0, z=0.0, rx=0.0, ry=0.0, rz=0.0) -> np.ndarray:
    """Rotate (degrees, about x then y then z), then translate."""
    m = trimesh.transformations.euler_matrix(*np.radians([rx, ry, rz]), "sxyz")
    m[:3, 3] = (x, y, z)
    return m


def mesh_hash(m: trimesh.Trimesh) -> str:
    v = np.round(np.asarray(m.vertices) / GRID).astype(np.int64)
    return hashlib.sha256(v.tobytes() + np.asarray(m.faces, np.int64).tobytes()).hexdigest()


# ---- CAD building blocks used by templates ---------------------------------------------------
def soften(s, edge=1.5):
    """Chamfer the outline edges at the lowest and highest z; try smaller sizes if OCC refuses."""
    from build123d import chamfer
    bb = s.bounding_box()

    def flat(e, z):
        return all(abs((e @ t).Z - z) < 1e-6 for t in (0, 0.5, 1))
    edges = [e for e in s.edges() if flat(e, bb.min.Z) or flat(e, bb.max.Z)]
    for size in (edge, edge * 0.6, edge * 0.35):
        try:
            out = chamfer(edges, size)
            if out.is_valid and len(out.solids()) == 1:
                return out
        except Exception:  # OCC raises several unrelated types here
            continue
    return s


def rounded_plate(w, d, h, r=6.0, edge=1.5):
    """Rounded rectangle on the bed, centred in x/y, edges softened."""
    from build123d import RectangleRounded, extrude
    return soften(extrude(RectangleRounded(w, d, r), h), edge)


def text_sketch(text: str, cap_height: float):
    from build123d import Align, Text
    kw = dict(font_path=FONT, align=(Align.CENTER, Align.CENTER))
    cap = Text("H", font_size=100, **kw).bounding_box().size.Y
    return Text(text, font_size=100 * cap_height / cap, **kw)


def to_polygon(sketch, step: float = 0.35):
    """Flatten a build123d sketch to a shapely (multi)polygon."""
    from build123d import GeomType
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    def ring(wire):
        pts = []
        for e in wire.order_edges():
            n = 1 if e.geom_type == GeomType.LINE else max(4, int(e.length / step))
            pts += [((e @ (k / n)).X, (e @ (k / n)).Y) for k in range(n)]
        return pts
    polys = [Polygon(ring(f.outer_wire()), [ring(w) for w in f.inner_wires()]).buffer(0) for f in sketch.faces()]
    return unary_union(polys)


# ---- 2.5D modelling without OpenCascade: robust for arbitrary glyphs ---------------------------
def prism(poly, height: float, edge: float = 0.8, layer: float = 0.2):
    """Extrude a shapely polygon; edges are eased in layer-height steps (identical once sliced)."""
    from manifold3d import CrossSection, FillRule, Manifold as M
    out = None
    for k in range(int(round(edge / layer)) + 1):
        inset, z = edge - k * layer, k * layer
        p = poly.buffer(-inset, join_style="round") if inset > 1e-9 else poly
        rings = []
        for g in getattr(p, "geoms", [p]):
            if not g.is_empty:
                rings += [np.array(g.exterior.coords)[:-1]] + [np.array(h.coords)[:-1] for h in g.interiors]
        if not rings:
            continue
        slab = M.extrude(CrossSection(rings, FillRule.EvenOdd), height - 2 * z).translate((0, 0, z))
        out = slab if out is None else out + slab
    return out


def from_manifold(m) -> trimesh.Trimesh:
    g = m.simplify(0.002).to_mesh()
    return trimesh.Trimesh(np.asarray(g.vert_properties)[:, :3], np.asarray(g.tri_verts), process=False)

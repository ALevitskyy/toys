"""Runs INSIDE the sandbox (Linux, no network, no host files). Executes /job/design.py and writes /out/result.json.

The design must define build() returning Toy(...). Only plain numbers leave the sandbox; no pickles, no code.
"""
import json
import math
import sys
import traceback
import types


def transform(x=0, y=0, z=0, rx=0, ry=0, rz=0):
    a, b, c = (math.radians(v) for v in (rx, ry, rz))
    X = [[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]]
    Y = [[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]]
    Z = [[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]]

    def mul(p, q):
        return [[sum(p[i][k] * q[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    R = mul(Z, mul(Y, X))
    return [R[0] + [x], R[1] + [y], R[2] + [z], [0, 0, 0, 1]]


def Part(id, shape, colour="#c8553d", pose=None, is_ball=False, supports_ok=False):
    pose = pose or {}
    return dict(id=id, shape=shape, colour=colour, pose=transform(**pose), is_ball=is_ball, supports_ok=supports_ok)


def Step(part, removal=(), hint="", held=None):
    return dict(part=part, removal=[list(map(float, r)) for r in removal], hint=hint, held=held)


def Toy(name, parts, steps, age_months, notes=()):
    return dict(name=name, parts=parts, steps=steps, age_months=age_months, notes=list(notes))


def mesh_of(shape):
    if hasattr(shape, "tessellate"):                       # build123d
        v, f = shape.tessellate(0.05, 0.15)
        return [list(p) for p in v], [list(t) for t in f]
    m = shape.to_mesh()                                    # manifold3d
    return m.vert_properties[:, :3].astype(float).tolist(), m.tri_verts.astype(int).tolist()


def main():
    api = types.ModuleType("toy_api")
    api.Part, api.Step, api.Toy = Part, Step, Toy
    sys.modules["toy_api"] = api
    code = open("/job/design.py", encoding="utf8").read()
    ns = {"__name__": "design", "Part": Part, "Step": Step, "Toy": Toy}
    try:
        exec(compile(code, "design.py", "exec"), ns)
        toy = ns["build"]()
        for p in toy["parts"]:
            p["v"], p["f"] = mesh_of(p.pop("shape"))
        out = {"ok": True, **toy}
    except BaseException:
        out = {"ok": False, "error": traceback.format_exc(limit=-6)[-3000:]}
    with open("/out/result.json", "w", encoding="utf8") as f:
        json.dump(out, f)


main()

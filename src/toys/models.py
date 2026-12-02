"""Shared contracts. See PLAN.md section 5. All lengths are millimetres."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import numpy as np
import trimesh
from pydantic import BaseModel, ConfigDict

Level = Literal["P", "C", "S", "H", "T"]
Status = Literal["pass", "warn", "fail", "unknown"]


class StrictParams(BaseModel):
    """Base for template parameters: defaults are validated too, unknown names are errors."""
    model_config = ConfigDict(validate_default=True, extra="forbid")


@dataclass
class Part:
    """One printed piece. `solid` is a build123d shape in PRINT orientation (bed at z=0)."""
    id: str
    solid: Any
    colour: str = "#cccccc"
    pose: np.ndarray = field(default_factory=lambda: np.eye(4))  # print frame -> assembled frame
    is_ball: bool = False
    supports_ok: bool = False
    source: Literal["brep", "mesh"] = "brep"
    mesh_override: trimesh.Trimesh | None = None
    cuts: list[Any] = field(default_factory=list)   # manifold solids removed from the mesh (lettering)
    inlay: list[tuple[str, trimesh.Trimesh]] = field(default_factory=list)   # (colour, body inside the part), print frame
    _mesh: trimesh.Trimesh | None = None

    @property
    def mesh(self) -> trimesh.Trimesh:
        """The exact mesh that is checked AND printed, snapped to a 1 micrometre grid."""
        if self._mesh is None:
            from .geom import from_manifold, manifold, snap, tessellate
            m = snap(self.mesh_override) if self.mesh_override is not None else tessellate(self.solid)
            if self.cuts:
                body = manifold(m)
                for c in self.cuts:
                    body -= c
                m = snap(from_manifold(body))
            self._mesh = m
        return self._mesh

    @property
    def placed(self) -> trimesh.Trimesh:
        m = self.mesh.copy()
        m.apply_transform(self.pose)
        return m


@dataclass
class Step:
    """Add `part`. `removal` is the path OUT of the final pose (assembly is the reverse): translations (x, y, z), or
    ("turn", centre, axis, degrees) for a small turn about an axis."""
    part: str
    removal: list[tuple[float, float, float]]
    hint: str = ""
    held: float | None = None     # allowed sideways travel (mm) once in place; None = no claim
    flex: dict[str, Any] = field(default_factory=dict)   # part id -> Part as it is while this step happens (a snap pressed in)


def seg_json(seg):
    """A removal segment as JSON: [x, y, z] or {"turn": centre, "axis": axis, "degrees": d}."""
    if isinstance(seg[0], str):
        return {"turn": list(map(float, seg[1])), "axis": list(map(float, seg[2])), "degrees": float(seg[3])}
    return list(map(float, seg))


def seg_from_json(j):
    return ("turn", tuple(j["turn"]), tuple(j["axis"]), j["degrees"]) if isinstance(j, dict) else tuple(j)


@dataclass
class FitMatrix:
    """Control-of-error claim: piece i passes through hole j if and only if i == j."""
    pieces: list[str]
    holes: list[np.ndarray]       # convex hole outlines, (n,2)


@dataclass
class Series:
    """Graded series: exactly `varies` changes, in equal steps of at least `min_step`."""
    items: list[dict[str, float]]
    varies: str
    min_step: float


@dataclass
class Assembly:
    name: str
    parts: list[Part]
    steps: list[Step]
    age_months: int
    fit: FitMatrix | None = None
    series: Series | None = None
    notes: list[str] = field(default_factory=list)
    mechanism: Any = None                   # mechanism.Mechanism, for toys that turn

    def part(self, pid: str) -> Part:
        return next(p for p in self.parts if p.id == pid)


class CheckResult(BaseModel):
    check: str
    subject: str
    status: Status
    level: Level
    explanation: str
    measured: float | None = None
    limit: float | None = None
    location: tuple[float, float, float] | None = None
    suggestion: str | None = None


class Report(BaseModel):
    toy: str
    template: str
    params: dict[str, Any] = {}
    assembly_hash: str
    profile_hash: str
    verdict: Literal["pass", "fail"]
    results: list[CheckResult]
    not_checked: list[str]
    physical_tests: list[str]


class Template(Protocol):
    id: str
    title: str
    min_age_months: int
    Params: type[BaseModel]

    def build(self, p: Any) -> Assembly: ...

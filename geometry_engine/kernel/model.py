"""In-memory model: named solids that never share volume."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from manifold3d import Manifold

from geometry_engine.kernel.solids import MIN_VOLUME, Mesh, geometry_hash, to_mesh
from shared.contracts.concept import MaterialSpec
from shared.contracts.model import ComponentRecord, ModelManifest
from shared.enums import ComponentType, OriginType

PIERCED = {ComponentType.WALL, ComponentType.SLAB, ComponentType.ROOF, ComponentType.PARAPET, ComponentType.COLUMN}


@dataclass
class Part:
    component_id: str
    component_type: ComponentType
    name: str
    solid: Manifold
    material_id: str
    origin_type: OriginType
    source_id: str
    floor_id: str | None = None
    facade_id: str | None = None
    host_id: str | None = None
    mesh: Mesh | None = None

    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        b = self.solid.bounding_box()
        return np.array(b[:3]), np.array(b[3:])


@dataclass
class BuiltModel:
    parts: list[Part]
    materials: list[MaterialSpec]
    manifest: ModelManifest
    warnings: list[str] = field(default_factory=list)


class Assembly:
    """Collects parts in priority order and trims each new part against earlier ones."""

    def __init__(self, materials: frozenset[str] = frozenset()) -> None:
        self.materials = materials
        self.parts: list[Part] = []
        self._ids: set[str] = set()
        self.warnings: list[str] = []
        #: Openings through the building. Walls, slabs and roofs must all leave them clear.
        self.holes: list[tuple[Manifold, np.ndarray, np.ndarray]] = []

    def add_hole(self, solid: Manifold) -> None:
        self.holes.append((solid, *_box(solid)))

    def pierce(self, solid: Manifold) -> Manifold:
        lo, hi = _box(solid)
        for hole, a, b in self.holes:
            if np.all(lo < b - 1e-6) and np.all(hi > a + 1e-6):
                solid = solid - hole
        return solid

    def add(self, part: Part, trim: bool = True) -> Part | None:
        if part.component_id in self._ids:
            raise ValueError(f"duplicate component id {part.component_id}")
        if part.component_type in PIERCED and not part.solid.is_empty():
            part.solid = self.pierce(part.solid)
        if trim and not part.solid.is_empty():
            part.solid = self._trimmed(part.solid)
        if part.solid.is_empty() or part.solid.volume() < MIN_VOLUME:
            self.warnings.append(f"{part.component_id} was left out: nothing of it remains visible.")
            return None
        self._ids.add(part.component_id)
        self.parts.append(part)
        return part

    def _trimmed(self, solid: Manifold) -> Manifold:
        lo, hi = _box(solid)
        for other in self.parts:
            a, b = other.bounds()
            if np.all(lo < b - 1e-6) and np.all(hi > a + 1e-6):
                if (solid ^ other.solid).volume() > 1e-9:
                    solid = solid - other.solid
                    if solid.is_empty():
                        return solid
                    lo, hi = _box(solid)
        pieces = [p for p in solid.decompose() if p.volume() > 1e-6]
        if not pieces:
            return Manifold()
        out = pieces[0]
        for p in pieces[1:]:
            out = out + p
        return out


def _box(solid: Manifold) -> tuple[np.ndarray, np.ndarray]:
    b = solid.bounding_box()
    return np.array(b[:3]), np.array(b[3:])


def finish(assembly: Assembly, *, model_id, uabm, concept) -> BuiltModel:
    records = []
    lows, highs = [], []
    street = {e.element_id for e in concept.elements if e.group == "SETTING"}
    for part in assembly.parts:
        part.mesh = to_mesh(part.solid)
        lo, hi = part.mesh.bounds
        if part.component_id not in street:  # the size of the house, not of what stands around it
            lows.append(lo)
            highs.append(hi)
        records.append(
            ComponentRecord(
                component_id=part.component_id,
                component_type=part.component_type,
                name=part.name,
                floor_id=part.floor_id,
                facade_id=part.facade_id,
                host_id=part.host_id,
                source_id=part.source_id,
                origin_type=part.origin_type,
                material_id=part.material_id,
                geometry_hash=geometry_hash(part.mesh),
                triangle_count=len(part.mesh.faces),
                volume=round(part.solid.volume(), 6),
            )
        )
    used = {p.material_id for p in assembly.parts}
    manifest = ModelManifest(
        model_id=model_id,
        project_id=uabm.metadata.project_id,
        building_version=concept.building_version,
        concept_id=concept.concept_id,
        components=records,
        materials=[m for m in concept.materials if m.material_id in used],
        bounds_min=tuple(float(round(v, 5)) for v in np.min(lows, axis=0)),
        bounds_max=tuple(float(round(v, 5)) for v in np.max(highs, axis=0)),
        north_angle=uabm.orientation.north_angle if uabm.orientation.north_known else None,
        front_direction=uabm.orientation.front_direction,
    )
    return BuiltModel(assembly.parts, manifest.materials, manifest, assembly.warnings)

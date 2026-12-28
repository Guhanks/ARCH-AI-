"""Measures a finished GLB file. Knows nothing about how the file was built."""

from __future__ import annotations

import io
from collections.abc import Sequence
from functools import lru_cache

import numpy as np
import trimesh
from manifold3d import Manifold, ManifoldError, Mesh64
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from shared.contracts.validation import ComponentMeasurement

OVERLAP_NOISE = 1e-4  # cubic metres; below this is float32 rounding in the file


def _solid(points: np.ndarray, faces: np.ndarray) -> Manifold | None:
    """None for a broken mesh. It then counts as absent in every measurement and is reported as open."""
    try:
        solid = Manifold(Mesh64(np.ascontiguousarray(points), np.ascontiguousarray(faces.astype(np.uint64))))
        return None if solid.is_empty() else solid
    except ManifoldError:
        return None


class UnreadableModel(ValueError):
    pass


class GlbProbe:
    """Implements ``adaptability_engine.context.ModelProbe`` from file bytes alone."""

    def __init__(self, data: bytes) -> None:
        try:
            scene = trimesh.load_scene(io.BytesIO(data), file_type="glb", process=False)
        except Exception as exc:
            raise UnreadableModel(f"The model file cannot be opened: {exc}") from exc
        self.components: list[ComponentMeasurement] = []
        self._solids: dict[str, Manifold | None] = {}
        self._types: dict[str, str] = {}
        self.unnamed = 0
        root = self._root(scene)
        self.north_angle = root.get("north_angle")
        self.front_direction = root.get("front_direction")
        self.model_id = root.get("model_id")
        for node in scene.graph.nodes_geometry:
            transform, geometry = scene.graph[node]
            self._read(scene.geometry[geometry], transform)

    @staticmethod
    def _root(scene) -> dict:
        for data in scene.graph.transforms.edge_data.values():
            meta = data.get("metadata") or {}
            if meta.get("group") == "building":
                return meta
        return {}

    def _read(self, mesh: trimesh.Trimesh, transform: np.ndarray) -> None:
        meta = mesh.metadata or {}
        points = trimesh.transform_points(np.asarray(mesh.vertices, dtype=np.float64), transform)
        points = np.stack([points[:, 0], -points[:, 2], points[:, 1]], axis=1)  # back to Z up
        unique, inverse = np.unique(points, axis=0, return_inverse=True)
        faces = inverse.reshape(-1)[np.asarray(mesh.faces)]
        faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
        clean = trimesh.Trimesh(unique, faces, process=False)
        cid = meta.get("component_id")
        if not cid:
            self.unnamed += 1
            cid = f"UNNAMED-{self.unnamed}"
        lo, hi = clean.bounds
        self.components.append(
            ComponentMeasurement(
                component_id=cid,
                component_type=str(meta.get("component_type") or "UNKNOWN"),
                source_id=meta.get("source_id"),
                origin_type=meta.get("origin_type"),
                material_id=meta.get("material_id"),
                bounds_min=tuple(map(float, lo)),
                bounds_max=tuple(map(float, hi)),
                volume=float(clean.volume),
                watertight=bool(clean.is_watertight),
                winding_consistent=bool(clean.is_winding_consistent),
                triangle_count=len(clean.faces),
            )
        )
        self._types[cid] = self.components[-1].component_type
        self._solids[cid] = _solid(unique, faces)

    # -- measurements ----------------------------------------------------
    def component_section(self, component_id: str, z: float) -> BaseGeometry:
        return self._cut(component_id, round(z, 5))

    @lru_cache(maxsize=20000)  # noqa: B019 - one probe lives for one validation run
    def _cut(self, component_id: str, z: float) -> BaseGeometry:
        solid = self._solids.get(component_id)
        if solid is None:
            return Polygon()
        box = solid.bounding_box()
        if not box[2] < z < box[5]:
            return Polygon()
        rings = [Polygon(r) for r in solid.slice(z).to_polygons() if len(r) >= 3]
        area: BaseGeometry = Polygon()
        for ring in sorted(rings, key=lambda r: -r.area):  # outer rings first, holes flip them
            area = area.symmetric_difference(ring.buffer(0))
        return area

    @lru_cache(maxsize=20000)  # noqa: B019
    def _section(self, z: float, types: tuple[str, ...]) -> BaseGeometry:
        cuts = [self._cut(cid, z) for cid, kind in self._types.items() if kind in types]
        return unary_union([c for c in cuts if not c.is_empty]) if cuts else Polygon()

    def section(self, z: float, types: Sequence[str]) -> BaseGeometry:
        return self._section(round(z, 5), tuple(sorted(str(t) for t in types)))

    def overlaps(self) -> list[tuple[str, str, float]]:
        items = [(c, self._solids[c.component_id]) for c in self.components if self._solids.get(c.component_id)]
        lo = np.array([c.bounds_min for c, _ in items])
        hi = np.array([c.bounds_max for c, _ in items])
        out = []
        for i, (a, sa) in enumerate(items):
            near = np.all((lo[i] < hi[i + 1 :] - 1e-4) & (hi[i] > lo[i + 1 :] + 1e-4), axis=1)
            for j in np.nonzero(near)[0] + i + 1:
                b, sb = items[j]
                volume = (sa ^ sb).volume()
                if volume > OVERLAP_NOISE:
                    out.append((a.component_id, b.component_id, float(volume)))
        return out

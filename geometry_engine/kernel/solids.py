"""Thin layer over manifold3d. Every solid it returns is closed by construction."""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from manifold3d import CrossSection, Manifold, Mesh64
from shapely.geometry import LineString, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient

from shared.plan_geometry import polygons

HASH_DIGITS = 5
MIN_VOLUME = 1e-7


@dataclass
class Mesh:
    """Triangles in metres, Z up. Vertices are shared between faces."""

    vertices: np.ndarray  # (n, 3) float64
    faces: np.ndarray  # (m, 3) int64

    @property
    def bounds(self) -> tuple[np.ndarray, np.ndarray]:
        return self.vertices.min(axis=0), self.vertices.max(axis=0)


def section_of(geom: BaseGeometry) -> CrossSection:
    contours = []
    for p in polygons(geom, 1e-9):
        p = orient(p, 1.0)
        contours.append(np.array(p.exterior.coords[:-1], dtype=np.float64))
        contours += [np.array(h.coords[:-1], dtype=np.float64) for h in p.interiors]
    return CrossSection(contours) if contours else CrossSection()


def prism(geom: BaseGeometry, z0: float, z1: float) -> Manifold:
    """Vertical extrusion of any plan shape, holes included."""
    if geom.is_empty or z1 - z0 <= 1e-6:
        return Manifold()
    return Manifold.extrude(section_of(geom), z1 - z0).translate((0, 0, z0))


def union(solids: Iterable[Manifold]) -> Manifold:
    out = Manifold()
    for s in solids:
        out = out + s
    return out


def hull(points: Sequence[tuple[float, float, float]]) -> Manifold:
    return Manifold.hull_points(np.array(points, dtype=np.float64))


def to_mesh(solid: Manifold) -> Mesh:
    m: Mesh64 = solid.to_mesh64()
    return Mesh(np.asarray(m.vert_properties)[:, :3].copy(), np.asarray(m.tri_verts).astype(np.int64))


def geometry_hash(mesh: Mesh) -> str:
    """Same shape in the same place gives the same hash, whatever the vertex order."""
    corners = np.round(mesh.vertices[mesh.faces], HASH_DIGITS) + 0.0
    rolled = []
    for tri in corners:
        k = min(range(3), key=lambda i: tuple(tri[i]))
        rolled.append(np.roll(tri, -k, axis=0).ravel())
    rows = np.array(rolled)
    rows = rows[np.lexsort(rows.T[::-1])]
    return hashlib.sha256(rows.astype("<f8").tobytes()).hexdigest()


def ribbon(path: Sequence[tuple[float, float]], u0: float, u1: float, near: float, far: float) -> Polygon:
    """Plan strip between two offsets from a path; positive offsets lie to the right (outside)."""
    line = LineString(path)
    u0, u1 = max(0.0, u0), min(line.length, u1)
    stations = [u0]
    run = 0.0
    pts = [tuple(p) for p in line.coords]
    for a, b in zip(pts, pts[1:], strict=False):
        run += math.dist(a, b)
        if u0 + 1e-6 < run < u1 - 1e-6:
            stations.append(run)
    stations.append(u1)
    inner, outer = [], []
    for s in stations:
        p = line.interpolate(s)
        nx, ny = _normal(line, s, u0, u1)
        inner.append((p.x + nx * near, p.y + ny * near))
        outer.append((p.x + nx * far, p.y + ny * far))
    return Polygon([*inner, *outer[::-1]])


def _normal(line: LineString, s: float, u0: float, u1: float) -> tuple[float, float]:
    """Right-hand normal, mitred at vertices so strips keep an even width."""
    eps = 1e-4
    back = _direction(line, s - 2 * eps, s - eps) if s - 2 * eps >= u0 else None
    ahead = _direction(line, s + eps, s + 2 * eps) if s + 2 * eps <= u1 else None
    a, b = back or ahead, ahead or back
    n = (a[1] + b[1], -(a[0] + b[0]))
    size = math.hypot(*n)
    n = (n[0] / size, n[1] / size)
    cos_half = n[0] * a[1] - n[1] * a[0]
    return n[0] / cos_half, n[1] / cos_half


def _direction(line: LineString, a: float, b: float) -> tuple[float, float]:
    p, q = line.interpolate(a), line.interpolate(b)
    d = math.dist((p.x, p.y), (q.x, q.y))
    return (q.x - p.x) / d, (q.y - p.y) / d

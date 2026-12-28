"""Per-corner normals and real-world texture coordinates for exported meshes."""

from __future__ import annotations

import numpy as np

from geometry_engine.kernel.solids import Mesh

SMOOTH_COS = np.cos(np.radians(12))  # facets of a curved wall meet at less than this


def corners(mesh: Mesh) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Unshared (positions, normals, uv in metres), three rows per triangle."""
    tri = mesh.vertices[mesh.faces]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(n, axis=1)
    keep = area > 1e-12
    tri, n, area, faces = tri[keep], n[keep], area[keep], mesh.faces[keep]
    n = n / area[:, None]
    return tri.reshape(-1, 3), _smooth(faces, n, area, len(mesh.vertices)), _uv(tri, n)


def _smooth(faces, n, area, count) -> np.ndarray:
    flat = faces.ravel()
    order = np.argsort(flat, kind="stable")
    starts = np.searchsorted(flat[order], np.arange(count + 1))
    out = np.repeat(n, 3, axis=0)
    owner = order // 3
    for v in range(count):
        rows = order[starts[v] : starts[v + 1]]
        tris = owner[starts[v] : starts[v + 1]]
        if len(tris) < 2:
            continue
        near = n[tris] @ n[tris].T
        blend = (near > SMOOTH_COS) & (near < 0.99999)
        if not blend.any():
            continue
        weight = (near > SMOOTH_COS) * area[tris][None, :]
        mixed = weight @ n[tris]
        out[rows] = mixed / np.linalg.norm(mixed, axis=1, keepdims=True)
    return out


def _uv(tri, n) -> np.ndarray:
    level = np.hypot(n[:, 0], n[:, 1]) < 0.05
    size = np.where(level, 1.0, np.hypot(n[:, 0], n[:, 1]))
    t = np.stack([-n[:, 1] / size, n[:, 0] / size, np.zeros(len(n))], axis=1)
    t[level] = (1.0, 0.0, 0.0)
    b = np.cross(n, t)
    b[level] = (0.0, 1.0, 0.0)
    u = np.einsum("fcx,fx->fc", tri, t)
    v = np.einsum("fcx,fx->fc", tri, b)
    return np.stack([u, v], axis=2).reshape(-1, 2)

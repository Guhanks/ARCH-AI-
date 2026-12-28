"""Turn triangles back into flat faces with holes, for formats that model with faces."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from geometry_engine.kernel.solids import Mesh


@dataclass(frozen=True)
class Face:
    outer: tuple[int, ...]  # vertex indices, counter-clockwise seen from outside
    holes: tuple[tuple[int, ...], ...] = ()


def planar_faces(mesh: Mesh) -> list[Face]:
    v, f = mesh.vertices, mesh.faces
    tri = v[f]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(n, axis=1)
    good = size > 1e-12
    n = np.where(good[:, None], n / np.where(size, size, 1)[:, None], 0)
    d = np.einsum("ij,ij->i", n, tri[:, 0])

    edge_owner = {}
    for i, (a, b, c) in enumerate(f):
        for e in ((a, b), (b, c), (c, a)):
            edge_owner[e] = i
    group = -np.ones(len(f), dtype=int)
    groups: list[list[int]] = []
    for start in range(len(f)):
        if group[start] >= 0:
            continue
        group[start] = len(groups)
        members, stack = [start], [start]
        while stack:
            i = stack.pop()
            a, b, c = f[i]
            for x, y in ((a, b), (b, c), (c, a)):
                j = edge_owner.get((y, x))
                if j is None or group[j] >= 0:
                    continue
                same = not good[j] or not good[i] or (n[i] @ n[j] > 1 - 1e-9 and abs(d[i] - d[j]) < 1e-6)
                if same:
                    group[j] = group[start]
                    members.append(j)
                    stack.append(j)
        groups.append(members)
    out: list[Face] = []
    for members in groups:
        out += _loops(v, f, members, n, size)
    return out


def _loops(v, f, members, n, size) -> list[Face]:
    if len(members) == 1:
        return [Face(tuple(map(int, f[members[0]])))] if size[members[0]] > 1e-12 else []
    normal = n[max(members, key=lambda i: size[i])]
    directed = {(int(a), int(b)) for i in members for a, b in zip(f[i], np.roll(f[i], -1), strict=True)}
    border = {e for e in directed if (e[1], e[0]) not in directed}
    following: dict[int, list[int]] = {}
    for a, b in border:
        following.setdefault(a, []).append(b)
    if any(len(k) > 1 for k in following.values()):  # rings touch at a corner
        return [Face(tuple(map(int, f[i]))) for i in members if size[i] > 1e-12]
    rings = []
    left = {a: b[0] for a, b in following.items()}
    while left:
        start, nxt = left.popitem()
        ring = [start]
        while nxt != start:
            ring.append(nxt)
            nxt = left.pop(nxt)
        rings.append(ring)
    areas = [_area(v[r], normal) for r in rings]
    total = sum(size[i] for i in members) / 2
    outer = [r for r, a in zip(rings, areas, strict=True) if a > 0]
    if len(outer) != 1 or abs(sum(areas) - total) > 1e-6 + 1e-6 * total or not _flat(v[[i for r in rings for i in r]], normal):
        return [Face(tuple(map(int, f[i]))) for i in members if size[i] > 1e-12]
    return [Face(tuple(outer[0]), tuple(tuple(r) for r, a in zip(rings, areas, strict=True) if a <= 0))]


def _flat(points: np.ndarray, normal: np.ndarray) -> bool:
    """Neighbours can each be almost level while the whole is bent. SketchUp faces must be truly flat."""
    off = (points - points.mean(axis=0)) @ normal
    return float(np.abs(off).max()) <= 2.5e-7 * max(0.0254, float(np.ptp(points, axis=0).max()))


def _area(points: np.ndarray, normal: np.ndarray) -> float:
    return float(np.cross(points, np.roll(points, -1, axis=0)).sum(axis=0) @ normal) / 2

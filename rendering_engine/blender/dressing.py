"""What a picture gets beyond the model: plants, grass, curtains and lamplight. Never saved or exported."""

from __future__ import annotations

import math

import bpy
import numpy as np

from rendering_engine.blender.plants import Nursery, grass_patch
from rendering_engine.surroundings import Axes, planting

WARM = (1.0, 0.58, 0.25)
ROOM = (1.0, 0.52, 0.20)  # light inside, seen through glass
AMBER = (1.0, 0.40, 0.12)  # the tall stair hall, where white walls would wash it out


def _corners(o) -> np.ndarray:
    v = np.empty(len(o.data.vertices) * 3)
    o.data.vertices.foreach_get("co", v)
    m = np.array(o.matrix_world)
    return v.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def _road_box(o, axes: Axes) -> tuple[float, float, float, float]:
    uv = np.array([axes.uv(x, y) for x, y, _ in _corners(o)])
    return (*uv.min(axis=0), *uv.max(axis=0))


def _pieces(o) -> list[tuple[np.ndarray, np.ndarray]]:
    """Boxes of the separate bodies in one object, for example the lamps of one ceiling."""
    parent = list(range(len(o.data.vertices)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for e in o.data.edges:
        a, b = find(e.vertices[0]), find(e.vertices[1])
        parent[a] = b
    # Exported corners may be split by normals: join bodies whose corners coincide.
    points = _corners(o)
    seen: dict[tuple, int] = {}
    for i, p in enumerate(np.round(points, 4)):
        k = seen.setdefault(tuple(p), i)
        parent[find(i)] = find(k)
    groups: dict[int, list[int]] = {}
    for i in range(len(points)):
        groups.setdefault(find(i), []).append(i)
    return [(points[g].min(axis=0), points[g].max(axis=0)) for g in groups.values()]


def dress(house, setting, lo, hi, front: float, lean: int, near_only: bool) -> list:
    """Plants, lawn and curtains. Returns every object it added."""
    axes = Axes(front)
    group = bpy.data.collections.new("Picture only")
    bpy.context.scene.collection.children.link(group)
    corners = [axes.uv(x, y) for x in (lo[0], hi[0]) for y in (lo[1], hi[1])]
    box = (min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners))
    parts = {str(o.get("component_id")): _road_box(o, axes) for o in setting}
    added = Nursery(group).place(planting(box, parts, lean > 0), axes)
    if not near_only:
        added += _lawn(group, [o for o in setting if o.get("component_type") == "LAWN"], axes, box)
    middle = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2])
    for o in house:
        if o.get("component_type") == "WINDOW" and str(o.get("component_id")).endswith("GLASS"):
            added += _curtains(group, o, middle)
    return added


def _lawn(group, areas, axes: Axes, house) -> list:
    """Real blades of grass where the camera is close enough to see them."""
    tiles = [grass_patch(s) for s in (1, 2)]
    out = []
    for o in areas:
        for a, b in _tops(o):
            a = np.maximum(a, [*np.minimum(axes.xy(house[0] - 7, house[1] - 3), axes.xy(house[2] + 7, house[3] + 12)), -1])
            b = np.minimum(b, [*np.maximum(axes.xy(house[0] - 7, house[1] - 3), axes.xy(house[2] + 7, house[3] + 12)), 9])
            size = b[:2] - a[:2]
            if (size < 0.12).any():
                continue
            n = np.maximum(1, np.round(size / 1.0)).astype(int)
            for i in range(n[0]):
                for j in range(n[1]):
                    k = bpy.data.objects.new("Lawn (picture only)", tiles[(i + j) % 2].data)
                    k.location = (a[0] + (i + 0.5) * size[0] / n[0], a[1] + (j + 0.5) * size[1] / n[1], b[2])
                    k.scale = (size[0] / n[0], size[1] / n[1], 1)
                    group.objects.link(k)
                    out.append(k)
    return out


def _tops(o) -> list[tuple[np.ndarray, np.ndarray]]:
    """Rectangles that roughly cover the top of a ground part, clear of its rounded corners."""
    out = []
    for lo, hi in _pieces(o):
        grow = 0.0 if "YARD" in str(o.get("component_id")) else 0.10
        out.append((np.array([lo[0] + grow, lo[1] + grow, lo[2]]), np.array([hi[0] - grow, hi[1] - grow, hi[2]])))
    return out


def _curtains(group, glass, middle) -> list:
    """Two light curtains drawn to the sides, behind every window of the house."""
    p = _corners(glass)
    lo, hi = p.min(axis=0), p.max(axis=0)
    size = hi - lo
    thin = int(np.argmin(size[:2]))
    if size[thin] > 0.05 or size[2] < 0.7:
        return []  # not square to the axes, or too small for a curtain
    along = 1 - thin
    side = 1.0 if middle[thin] > lo[thin] else -1.0
    points, quads = [], []
    for a, b in ((lo[along], lo[along] + 0.27 * size[along]), (hi[along] - 0.27 * size[along], hi[along])):
        n = 40
        k = len(points)
        for i in range(n + 1):
            q = [0.0, 0.0, 0.0]
            q[along] = a + (b - a) * i / n
            q[thin] = lo[thin] + side * (0.16 + 0.025 * math.sin(i * 1.25) + 0.008 * math.sin(i * 0.7))
            points += [(q[0], q[1], lo[2] - 0.05), (q[0], q[1], hi[2] + 0.03)]
        quads += [(k + 2 * i, k + 2 * i + 1, k + 2 * i + 3, k + 2 * i + 2) for i in range(n)]
    me = bpy.data.meshes.new("Curtain")
    me.from_pydata(points, [], quads)
    me.materials.append(_cloth())
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
    o = bpy.data.objects.new("Curtain (picture only)", me)
    group.objects.link(o)
    return [o]


def _cloth():
    mat = bpy.data.materials.get("Curtain")
    if mat:
        return mat
    mat = bpy.data.materials.new("Curtain")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value, shader.inputs["Roughness"].default_value = (0.80, 0.72, 0.58, 1), 0.9
    through, mix = nodes.new("ShaderNodeBsdfTranslucent"), nodes.new("ShaderNodeMixShader")
    through.inputs["Color"].default_value = (0.85, 0.75, 0.58, 1)
    mix.inputs["Fac"].default_value = 0.5
    out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    links.new(shader.outputs["BSDF"], mix.inputs[1])
    links.new(through.outputs["BSDF"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def light_up(objects, lo, hi, strength: float) -> list:
    """Real light at every lamp in the model, and a warm room behind every window."""
    if strength <= 0:
        return []
    out = []
    middle = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2])

    def lamp(kind, at, watts, color=WARM, turn=None, cone=100.0, size=0.04) -> None:
        data = bpy.data.lights.new("Lamp", kind)
        data.energy, data.color = watts * strength, color
        data.shadow_soft_size = size
        if kind == "SPOT":
            data.spot_size, data.spot_blend = math.radians(cone), 0.7
        o = bpy.data.objects.new("Lamp (picture only)", data)
        o.location = tuple(map(float, at))
        o.rotation_euler = turn or (0, 0, 0)
        bpy.context.scene.collection.objects.link(o)
        out.append(o)

    for o in objects:
        kind, cid = o.get("component_type"), str(o.get("component_id"))
        if kind == "LIGHT" and cid.endswith("DOWN"):
            for a, b in _pieces(o):
                lamp("SPOT", [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, a[2] - 0.02], 95, cone=115)
        elif kind == "LIGHT" and cid.endswith("GLOW"):
            for a, b in _pieces(o):
                centre = (a + b) / 2
                up = any(
                    q.get("component_id") == cid.removesuffix("-GLOW") and np.any([abs(d[2] - a[2]) < 0.02 for _, d in _pieces(q)])
                    for q in objects
                )
                lamp("SPOT", [*centre[:2], b[2] + 0.02 if up else a[2] - 0.02], 34, turn=(math.pi, 0, 0) if up else None, cone=95)
        elif kind == "WINDOW" and cid.endswith("GLASS"):
            p = _corners(o)
            a, b = p.min(axis=0), p.max(axis=0)
            thin = int(np.argmin((b - a)[:2]))
            at = (a + b) / 2
            at[thin] += 1.4 if middle[thin] > at[thin] else -1.4
            at[2] = b[2] + 0.05
            lamp("POINT", at, 45 * min(2.0, max(0.4, (b - a)[1 - thin] * (b - a)[2])), ROOM, size=0.12)
        elif kind == "STAIR_ROOF":
            p = _corners(o)
            a, b = p.min(axis=0), p.max(axis=0)
            for t in (0.3, 0.7):
                lamp("POINT", [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] - 0.35], 130, AMBER, size=0.15)
                lamp("POINT", [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] - 2.6], 80, AMBER, size=0.15)
    return out

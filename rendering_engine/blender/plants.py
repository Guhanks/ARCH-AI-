"""Plants for presentation pictures: downloaded models where they are installed, palms and grass grown here."""

from __future__ import annotations

import math
import os
import random
from pathlib import Path

import bpy
import numpy as np

from rendering_engine.surroundings import Axes, Plant

LIBRARY = Path(os.environ.get("AIEA_ASSETS") or Path(__file__).resolve().parents[2] / "assets" / "library")
#: kind -> (file, objects that make up one plant each)
MODELS = {
    "tree": ("jacaranda_tree", [["jacaranda_tree_LOD1"]]),
    "bush": ("pachira_aquatica_01", [["pachira_aquatica_01_leaves_d", "pachira_aquatica_01_bark_d"]]),
    "young": ("pachira_aquatica_01", [["pachira_aquatica_01_leaves_d", "pachira_aquatica_01_bark_d"]]),
    "nest": ("anthurium_botany_01", [["anthurium_botany_01_a"], ["anthurium_botany_01_b"], ["anthurium_botany_01_c"]]),
    "fern": ("fern_02", [["fern_02_a"], ["fern_02_b"], ["fern_02_c"]]),
    "leafy": ("calathea_orbifolia_01", [["calathea_orbifolia_01_a"], ["calathea_orbifolia_01_b"], ["calathea_orbifolia_01_c"]]),
}
STAND_IN = {"tree": "crown", "bush": "crown", "young": "crown", "far": "crown", "nest": "areca", "fern": "areca", "leafy": "areca"}


class Nursery:
    """Creates each kind of plant once and places linked copies of it."""

    def __init__(self, parent: bpy.types.Collection) -> None:
        self.parent = parent
        self.kinds: dict[str, list[list[bpy.types.Object]]] = {}
        self.rng = random.Random(11)

    def place(self, plants: list[Plant], axes: Axes) -> list[bpy.types.Object]:
        placed = []
        for p in plants:
            forms = self._forms(p.kind)
            form = forms[self.rng.randrange(len(forms))]
            x, y = axes.xy(p.u, p.v)
            stretch = 2.35 if p.kind == "young" else 1.0
            for part in form:
                o = bpy.data.objects.new(f"{p.kind} (picture only)", part.data)
                o.location = (x, y, p.z)
                o.rotation_euler = (0, 0, math.radians(p.turn))
                o.scale = (p.scale * stretch * (0.8 if p.kind == "young" else 1),) * 2 + (p.scale * stretch,)
                self.parent.objects.link(o)
                if p.kind in ("far", "near"):  # trees beside the camera must not shade the house
                    o.visible_shadow = o.visible_diffuse = False
                placed.append(o)
        return placed

    def _forms(self, kind: str) -> list[list[bpy.types.Object]]:
        if kind not in self.kinds:
            self.kinds[kind] = self._make(kind)
        return self.kinds[kind]

    def _make(self, kind: str) -> list[list[bpy.types.Object]]:
        if kind == "palm":
            return [[_palm(3)]]
        if kind == "areca":
            return [[_areca(seed)] for seed in (1, 2, 3)]
        if kind == "crown":
            return [[_crown(5)]]
        if kind == "shrub":
            return [[_mound(seed, 2600, (0.34, 0.34, 0.24), 0.034)] for seed in (1, 2, 3)]
        if kind == "hedge":
            return [[_mound(seed, 26000, (1.25, 1.05, 1.45), 0.062)] for seed in (4, 5)]
        if kind in ("far", "near"):
            return self._forms("tree")
        name, forms = MODELS[kind]
        path = LIBRARY / "plants" / name / f"{name}.blend"
        if not path.exists():
            return self._forms(STAND_IN[kind])
        wanted = [n for form in forms for n in form]
        with bpy.data.libraries.load(str(path), link=False) as (source, target):
            target.objects = [n for n in wanted if n in source.objects]
        found = {o.name.split(".")[0]: _settled(o) for o in target.objects if o}
        ready = [[found[n] for n in form if n in found] for form in forms]
        return [f for f in ready if f] or self._forms(STAND_IN[kind])


def _settled(o):
    """Work modifiers into the mesh once, so that all copies can share it."""
    if not o.modifiers:
        return o
    for m in o.modifiers:
        if m.type == "SUBSURF":
            m.levels = 1
        elif m.type == "NODES":
            m.show_viewport = False
    scene = bpy.context.scene.collection
    scene.objects.link(o)
    bpy.context.view_layer.update()
    mesh = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    scene.objects.unlink(o)
    return bpy.data.objects.new(o.name, mesh)


def _mesh(name: str, points: np.ndarray, quads: np.ndarray, materials, slots: np.ndarray | None = None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(points.tolist(), [], quads.tolist())
    for m in materials:
        me.materials.append(m)
    if slots is not None:
        me.polygons.foreach_set("material_index", slots.astype(np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
    me.update()
    return bpy.data.objects.new(name, me)


def leaf_material(name: str, light: tuple[float, float, float], dark: tuple[float, float, float]):
    """Leaves let some light through and no two have quite the same green."""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.42
    vary, ramp = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (*dark, 1), (*light, 1)
    links.new(vary.outputs["Random Per Island"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    through, mix = nodes.new("ShaderNodeBsdfTranslucent"), nodes.new("ShaderNodeMixShader")
    links.new(ramp.outputs["Color"], through.inputs["Color"])
    mix.inputs["Fac"].default_value = 0.35
    out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    links.new(shader.outputs["BSDF"], mix.inputs[1])
    links.new(through.outputs["BSDF"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def _bark():
    mat = bpy.data.materials.get("Palm trunk")
    if mat:
        return mat
    mat = bpy.data.materials.new("Palm trunk")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    noise, ramp = nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeValToRGB")
    noise.inputs["Scale"].default_value = 9
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (0.10, 0.075, 0.05, 1), (0.30, 0.24, 0.17, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
    nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    return mat


def _frond(rng, base, heading, rise, length, leaflets, reach, width, droop, bare):
    """One palm leaf: a bending rib with narrow leaflets hanging from both sides."""
    points, quads = [], []
    h = np.array([math.cos(heading), math.sin(heading), 0.0])
    across = np.array([-h[1], h[0], 0.0])
    n = 14
    rib, tangent = [np.array(base, dtype=float)], []
    for i in range(n):
        a = rise - droop * ((i + 0.5) / n) ** 1.35
        t = h * math.cos(a) + np.array([0, 0, math.sin(a)])
        tangent.append(t)
        rib.append(rib[-1] + t * length / n)
    tangent.append(tangent[-1])

    def at(s):
        k = min(n - 1, int(s * n))
        f = s * n - k
        return rib[k] * (1 - f) + rib[k + 1] * f, tangent[k]

    for i in range(n):  # the rib itself, a thin flat strip
        w0, w1 = 0.022 * (1 - i / n) * length ** 0.5, 0.022 * (1 - (i + 1) / n) * length ** 0.5
        k = len(points)
        points += [rib[i] - across * w0, rib[i] + across * w0, rib[i + 1] + across * w1, rib[i + 1] - across * w1]
        quads.append((k, k + 1, k + 2, k + 3))
    for side in (-1, 1):
        for j in range(leaflets):
            s = bare + (1 - bare) * (j + 0.5 + rng.uniform(-0.2, 0.2)) / leaflets
            p, t = at(min(0.999, s))
            size = reach * (math.sin(math.pi * min(1.0, 0.18 + 0.80 * s)) ** 0.75) * rng.uniform(0.88, 1.08)
            up = np.cross(t, across)
            out = across * side * 0.80 + t * 0.55 + up * rng.uniform(0.10, 0.30)
            out /= np.linalg.norm(out)
            q, spine = p.copy(), [p.copy()]
            for step in range(3):
                out = out + np.array([0, 0, -0.26 - 0.10 * step])
                out /= np.linalg.norm(out)
                q = q + out * size / 3
                spine.append(q.copy())
            k = len(points)
            for m, frac in zip(spine, (0.55, 1.0, 0.75, 0.05), strict=True):
                points += [m - t * width * frac / 2, m + t * width * frac / 2]
            quads += [(k + 2 * m, k + 2 * m + 1, k + 2 * m + 3, k + 2 * m + 2) for m in range(3)]
    return points, quads


def _join(pieces):
    points, quads, slots = [], [], []
    for (p, q), slot in pieces:
        k = len(points)
        points += p
        quads += [tuple(i + k for i in face) for face in q]
        slots += [slot] * len(q)
    return np.array(points), np.array(quads), np.array(slots)


def _tube(path, radii, sides=10):
    points, quads = [], []
    for c, r in zip(path, radii, strict=True):
        points += [np.array(c) + r * np.array([math.cos(2 * math.pi * i / sides), math.sin(2 * math.pi * i / sides), 0]) for i in range(sides)]
    for i in range(len(path) - 1):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            quads.append((a, b, b + sides, a + sides))
    return points, quads


def _palm(seed: int):
    """A coconut palm about eight metres high."""
    rng = random.Random(seed)
    n, tall = 60, 5.9
    path = [(0.55 * (i / n) ** 2, 0.18 * math.sin(2.2 * i / n), tall * i / n) for i in range(n + 1)]
    radii = [(0.17 - 0.06 * i / n + 0.10 * math.exp(-9 * i / n)) * (1.07 if i % 2 else 0.97) for i in range(n + 1)]
    pieces = [(_tube(path, radii), 1)]
    top = np.array(path[-1])
    for i in range(26):
        t = i / 25
        rise = math.radians(82 - 105 * t) + rng.uniform(-0.08, 0.08)
        pieces.append((_frond(rng, top + np.array([0, 0, 0.1 - 0.15 * t]), i * 2.399963, rise, rng.uniform(2.3, 2.9), 58, 0.62, 0.045,
                              math.radians(rng.uniform(62, 92)), 0.12), 0))  # fmt: skip
    points, quads, slots = _join(pieces)
    green = leaf_material("Palm leaf", (0.16, 0.25, 0.045), (0.055, 0.12, 0.02))
    return _mesh("Palm", points, quads, [green, _bark()], slots)


def _areca(seed: int):
    """A clump of arching fronds about one and a half metres high."""
    rng = random.Random(seed)
    pieces = []
    for i in range(26):
        t = i / 25
        at = (rng.uniform(-0.07, 0.07), rng.uniform(-0.07, 0.07), 0.0)
        pieces.append((_frond(rng, at, i * 2.399963 + rng.uniform(-0.3, 0.3), math.radians(90 - 30 * t), rng.uniform(1.2, 1.8), 40, 0.30,
                              0.026, math.radians(rng.uniform(38, 74)), 0.24), 0))  # fmt: skip
    points, quads, slots = _join(pieces)
    green = leaf_material("Areca leaf", (0.30, 0.42, 0.08), (0.10, 0.22, 0.03))
    return _mesh("Areca", points, quads, [green], slots)


def _crown(seed: int):
    """A plain leafy tree, used when the plant models are not installed."""
    rng = np.random.default_rng(seed)
    n = 9000
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    centres = d * (0.75 + 0.25 * rng.random((n, 1))) * np.array([0.75, 0.75, 0.6]) + np.array([0, 0, 1.15])
    a, b = rng.normal(size=(n, 3)), rng.normal(size=(n, 3))
    a *= 0.05 / np.linalg.norm(a, axis=1, keepdims=True)
    b *= 0.028 / np.linalg.norm(b, axis=1, keepdims=True)
    points = np.stack([centres - a - b, centres + a - b, centres + a + b, centres - a + b], axis=1).reshape(-1, 3)
    trunk, faces = _tube([(0, 0, 0), (0, 0, 1.0)], [0.05, 0.035])
    quads = np.concatenate([np.arange(4 * n).reshape(-1, 4), np.array(faces) + 4 * n])
    slots = np.concatenate([np.zeros(n), np.ones(len(faces))])
    green = leaf_material("Tree leaf", (0.10, 0.20, 0.035), (0.03, 0.08, 0.012))
    return _mesh("Tree", np.concatenate([points, np.array(trunk)]), quads, [green, _bark()], slots)


def _mound(seed: int, leaves: int, half: tuple[float, float, float], leaf: float):
    """A dense clipped shrub: leaves near the surface of an uneven dome that starts at the ground."""
    rng = np.random.default_rng(seed)
    d = rng.normal(size=(leaves, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    bumps = sum(0.07 * np.sin(d @ rng.normal(size=3) * f + rng.uniform(0, 6)) for f in (3, 5, 8))
    centres = d * (1 + bumps - 0.30 * rng.random(leaves) ** 2)[:, None] * half + [0, 0, half[2] * 0.92]
    centres = centres[centres[:, 2] > 0.01]
    n = len(centres)
    out = centres - [0, 0, half[2] * 0.6]
    out = out / np.linalg.norm(out, axis=1, keepdims=True) + rng.normal(scale=0.55, size=(n, 3)) + [0, 0, 0.35]
    out /= np.linalg.norm(out, axis=1, keepdims=True)
    side = np.cross(out, rng.normal(size=(n, 3)))
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    size = leaf * rng.uniform(0.7, 1.25, (n, 1))
    points = np.stack([centres, centres + out * size * 0.55 + side * size * 0.30, centres + out * size * 1.15,
                       centres + out * size * 0.55 - side * size * 0.30], axis=1).reshape(-1, 3)  # fmt: skip
    green = leaf_material("Shrub leaf", (0.15, 0.29, 0.055), (0.035, 0.10, 0.018))
    return _mesh("Shrub", points, np.arange(4 * n).reshape(-1, 4), [green])


def grass_patch(seed: int, size: float = 1.0, blades: int = 5200, tall: float = 0.055):
    """One square metre of lawn, laid like tiles."""
    rng = np.random.default_rng(seed)
    base = np.column_stack([rng.random((blades, 2)) * size - size / 2, np.zeros(blades)])
    turn, lean = rng.random(blades) * 2 * np.pi, rng.uniform(0.1, 0.75, blades)
    h = tall * rng.uniform(0.55, 1.25, blades)
    side = np.column_stack([np.cos(turn), np.sin(turn), np.zeros(blades)]) * 0.0022
    way = np.column_stack([-np.sin(turn), np.cos(turn), np.zeros(blades)])
    middle = base + way * (h * lean * 0.35)[:, None] + np.array([0, 0, 1]) * (h * 0.6)[:, None]
    tip = base + way * (h * lean)[:, None] + np.array([0, 0, 1]) * h[:, None]
    points = np.stack([base - side, base + side, middle + side * 0.8, middle - side * 0.8, tip + side * 0.1, tip - side * 0.1], axis=1)
    k = np.arange(blades)[:, None] * 6
    quads = np.concatenate([k + np.array([0, 1, 2, 3]), k + np.array([3, 2, 4, 5])])
    green = leaf_material("Lawn blade", (0.20, 0.33, 0.06), (0.06, 0.15, 0.02))
    return _mesh("Lawn", points.reshape(-1, 3), quads, [green])

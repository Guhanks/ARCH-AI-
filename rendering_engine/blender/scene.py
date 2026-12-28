"""Blender side of rendering. Runs only in the ``worker-blender`` container.

The model comes in as the validated GLB and is never edited: this module adds light,
sky, a neutral ground and cameras, and sets how glass looks.
"""

from __future__ import annotations

import json
import math
import time
from collections.abc import Callable
from pathlib import Path

import bpy
from mathutils import Matrix

from rendering_engine.cameras import BEARINGS, Camera, camera
from rendering_engine.presets import LIGHTING, Lighting, Sun, place_sun
from rendering_engine.quality_profiles import PROFILES, Profile
from shared.contracts.export import RenderTask


def render(glb: Path, task: RenderTask, out: Path, progress: Callable[[int, int, str], None]) -> dict:
    """Render every requested view, plus one mask per view for the visual check."""
    out.mkdir(parents=True, exist_ok=True)
    objects = load(glb)
    organise(objects)
    lo, hi = bounds(objects)
    profile, preset = PROFILES[task.quality], LIGHTING[task.lighting]
    front = task.front_direction if task.front_direction is not None else 270.0
    sun = place_sun(front, preset, task.north_angle, task.latitude)
    _materials(task)
    ground = _ground(lo, hi)
    lamp = _light(preset, sun)
    _settings(profile, preset)
    views = []
    for i, view in enumerate(task.views):
        progress(i, len(task.views), view)
        cam = camera(view, lo, hi, front, profile.width, profile.height)
        _aim(cam)
        if sun.basis == "PRESENTATION":  # studio light follows the camera so no side is left in the dark
            behind = 180 if abs(BEARINGS[view]) > 100 else 0
            _point(lamp, front + behind - 40 if view != "right" else front + 40, sun.altitude)
        started = time.time()
        _shoot(out / f"{view}.png")
        seconds = time.time() - started
        _mask(out / f"{view}_mask.png", ground, profile)
        views.append({"view": view, "camera": cam.to_dict(), "seconds": round(seconds, 2)})
    if task.save_blend:
        save_blend(out / "model.blend")
    info = {"views": views, "sun": {"plan_angle": sun.plan_angle, "altitude": sun.altitude, "basis": sun.basis},
            "blender": bpy.app.version_string, "glb_sha256": task.glb_sha256}  # fmt: skip
    (out / "render.json").write_text(json.dumps(info))
    if task.save_blend:  # last, because reopening the file replaces the scene
        (out / "blend.json").write_text(json.dumps(read_back(out / "model.blend")))
    return info


def read_back(path: Path) -> dict:
    """Reopen a saved .blend and report the box of every component, for the export check."""
    bpy.ops.wm.open_mainfile(filepath=str(path))
    out = {}
    for o in bpy.data.objects:
        if o.type == "MESH" and o.get("component_id"):
            lo, hi = bounds([o])
            out[str(o["component_id"])] = [lo, hi]
    return out


def load(glb: Path) -> list:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb), merge_vertices=True)
    return [o for o in bpy.data.objects if o.type == "MESH"]


def organise(objects: list) -> None:
    """One collection per floor, then per kind, so the .blend is easy to edit."""
    root = bpy.context.scene.collection
    for o in objects:
        floor = str(o.get("floor_id") or "Site")
        kind = str(o.get("component_type") or "Other").replace("_", " ").title()
        level = bpy.data.collections.get(floor) or _collection(root, floor)
        name = f"{floor} {kind}"
        group = bpy.data.collections.get(name) or _collection(level, name)
        for c in list(o.users_collection):
            c.objects.unlink(o)
        group.objects.link(o)
        world = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = world
    for o in [o for o in bpy.data.objects if o.type == "EMPTY"]:
        bpy.data.objects.remove(o)


def _collection(parent, name):
    c = bpy.data.collections.new(name)
    parent.children.link(c)
    return c


def bounds(objects: list):
    points = [o.matrix_world @ v.co for o in objects for v in o.data.vertices]
    return tuple(min(p[i] for p in points) for i in range(3)), tuple(max(p[i] for p in points) for i in range(3))


def _materials(task: RenderTask) -> None:
    for spec in task.materials:
        mat = bpy.data.materials.get(spec.material_id)
        if mat is None or not mat.use_nodes:
            continue
        shader = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if shader is None:
            continue
        if spec.transmission:
            shader.inputs["Transmission Weight"].default_value = spec.transmission
            shader.inputs["Alpha"].default_value = 1.0
            shader.inputs["Roughness"].default_value = 0.02
            shader.inputs["IOR"].default_value = 1.45


def _ground(lo, hi):
    size = max(hi[0] - lo[0], hi[1] - lo[1])
    x, y = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    bpy.ops.mesh.primitive_circle_add(vertices=96, radius=size * 14 + 60, fill_type="NGON", location=(x, y, lo[2] - 0.002))
    ground = bpy.context.object
    ground.name = "Neutral ground (not from the drawings)"
    mat = bpy.data.materials.new("Neutral ground")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.95
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 8.0
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.10, 0.14, 0.055, 1)
    ramp.color_ramp.elements[1].color = (0.21, 0.24, 0.11, 1)
    coords = nodes.new("ShaderNodeTexCoord")
    links.new(coords.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    ground.data.materials.append(mat)
    return ground


def _point(lamp, plan_angle: float, altitude: float) -> None:
    """A sun lamp shines along its local -Z."""
    lamp.rotation_euler = (math.radians(90 - altitude), 0, math.radians(plan_angle + 90))


def _light(preset: Lighting, sun: Sun):
    data = bpy.data.lights.new("Sun", "SUN")
    data.energy, data.angle, data.color = preset.sun_strength, math.radians(preset.sun_size), preset.sun_color
    lamp = bpy.data.objects.new(f"Sun ({sun.basis.lower()})", data)
    bpy.context.scene.collection.objects.link(lamp)
    _point(lamp, sun.plan_angle, sun.altitude)
    world = bpy.data.worlds.new("Sky")
    bpy.context.scene.world = world
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    back = nodes["Background"]
    back.inputs["Strength"].default_value = preset.sky_strength
    coords, split, ramp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.0, (*preset.sky_horizon, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.55, (*preset.sky_top, 1)
    links.new(coords.outputs["Generated"], split.inputs["Vector"])
    links.new(split.outputs["Z"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], back.inputs["Color"])
    return lamp


def _settings(profile: Profile, preset: Lighting) -> None:
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.cycles.samples = profile.samples
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = profile.noise_threshold
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 8
    s.cycles.sample_clamp_indirect = 8.0
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = profile.width, profile.height, 100
    s.render.image_settings.file_format = "PNG"
    s.render.use_persistent_data = True
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.view_settings.exposure = preset.exposure + 0.35


def _aim(c: Camera) -> None:
    data = bpy.data.cameras.new(c.view)
    data.sensor_fit = "HORIZONTAL"
    data.clip_end = 5000
    if c.orthographic:
        data.type, data.ortho_scale = "ORTHO", c.ortho_width
    else:
        data.angle_x = math.radians(c.fov_x)
        data.shift_y = c.shift_y
    lens = bpy.data.objects.new(f"Camera {c.view}", data)
    bpy.context.scene.collection.objects.link(lens)
    back = tuple(-v for v in c.forward)
    lens.matrix_world = Matrix(
        [[c.right[i], c.up[i], back[i], c.position[i]] for i in range(3)] + [[0, 0, 0, 1]]
    )
    bpy.context.scene.camera = lens


def _shoot(path: Path) -> None:
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def _mask(path: Path, ground, profile: Profile) -> None:
    """Which pixels show the building: one flat sample with the ground hidden."""
    s = bpy.context.scene
    layer = s.view_layers[0]
    kept = (s.cycles.samples, s.cycles.use_denoising, s.render.film_transparent, s.render.resolution_percentage)
    flat = bpy.data.materials.get("Mask") or bpy.data.materials.new("Mask")
    ground.hide_render = True
    layer.material_override = flat
    s.cycles.samples, s.cycles.use_denoising, s.render.film_transparent = 1, False, True
    s.render.resolution_percentage = max(1, round(100 * 480 / profile.width))
    s.render.image_settings.color_mode = "RGBA"
    _shoot(path)
    ground.hide_render = False
    layer.material_override = None
    s.cycles.samples, s.cycles.use_denoising, s.render.film_transparent, s.render.resolution_percentage = kept
    s.render.image_settings.color_mode = "RGB"


def save_blend(path: Path) -> None:
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)

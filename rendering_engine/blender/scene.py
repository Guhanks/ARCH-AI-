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

from rendering_engine.blender.dressing import dress, light_up
from rendering_engine.blender.plants import LIBRARY
from rendering_engine.cameras import BEARINGS, ELEVATIONS, Camera, camera, frame_size
from rendering_engine.presets import LIGHTING, SKY_SUN, Lighting, Sun, place_sun
from rendering_engine.quality_profiles import PROFILES, Profile
from rendering_engine.surroundings import Axes
from shared.contracts.export import RenderTask

PHOTOS = Path(__file__).resolve().parents[2] / "assets" / "textures"


def render(glb: Path, task: RenderTask, out: Path, progress: Callable[[int, int, str], None]) -> dict:
    """Render every requested view, plus one mask per view for the visual check."""
    out.mkdir(parents=True, exist_ok=True)
    objects = load(glb)
    organise(objects)
    # The setting (garden, gate, road) belongs to no floor. Cameras and checks look at the building only.
    house = [o for o in objects if o.get("floor_id")]
    setting = [o for o in objects if not o.get("floor_id")]
    lo, hi = bounds(house)
    profile, preset = PROFILES[task.quality], LIGHTING[task.lighting]
    front = task.front_direction if task.front_direction is not None else 270.0
    lean = _entrance_side(house, lo, hi, front)
    sun = place_sun(front, preset, task.north_angle, task.latitude)
    _materials(task, preset)
    ground = _ground(lo, hi, 0.09 if setting else 0.002)
    lamp = _light(preset, sun)
    _settings(profile, preset)
    dressed = [v for v in task.views if v not in ELEVATIONS]
    dressing = []
    if dressed and task.surroundings:
        dressing = dress(house, setting, lo, hi, front, lean, near_only="street" not in dressed)
    dressing += light_up(house + setting, lo, hi, preset.lamps)
    views = []
    for i, view in enumerate(task.views):
        progress(i, len(task.views), view)
        for o in setting + dressing:
            o.hide_render = view in ELEVATIONS and o.type != "LIGHT"
        cam = camera(view, lo, hi, front, *frame_size(view, profile.width, profile.height), lean)
        _aim(cam)
        if sun.basis == "PRESENTATION":  # studio light follows the camera so no side is left in the dark
            behind = 180 if abs(BEARINGS[view]) > 100 else 0
            _point(lamp, front + behind - 40 if view != "right" else front + 40, sun.altitude)
        started = time.time()
        _shoot(out / f"{view}.png")
        seconds = time.time() - started
        _mask(out / f"{view}_mask.png", [ground, *setting, *dressing], profile)
        views.append({"view": view, "camera": cam.to_dict(), "seconds": round(seconds, 2)})
    if task.save_blend:
        for o in dressing:  # the editable file holds the model, not the picture's plants and lamps
            bpy.data.objects.remove(o)
        for o in setting:
            o.hide_render = False
        bpy.data.orphans_purge(do_recursive=True)
        save_blend(out / "model.blend")
    info = {"views": views, "sun": {"plan_angle": sun.plan_angle, "altitude": sun.altitude, "basis": sun.basis},
            "blender": bpy.app.version_string, "glb_sha256": task.glb_sha256}  # fmt: skip
    (out / "render.json").write_text(json.dumps(info))
    if task.save_blend:  # last, because reopening the file replaces the scene
        (out / "blend.json").write_text(json.dumps(read_back(out / "model.blend")))
    return info


def _entrance_side(house, lo, hi, front: float) -> int:
    """1 when the portico stands on the right as seen from the road, otherwise -1."""
    axes = Axes(front)
    porch = [o for o in house if o.get("component_type") == "PORCH_ROOF"]
    if not porch:
        return -1
    a, b = bounds(porch)
    u, _ = axes.uv((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    m, _ = axes.uv((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2)
    return 1 if u >= m else -1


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


def _materials(task: RenderTask, preset: Lighting) -> None:
    for spec in task.materials:
        mat = bpy.data.materials.get(spec.material_id)
        if mat is None or not mat.use_nodes:
            continue
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        shader = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
        if shader is None:
            continue
        if spec.transmission:
            _glass(mat)
        if spec.emission:
            shader.inputs["Emission Color"].default_value = shader.inputs["Base Color"].default_value
            shader.inputs["Emission Strength"].default_value = max(1.0, spec.emission * preset.lamps)
        if spec.texture == "ASPHALT" and preset.lamps >= 1:  # slightly damp in the evening, so lamps glint on it
            noise, ramp = nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeMapRange")
            coords = nodes.new("ShaderNodeTexCoord")
            links.new(coords.outputs["Object"], noise.inputs["Vector"])
            noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 0.55, 3
            ramp.inputs["From Min"].default_value, ramp.inputs["From Max"].default_value = 0.35, 0.65
            ramp.inputs["To Min"].default_value, ramp.inputs["To Max"].default_value = 0.16, 0.42
            links.new(noise.outputs["Fac"], ramp.inputs["Value"])
            for old in list(shader.inputs["Roughness"].links):
                links.remove(old)
            links.new(ramp.outputs["Result"], shader.inputs["Roughness"])


def _glass(mat) -> None:
    """Window glass: lets light straight through and mirrors the sky more at a flat angle."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    clear, mirror, mix = (nodes.new(f"ShaderNode{k}") for k in ("BsdfTransparent", "BsdfAnisotropic", "MixShader"))
    fresnel = nodes.new("ShaderNodeFresnel")
    fresnel.inputs["IOR"].default_value = 1.62
    clear.inputs["Color"].default_value = (0.86, 0.90, 0.90, 1)
    mirror.inputs["Roughness"].default_value = 0.0
    # Mirror only on the way in: on the way out the maths would trap flat-angled views inside the pane.
    face, outside = nodes.new("ShaderNodeNewGeometry"), nodes.new("ShaderNodeMath")
    outside.operation, outside.inputs[1].default_value = "MULTIPLY_ADD", -1.0
    front = nodes.new("ShaderNodeMath")
    front.operation = "MULTIPLY"
    links.new(face.outputs["Backfacing"], outside.inputs[0])
    outside.inputs[2].default_value = 1.0
    links.new(outside.outputs["Value"], front.inputs[0])
    links.new(fresnel.outputs["Fac"], front.inputs[1])
    links.new(front.outputs["Value"], mix.inputs["Fac"])
    links.new(clear.outputs["BSDF"], mix.inputs[1])
    links.new(mirror.outputs["BSDF"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])


def _ground(lo, hi, drop: float):
    size = max(hi[0] - lo[0], hi[1] - lo[1])
    x, y = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    bpy.ops.mesh.primitive_circle_add(vertices=96, radius=size * 14 + 60, fill_type="NGON", location=(x, y, lo[2] - drop))
    ground = bpy.context.object
    ground.name = "Neutral ground (not from the drawings)"
    mat = bpy.data.materials.new("Neutral ground")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.95
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.35
    noise.inputs["Detail"].default_value = 8.0
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.26, 0.50, 0.24, 1)
    ramp.color_ramp.elements[1].color = (0.55, 0.88, 0.45, 1)
    coords = nodes.new("ShaderNodeTexCoord")
    links.new(coords.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    picture = bpy.data.images.load(str(PHOTOS / "grass_c.jpg"), check_existing=True)
    sizes = nodes.new("ShaderNodeMixRGB")  # two sizes, one turned, so that no pattern repeats
    sizes.inputs["Fac"].default_value = 0.5
    for k, (metres, turn) in enumerate(((1.7, 0.0), (5.3, 0.7))):
        place, image = nodes.new("ShaderNodeMapping"), nodes.new("ShaderNodeTexImage")
        place.inputs["Scale"].default_value = (1 / metres,) * 3
        place.inputs["Rotation"].default_value = (0, 0, turn)
        image.image = picture
        links.new(coords.outputs["Object"], place.inputs["Vector"])
        links.new(place.outputs["Vector"], image.inputs["Vector"])
        links.new(image.outputs["Color"], sizes.inputs[k + 1])
    tint, bump = nodes.new("ShaderNodeMixRGB"), nodes.new("ShaderNodeBump")
    tint.blend_type, tint.inputs["Fac"].default_value = "MULTIPLY", 1.0
    links.new(sizes.outputs["Color"], tint.inputs[1])
    links.new(ramp.outputs["Color"], tint.inputs[2])
    links.new(tint.outputs["Color"], shader.inputs["Base Color"])
    bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = 0.6, 0.05
    links.new(sizes.outputs["Color"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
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
    picture = LIBRARY / "skies" / f"{preset.sky}.hdr"
    if preset.sky and picture.exists():
        _photographed(nodes, links, back, picture, SKY_SUN[preset.sky] - sun.plan_angle + preset.sky_turn, preset.rich)
        return lamp
    coords, split, ramp = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ"), nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.0, (*preset.sky_horizon, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.55, (*preset.sky_top, 1)
    links.new(coords.outputs["Generated"], split.inputs["Vector"])
    links.new(split.outputs["Z"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], back.inputs["Color"])
    return lamp


def _photographed(nodes, links, back, picture: Path, turn: float, rich: float) -> None:
    """A real sky, turned so that its sun stands where the lamp is. The sun disc itself is taken out."""
    image = nodes.new("ShaderNodeTexEnvironment")
    image.image = bpy.data.images.load(str(picture), check_existing=True)
    coords, mapping = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeMapping")
    mapping.inputs["Rotation"].default_value[2] = math.radians(turn)
    limit = nodes.new("ShaderNodeVectorMath")
    limit.operation = "MINIMUM"
    limit.inputs[1].default_value = (6.0, 6.0, 6.0)
    links.new(coords.outputs["Generated"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], image.inputs["Vector"])
    links.new(image.outputs["Color"], limit.inputs[0])
    links.new(limit.outputs["Vector"], back.inputs["Color"])
    if rich == 1.0:
        return
    # Only what the camera sees directly gets more colour. The light on the house stays as photographed.
    seen, colour = nodes.new("ShaderNodeBackground"), nodes.new("ShaderNodeHueSaturation")
    path, mix = nodes.new("ShaderNodeLightPath"), nodes.new("ShaderNodeMixShader")
    colour.inputs["Saturation"].default_value, colour.inputs["Value"].default_value = rich, 0.85
    seen.inputs["Strength"].default_value = back.inputs["Strength"].default_value
    links.new(limit.outputs["Vector"], colour.inputs["Color"])
    links.new(colour.outputs["Color"], seen.inputs["Color"])
    links.new(path.outputs["Is Camera Ray"], mix.inputs["Fac"])
    links.new(back.outputs["Background"], mix.inputs[1])
    links.new(seen.outputs["Background"], mix.inputs[2])
    links.new(mix.outputs["Shader"], next(n for n in nodes if n.type == "OUTPUT_WORLD").inputs["Surface"])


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
    s.view_settings.look = preset.look
    s.view_settings.exposure = preset.exposure + 0.35


def _aim(c: Camera) -> None:
    data = bpy.data.cameras.new(c.view)
    data.sensor_fit = "HORIZONTAL"
    data.clip_end = 5000
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = c.width, c.height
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


def _mask(path: Path, others: list, profile: Profile) -> None:
    """Which pixels show the building: one flat sample with everything around it hidden."""
    s = bpy.context.scene
    layer = s.view_layers[0]
    kept = (s.cycles.samples, s.cycles.use_denoising, s.render.film_transparent, s.render.resolution_percentage)
    flat = bpy.data.materials.get("Mask") or bpy.data.materials.new("Mask")
    hidden = [(o, o.hide_render) for o in others]
    for o in others:
        o.hide_render = True
    layer.material_override = flat
    s.cycles.samples, s.cycles.use_denoising, s.render.film_transparent = 1, False, True
    s.render.resolution_percentage = max(1, round(100 * 480 / profile.width))
    s.render.image_settings.color_mode = "RGBA"
    _shoot(path)
    for o, was in hidden:
        o.hide_render = was
    layer.material_override = None
    s.cycles.samples, s.cycles.use_denoising, s.render.film_transparent, s.render.resolution_percentage = kept
    s.render.image_settings.color_mode = "RGB"


def save_blend(path: Path) -> None:
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)

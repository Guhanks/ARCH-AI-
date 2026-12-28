"""COLLADA 1.4.1 writer: one node per component, textures as separate files."""

from __future__ import annotations

import io

import collada
import numpy as np
from collada import material as cm
from collada import scene as cs
from collada import source as src

from geometry_engine.interchange.surface import corners
from geometry_engine.kernel.model import BuiltModel
from geometry_engine.textures import TILE_METRES, textures


def write_dae(model: BuiltModel) -> tuple[bytes, dict[str, bytes]]:
    """Returns the .dae file and the texture files it refers to by relative path."""
    doc = collada.Collada()
    doc.assetInfo.upaxis = collada.asset.UP_AXIS.Z_UP
    doc.assetInfo.unitname, doc.assetInfo.unitmeter = "meter", 1.0
    doc.assetInfo.contributors.append(collada.asset.Contributor(authoring_tool="AI Exterior Architect"))
    files: dict[str, bytes] = {}
    mats, scales = {}, {}
    for m in model.materials:
        rgb = [int(m.base_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        images = textures(m)
        params, diffuse = [], (*rgb, 1.0)
        if images:
            path = f"textures/{m.material_id}_color.jpg"
            files[path] = images[0]
            image = cm.CImage(f"{m.material_id}-image", path, doc)
            surface = cm.Surface(f"{m.material_id}-surface", image)
            sampler = cm.Sampler2D(f"{m.material_id}-sampler", surface)
            diffuse = cm.Map(sampler, "UVSET0")
            params = [surface, sampler]
            doc.images.append(image)
        effect = cm.Effect(f"{m.material_id}-effect", params, "phong", diffuse=diffuse, specular=(0.1, 0.1, 0.1, 1),
                           shininess=max(1.0, 80 * (1 - m.roughness)),
                           transparency=0.4 if m.transmission else None)  # fmt: skip
        mat = cm.Material(m.material_id, m.name, effect)
        doc.effects.append(effect)
        doc.materials.append(mat)
        mats[m.material_id] = mat
        scales[m.material_id] = 1 / TILE_METRES.get(m.texture, 1.0)
    floors: dict[str, list] = {}
    for part in model.parts:
        pos, nor, uv = corners(part.mesh)
        gid = f"{part.component_id}-mesh"
        sources = [
            src.FloatSource(f"{gid}-pos", pos.ravel(), ("X", "Y", "Z")),
            src.FloatSource(f"{gid}-nor", nor.ravel(), ("X", "Y", "Z")),
            src.FloatSource(f"{gid}-uv", (uv * scales[part.material_id]).ravel(), ("S", "T")),
        ]
        geom = collada.geometry.Geometry(doc, gid, part.name, sources)
        inputs = src.InputList()
        inputs.addInput(0, "VERTEX", f"#{gid}-pos")
        inputs.addInput(1, "NORMAL", f"#{gid}-nor")
        inputs.addInput(2, "TEXCOORD", f"#{gid}-uv", set="0")
        index = np.repeat(np.arange(len(pos)), 3)
        geom.primitives.append(geom.createTriangleSet(index, inputs, part.material_id))
        doc.geometries.append(geom)
        bind = cs.MaterialNode(part.material_id, mats[part.material_id], [("UVSET0", "TEXCOORD", "0")])
        node = cs.Node(part.component_id, children=[cs.GeometryNode(geom, [bind])])
        floors.setdefault(part.floor_id or "SITE", []).append(node)
    groups = [cs.Node(f"FLOOR-{k}", children=v) for k, v in floors.items()]
    doc.scenes.append(cs.Scene("scene", [cs.Node("BUILDING", children=groups)]))
    doc.scene = doc.scenes[0]
    out = io.BytesIO()
    doc.write(out)
    return out.getvalue(), files

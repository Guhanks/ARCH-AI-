"""Native .skp file through OpenSKP. SketchUp itself has not opened these files; exports say so."""

from __future__ import annotations

import openskp

from geometry_engine.kernel.faces import planar_faces
from geometry_engine.kernel.model import BuiltModel
from geometry_engine.textures import TILE_METRES, textures

INCH = 1 / 0.0254
DICTIONARY = "AIExteriorArchitect"
NOTICE = "Written by OpenSKP. Not verified in SketchUp."


def write_skp(model: BuiltModel) -> bytes:
    m = model.manifest
    doc = openskp.create(
        attribute_dict_name=DICTIONARY,
        attributes={
            "model_id": m.model_id, "project_id": m.project_id, "concept_id": m.concept_id,
            "building_version": m.building_version, "notice": NOTICE,
        },
    )  # fmt: skip
    materials = {}
    for mat in model.materials:
        rgb = tuple(int(mat.base_color[i : i + 2], 16) for i in (1, 3, 5))
        images = textures(mat)
        info = {"attribute_dict_name": DICTIONARY, "attributes": {"material_id": mat.material_id}}
        if images:
            size = TILE_METRES[mat.texture] * INCH
            materials[mat.material_id] = doc.add_texture_material_bytes(
                mat.name, images[0], size, size, filename=f"{mat.material_id}.jpg", **info
            )
        else:
            materials[mat.material_id] = doc.add_material(
                mat.name, rgb, opacity=0.4 if mat.transmission else None, **info
            )
    tags = {}
    for part in model.parts:
        label = part.component_type.replace("_", " ").title()
        if label not in tags:
            tags[label] = doc.add_layer(label)
    for part, record in zip(model.parts, m.components, strict=True):
        points = [tuple(float(c) * INCH for c in p) for p in part.mesh.vertices]
        attributes = {
            "component_id": record.component_id, "component_type": record.component_type.value,
            "source_id": record.source_id or "", "origin_type": record.origin_type.value,
            "floor_id": record.floor_id or "", "facade_id": record.facade_id or "", "host_id": record.host_id or "",
        }  # fmt: skip
        with doc.add_group(part.component_id, layer=tags[part.component_type.replace("_", " ").title()],
                           attributes=attributes, attribute_dict_name=DICTIONARY) as group:  # fmt: skip
            for face in planar_faces(part.mesh):
                group.add_face(
                    [points[i] for i in face.outer],
                    material=materials[part.material_id],
                    holes=[[points[i] for i in h] for h in face.holes],
                )
    return doc.to_bytes()

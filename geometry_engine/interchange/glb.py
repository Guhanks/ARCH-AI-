"""glTF 2.0 binary writer. Every component is its own node with its own IDs."""

from __future__ import annotations

import json
import struct

import numpy as np

from geometry_engine.interchange.surface import corners
from geometry_engine.kernel.model import BuiltModel
from geometry_engine.textures import TILE_METRES, roughness_map, srgb_to_linear, textures

FLOAT, ARRAY_BUFFER = 5126, 34962


def to_y_up(p: np.ndarray) -> np.ndarray:
    return np.stack([p[:, 0], p[:, 2], -p[:, 1]], axis=1)


class _Buffer:
    def __init__(self) -> None:
        self.data = bytearray()
        self.views: list[dict] = []
        self.accessors: list[dict] = []

    def add(self, raw: bytes, target: int | None = None) -> int:
        self.data += b"\0" * (-len(self.data) % 4)
        view = {"buffer": 0, "byteOffset": len(self.data), "byteLength": len(raw)}
        if target:
            view["target"] = target
        self.data += raw
        self.views.append(view)
        return len(self.views) - 1

    def floats(self, rows: np.ndarray, bounds: bool = False) -> int:
        rows = rows.astype("<f4")
        entry = {
            "bufferView": self.add(rows.tobytes(), ARRAY_BUFFER),
            "componentType": FLOAT,
            "count": len(rows),
            "type": f"VEC{rows.shape[1]}",
        }
        if bounds:
            entry["min"] = [float(v) for v in rows.min(axis=0)]
            entry["max"] = [float(v) for v in rows.max(axis=0)]
        self.accessors.append(entry)
        return len(self.accessors) - 1


def write_glb(model: BuiltModel) -> bytes:
    buf = _Buffer()
    doc: dict = {
        "asset": {"version": "2.0", "generator": "AI Exterior Architect"},
        "scene": 0,
        "nodes": [],
        "meshes": [],
        "materials": [],
        "images": [],
        "textures": [],
        "samplers": [{"wrapS": 10497, "wrapT": 10497, "magFilter": 9729, "minFilter": 9987}],
        "extensionsUsed": ["KHR_texture_transform"],
    }
    index = {}
    for m in model.materials:
        index[m.material_id] = len(doc["materials"])
        doc["materials"].append(_material(doc, buf, m))
    floors: dict[str, list[int]] = {}
    for part, record in zip(model.parts, model.manifest.components, strict=True):
        pos, nor, uv = corners(part.mesh)
        uv = np.stack([uv[:, 0], -uv[:, 1]], axis=1)  # glTF images start at the top
        attributes = {
            "POSITION": buf.floats(to_y_up(pos), bounds=True),
            "NORMAL": buf.floats(to_y_up(nor)),
            "TEXCOORD_0": buf.floats(uv),
        }
        extras = {
            k: v
            for k, v in record.model_dump(mode="json").items()
            if v is not None and k not in ("triangle_count", "volume")
        }
        doc["meshes"].append(
            {
                "name": part.component_id,
                "primitives": [{"attributes": attributes, "material": index[part.material_id]}],
                "extras": extras,
            }
        )
        doc["nodes"].append({"name": part.component_id, "mesh": len(doc["meshes"]) - 1, "extras": extras})
        floors.setdefault(part.floor_id or "SITE", []).append(len(doc["nodes"]) - 1)
    groups = []
    for floor_id, children in floors.items():
        doc["nodes"].append({"name": floor_id, "children": children, "extras": {"group": "floor"}})
        groups.append(len(doc["nodes"]) - 1)
    m = model.manifest
    doc["nodes"].append(
        {
            "name": "BUILDING",
            "children": groups,
            "extras": {
                "group": "building", "model_id": m.model_id, "project_id": m.project_id, "concept_id": m.concept_id,
                "building_version": m.building_version, "north_angle": m.north_angle,
                "front_direction": m.front_direction, "units": "metre", "up_axis_in_plan_data": "Z",
            },
        }
    )  # fmt: skip
    doc["scenes"] = [{"name": m.model_id, "nodes": [len(doc["nodes"]) - 1]}]
    doc["bufferViews"], doc["accessors"] = buf.views, buf.accessors
    buf.data += b"\0" * (-len(buf.data) % 4)
    doc["buffers"] = [{"byteLength": len(buf.data)}]
    for key in ("images", "textures"):
        if not doc[key]:
            del doc[key]
    if "textures" not in doc:
        del doc["samplers"], doc["extensionsUsed"]
    return _pack(doc, bytes(buf.data))


def _material(doc, buf: _Buffer, m) -> dict:
    pbr = {"roughnessFactor": m.roughness, "metallicFactor": m.metallic}
    out = {"name": m.material_id, "pbrMetallicRoughness": pbr, "extras": {"title": m.name, "color": m.base_color}}
    images = textures(m)
    if images:
        scale = 1 / TILE_METRES[m.texture]
        refs = []
        rough = roughness_map(m.texture)
        layers = [("color", images[0]), ("normal", images[1])] + ([("roughness", rough)] if rough else [])
        for label, raw in layers:
            doc["images"].append(
                {"name": f"{m.material_id}_{label}", "mimeType": "image/jpeg", "bufferView": buf.add(raw)}
            )
            doc["textures"].append({"sampler": 0, "source": len(doc["images"]) - 1})
            refs.append(
                {
                    "index": len(doc["textures"]) - 1,
                    "extensions": {"KHR_texture_transform": {"scale": [scale, scale]}},
                }
            )
        pbr["baseColorTexture"], out["normalTexture"] = refs[:2]
        if rough:
            pbr["metallicRoughnessTexture"] = refs[2]
            pbr["roughnessFactor"], pbr["metallicFactor"] = min(1.0, m.roughness * 255 / 200), 0.0
    else:
        pbr["baseColorFactor"] = [*srgb_to_linear(m.base_color), 1.0]
    if m.emission:
        out["emissiveFactor"] = list(srgb_to_linear(m.base_color))
        out["extras"]["emission"] = m.emission
    if m.transmission:
        # Plain alpha keeps glass readable in every viewer, including ones without extensions.
        pbr["baseColorFactor"] = [*srgb_to_linear(m.base_color), 0.45]
        out["alphaMode"] = "BLEND"
        out["extras"]["transmission"] = m.transmission
    return out


def _pack(doc: dict, binary: bytes) -> bytes:
    text = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(binary)
    return b"".join(
        [
            struct.pack("<4sII", b"glTF", 2, total),
            struct.pack("<I4s", len(text), b"JSON"),
            text,
            struct.pack("<I4s", len(binary), b"BIN\0"),
            binary,
        ]
    )

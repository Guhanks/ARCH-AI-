"""Reopen every exported file and compare it with the model record, component by component."""

from __future__ import annotations

import io
import json
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from shared.contracts.model import ModelManifest

Boxes = dict[str, tuple[np.ndarray, np.ndarray]]
TOLERANCE = 0.002  # metres


@dataclass
class Verification:
    ok: bool
    summary: str
    problems: list[str] = field(default_factory=list)


def read_glb(data: bytes) -> Boxes:
    import trimesh

    scene = trimesh.load_scene(io.BytesIO(data), file_type="glb", process=False)
    out = {}
    for node in scene.graph.nodes_geometry:
        transform, name = scene.graph[node]
        mesh = scene.geometry[name]
        p = trimesh.transform_points(mesh.vertices, transform)
        p = np.stack([p[:, 0], -p[:, 2], p[:, 1]], axis=1)
        out[mesh.metadata.get("component_id", node)] = (p.min(axis=0), p.max(axis=0))
    return out


def read_dae(data: bytes) -> Boxes:
    """Parsed as plain XML, so a mistake in the writer library cannot hide itself."""
    ns = {"c": "http://www.collada.org/2005/11/COLLADASchema"}
    root = ET.fromstring(data)  # noqa: S314 - reads only files this program just wrote
    meshes = {}
    for g in root.findall(".//c:library_geometries/c:geometry", ns):
        pos = g.find("c:mesh/c:vertices/c:input[@semantic='POSITION']", ns).get("source")[1:]
        source = next(s for s in g.findall("c:mesh/c:source", ns) if s.get("id") == pos)
        meshes[g.get("id")] = np.array(source.find("c:float_array", ns).text.split(), dtype=float).reshape(-1, 3)
    out = {}
    for node in root.findall(".//c:library_visual_scenes//c:node", ns):
        use = node.find("c:instance_geometry", ns)
        if use is not None:
            p = meshes[use.get("url")[1:]]
            out[node.get("id")] = (p.min(axis=0), p.max(axis=0))
    return out


def read_ifc(data: bytes) -> Boxes:
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element as element

    f = ifcopenshell.file.from_string(data.decode())
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    out = {}
    products = [e for e in f.by_type("IfcElement") if e.Representation]
    for e in products:
        shape = ifcopenshell.geom.create_shape(settings, e)
        p = np.array(shape.geometry.verts).reshape(-1, 3)
        cid = element.get_pset(e, "AIEA_Provenance", "ComponentId") or e.GlobalId
        out[cid] = (p.min(axis=0), p.max(axis=0))
    return out


def read_skp(data: bytes) -> Boxes:
    import openskp

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "model.skp"
        path.write_bytes(data)
        model = openskp.SkpFile.open(str(path)).parse()
        health = openskp.health_report(str(path))
    if health.verdict != "fine":
        raise ValueError(f"file health is '{health.verdict_text}'")
    if health.solid_count != health.total_definitions:
        raise ValueError(f"{health.total_definitions - health.solid_count} groups are not closed solids")
    out = {}
    for inst in model.root.instances:
        definition = model.definitions[inst.ref_idx]
        p = np.array([(v.x, v.y, v.z) for v in definition.vertices.values()])
        turn, move = np.array(inst.matrix[:9]).reshape(3, 3), np.array(inst.matrix[9:12])
        p = (p @ turn + move) * 0.0254
        info = next((d for k, d in inst.attribute_dictionaries.items() if k == "AIExteriorArchitect"), {})
        out[info.get("component_id") or definition.name] = (p.min(axis=0), p.max(axis=0))
    return out


def read_blend(data: bytes) -> Boxes:
    """``data`` is what Blender reported after reopening the file; only Blender can read a .blend."""
    return {k: (np.array(lo), np.array(hi)) for k, (lo, hi) in json.loads(data).items()}


READERS = {"BLEND": read_blend, "GLB": read_glb, "DAE": read_dae, "IFC": read_ifc, "SKP": read_skp}


def verify(fmt: str, data: bytes, manifest: ModelManifest, reference: Boxes) -> Verification:
    """Compare IDs, count and the size and place of every component."""
    try:
        found = READERS[fmt](data)
    except Exception as exc:
        return Verification(False, f"The file could not be read back: {exc}", [str(exc)])
    wanted = {c.component_id for c in manifest.components}
    problems = [f"missing {c}" for c in sorted(wanted - found.keys())]
    problems += [f"unexpected {c}" for c in sorted(found.keys() - wanted)]
    worst = 0.0
    for cid in wanted & found.keys():
        gap = max(np.abs(np.subtract(a, b)).max() for a, b in zip(found[cid], reference[cid], strict=True))
        worst = max(worst, float(gap))
        if gap > TOLERANCE:
            problems.append(f"{cid} is {gap:.4f} m out")
    if problems:
        return Verification(False, f"{len(problems)} difference(s) from the model.", problems[:20])
    return Verification(True, f"Read back: {len(found)} components, largest difference {worst * 1000:.2f} mm.")


def reference_boxes(data: bytes) -> Boxes:
    """The validated GLB is the yardstick for every other format."""
    return read_glb(data)


__all__ = ["Verification", "reference_boxes", "verify"]

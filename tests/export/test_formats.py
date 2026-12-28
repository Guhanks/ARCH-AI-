"""Every export format is written, reopened and compared component by component."""

from __future__ import annotations

import numpy as np
import pytest
from shapely.geometry import Polygon

from export_engine.asset_validator import reference_boxes, verify
from geometry_engine.interchange.dae import write_dae
from geometry_engine.interchange.glb import write_glb
from geometry_engine.interchange.ifc import write_ifc
from geometry_engine.kernel import build_model
from geometry_engine.kernel.faces import planar_faces
from geometry_engine.kernel.solids import prism, to_mesh
from geometry_engine.sketchup.writer import write_skp
from shared.enums import DesignStyle
from tests.benchmarks.shapes import ALL
from tests.helpers import approved_concept, building

NAMES = [f().name for f in ALL]


@pytest.mark.parametrize("style", list(DesignStyle))
@pytest.mark.parametrize("name", NAMES)
def test_every_format_reads_back(name, style):
    u = building(name)
    model = build_model(u, approved_concept(u, style), "M-1")
    glb = write_glb(model)
    boxes = reference_boxes(glb)
    for fmt, data in (("GLB", glb), ("DAE", write_dae(model)[0]), ("IFC", write_ifc(model, u)), ("SKP", write_skp(model))):
        result = verify(fmt, data, model.manifest, boxes)
        assert result.ok, (fmt, result.problems)


@pytest.mark.parametrize("fmt", ["DAE", "IFC", "SKP"])
def test_wrong_model_is_noticed(fmt):
    u = building("l_shaped")
    a = build_model(u, approved_concept(u, "MINIMALIST"), "M-1")
    b = build_model(u, approved_concept(u, "TRADITIONAL"), "M-2")
    data = {"DAE": lambda: write_dae(b)[0], "IFC": lambda: write_ifc(b, u), "SKP": lambda: write_skp(b)}[fmt]()
    assert not verify(fmt, data, a.manifest, reference_boxes(write_glb(a))).ok
    assert not verify(fmt, data[: len(data) // 3], a.manifest, reference_boxes(write_glb(a))).ok


def test_faces_cover_the_same_area_as_triangles():
    import numpy as np

    u = building("courtyard")
    for part in build_model(u, approved_concept(u), "M-1").parts:
        v, f = part.mesh.vertices, part.mesh.faces
        tri = v[f]
        area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1).sum() / 2

        def ring(points):
            return np.cross(points, np.roll(points, -1, axis=0)).sum(axis=0) / 2

        total = 0.0
        for face in planar_faces(part.mesh):
            total += np.linalg.norm(ring(v[list(face.outer)]) + sum((ring(v[list(h)]) for h in face.holes), np.zeros(3)))
        assert total == pytest.approx(area, rel=1e-6)


def test_dae_textures_are_packaged():
    u = building("l_shaped")
    data, files = write_dae(build_model(u, approved_concept(u, "TRADITIONAL"), "M-1"))
    assert files
    for path in files:
        assert path.encode() in data


def test_ifc_ids_are_stable_and_classes_are_real():
    import ifcopenshell

    u = building("l_shaped")
    first, second = (
        ifcopenshell.file.from_string(write_ifc(build_model(u, approved_concept(u), m), u).decode()) for m in ("A", "B")
    )
    ids = [{e.GlobalId for e in f.by_type("IfcElement")} for f in (first, second)]
    assert ids[0] == ids[1]
    openings = [o for o in u.openings().values()]
    assert len(first.by_type("IfcDoor")) == sum(o.opening_type == "DOOR" for o in openings)
    assert len(first.by_type("IfcWindow")) == sum(o.opening_type == "WINDOW" for o in openings)


def test_a_slightly_bent_side_is_not_written_as_one_face():
    """Two neighbours within the angle limit, but 5 thousandths of a millimetre off a common plane."""
    outline = [(0, 0), (3, 0), (3, 1), (1.5, 1.000005), (0, 1)]
    solid = prism(Polygon(outline), 0, 0.08)
    for face in planar_faces(to_mesh(solid)):
        points = to_mesh(solid).vertices[list(face.outer)]
        normal = np.linalg.svd(points - points.mean(axis=0))[2][-1]
        assert np.abs((points - points.mean(axis=0)) @ normal).max() < 1e-6

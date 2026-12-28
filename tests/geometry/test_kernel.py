"""Geometry kernel: exact sizes, stable IDs, stable hashes."""

from __future__ import annotations

import numpy as np
import pytest

from geometry_engine.interchange.glb import write_glb
from geometry_engine.kernel import CannotBuild, build_model
from geometry_engine.kernel.solids import Mesh, geometry_hash, prism, ribbon, to_mesh
from shared.enums import RoofType
from shared.plan_geometry import union_of
from tests.helpers import approved_concept, building


def test_hash_ignores_vertex_and_face_order():
    from shapely.geometry import box

    mesh = to_mesh(prism(box(0, 0, 2, 1), 0, 3))
    rng = np.random.default_rng(1)
    order = rng.permutation(len(mesh.vertices))
    back = np.argsort(order)
    faces = np.roll(back[mesh.faces][rng.permutation(len(mesh.faces))], 1, axis=1)
    assert geometry_hash(Mesh(mesh.vertices[order], faces)) == geometry_hash(mesh)
    assert geometry_hash(to_mesh(prism(box(0, 0, 2.001, 1), 0, 3))) != geometry_hash(mesh)


def test_ribbon_width_on_a_bend():
    strip = ribbon([(0, 0), (4, 0), (4, 4)], 0, 8, 0.0, 0.5)
    assert strip.is_valid
    assert strip.area == pytest.approx(8 * 0.5 + 0.25, abs=1e-3)  # outside corner gains a square


def test_same_input_gives_identical_model():
    u = building("u_shaped")
    a, b = (build_model(u, approved_concept(u), "M-1") for _ in range(2))
    assert write_glb(a) == write_glb(b)


def test_wall_volume_matches_the_plan():
    u = building("l_shaped")
    model = build_model(u, approved_concept(u), "M-1")
    from shared.plan_geometry import wall_region

    floor = u.floors[0]
    height = 3.0 - 0.15
    holes = sum(
        o.width * (o.head_height.value - o.sill_height.value) * u.walls()[o.wall_id].thickness for o in floor.openings
    )
    want = wall_region(floor.walls).area * height - holes
    got = sum(c.volume for c in model.manifest.components if c.component_type == "WALL")
    assert got == pytest.approx(want, rel=1e-3)


def test_components_have_ids_sources_and_origins():
    u = building("mixed_use")
    m = build_model(u, approved_concept(u), "M-1").manifest
    ids = [c.component_id for c in m.components]
    assert len(ids) == len(set(ids))
    assert all(c.source_id and c.origin_type for c in m.components)
    openings = {c.source_id for c in m.components if c.component_type in ("DOOR", "WINDOW")}
    assert openings == {o.opening_id for o in u.openings().values()}


@pytest.mark.parametrize("roof", [RoofType.GABLE, RoofType.HIP])
@pytest.mark.parametrize("name", ["l_shaped", "u_shaped", "t_shaped", "cantilever"])
def test_pitched_roofs_cover_every_wing(name, roof):
    u = building(name)
    c = approved_concept(u, "TRADITIONAL", roof_type=roof)
    assert c.roofs[0].roof_type is roof
    model = build_model(u, c, "M-1")
    cover = next(p for p in model.parts if p.component_id.endswith("-COVER"))
    top = u.ordered_floors()[-1]
    shadow = cover.solid.project()
    area = union_of(top.footprint).buffer(c.roofs[0].overhang, join_style="mitre").area
    assert shadow.area() == pytest.approx(area, rel=0.03)


def test_nothing_is_built_without_heights():
    from ai_engine.agents.exterior_design.designer import design
    from shared.contracts import DesignPreferences
    from shared.enums import DesignStyle

    u = building("l_shaped", heights=False)
    c = design(u, 1, "C-1", DesignStyle.MINIMALIST, DesignPreferences())
    with pytest.raises(CannotBuild):
        build_model(u, c, "M-1")


def test_shared_split_level_doorway_is_built_once():
    u = building("split_level")
    linked = [o for o in u.openings().values() if o.same_as]
    assert len(linked) == 1
    assert "SHARED_DOORWAY" in {i.code for i in u.issues}
    ids = {p.source_id for p in build_model(u, approved_concept(u), "M-1").parts}
    assert linked[0].opening_id not in ids and linked[0].same_as in ids

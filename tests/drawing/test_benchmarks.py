"""Every benchmark shape, as DXF and as PDF, against its ground truth."""

import math

import pytest
from shapely.affinity import translate
from shapely.geometry import Point

from shared.plan_geometry import union_of, wall_line
from tests.benchmarks.draw import true_footprint, true_walls
from tests.benchmarks.shapes import ALL, by_name
from tests.helpers import building

NAMES = [f().name for f in ALL]


@pytest.mark.parametrize("kind", ["dxf", "pdf"])
@pytest.mark.parametrize("name", NAMES)
def test_reconstruction_matches_ground_truth(name, kind):
    truth, uabm = by_name(name), building(name, kind, heights=False)
    limit = 0.004 if kind == "dxf" else 0.012
    assert [f.level_index for f in uabm.floors] == [f.index for f in truth.floors]
    # One translation maps the whole building; floors must line up with each other.
    t0 = true_footprint(truth.floors[0]).bounds
    g0 = union_of(uabm.floors[0].footprint).bounds
    dx, dy = t0[0] - g0[0], t0[1] - g0[1]
    for floor, want in zip(uabm.floors, truth.floors, strict=True):
        got = translate(union_of(floor.footprint), dx, dy)
        expected = true_footprint(want)
        assert got.hausdorff_distance(expected) <= limit, "footprint"
        assert abs(got.area - expected.area) / expected.area < 0.002
        walls = true_walls(want)
        assert len(floor.walls) == len(walls)
        for line, thickness in walls:
            best = min(floor.walls, key=lambda w: translate(wall_line(w), dx, dy).hausdorff_distance(line))
            assert translate(wall_line(best), dx, dy).hausdorff_distance(line) <= 0.13
            assert best.thickness == pytest.approx(thickness, abs=limit)
        assert len(floor.openings) == len(want.openings)
        for op in want.openings:
            near = min(floor.openings, key=lambda o: math.dist((o.center[0] + dx, o.center[1] + dy), op.at))
            assert math.dist((near.center[0] + dx, near.center[1] + dy), op.at) <= limit
            assert near.width == pytest.approx(op.width, abs=2 * limit)
            assert near.opening_type.value[0] == op.kind
            assert near.tag == op.tag
        spaces = [*floor.rooms, *floor.voids]
        assert sorted(s.label for s in spaces if s.label) == sorted(t for t, _ in want.labels)
        for r in spaces:
            assert Point(r.label_position).within(union_of([r.boundary]))


@pytest.mark.parametrize("name", NAMES)
def test_shape_is_classified(name):
    uabm = building(name)
    assert uabm.building.shape == by_name(name).shape
    assert uabm.building.storeys == len(by_name(name).floors)


@pytest.mark.parametrize("name", NAMES)
def test_every_external_opening_and_wall_is_on_a_facade(name):
    uabm = building(name)
    on_facade = {o for f in uabm.facades for o in f.opening_ids}
    walls = {w for f in uabm.facades for w in f.wall_ids}
    for wall in uabm.walls().values():
        assert (wall.wall_type == "EXTERNAL") == (wall.wall_id in walls)
    for o in uabm.openings().values():
        assert (o.opening_id in on_facade) == (o.wall_id in walls)


@pytest.mark.parametrize("kind", ["dxf", "pdf"])
@pytest.mark.parametrize("name", ["l_shaped", "u_shaped", "t_shaped", "narrow_urban", "multiple_roof_levels"])
def test_north_arrow(name, kind):
    assert building(name, kind).orientation.north_angle == pytest.approx(by_name(name).north, abs=0.5)

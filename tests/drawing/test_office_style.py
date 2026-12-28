"""A sheet plotted the way small offices do it: misleading layers, no scale, feet and inches."""

import math
from functools import lru_cache

import pytest
from shapely.affinity import translate

from adaptability_engine import check_concept, check_model
from ai_engine.agents.exterior_design.designer import design
from architecture_engine.interpret import interpret
from architecture_engine.multifloor.heights import apply_heights, suggestions
from architecture_engine.orientation import confirm, from_candidates
from drawing_engine.analysis import analyse
from drawing_engine.ingestion import read_pdf
from drawing_engine.reconstruction.building import ReconstructionBlocked, reconstruct
from drawing_engine.reconstruction.scale import from_user
from geometry_engine.interchange.glb import write_glb
from geometry_engine.kernel import build_model
from shared.contracts import DesignPreferences, OrientationConfirmation
from shared.enums import ApprovalStatus, DesignStyle, LayerRole, OpeningType, ScaleStatus, WallType
from shared.plan_geometry import union_of
from tests.benchmarks.draw import true_footprint
from tests.benchmarks.office_style import HOUSE, METRES_PER_POINT, office_pdf
from validation_engine.geometry import GlbProbe

WALLS = {"0": LayerRole.WALL}


@lru_cache(maxsize=4)
def sheet(extra=None):
    return read_pdf(office_pdf(extra))


def rebuilt(extra=None, roles=WALLS):
    prims = sheet(extra)
    a = analyse("D", prims, roles)
    a.scale = from_user(a.scale.metres_per_unit)
    return reconstruct("P", "p", a, prims, roles)


def codes(items):
    return {i.code for i in items}


def test_scale_view_and_north_are_found():
    a = analyse("D", sheet())
    assert a.scale.status is ScaleStatus.DERIVED  # one source only, so the user still confirms it
    assert a.scale.metres_per_unit == pytest.approx(METRES_PER_POINT, rel=0.002)
    assert [(v.drawing_type.value, v.floor_index) for v in a.views] == [("FLOOR_PLAN", 0)]
    assert [c.angle for c in a.north_candidates] == [pytest.approx(HOUSE.north, abs=0.5)]


def test_walls_are_found_by_shape_but_never_assumed():
    prims = sheet()
    a = analyse("D", prims)
    layers = {x.name: x for x in a.layers}
    assert {n for n, x in layers.items() if x.suggested_role is LayerRole.WALL} == {"0", "NO LAYER"}
    assert all(layers[n].confidence < 0.6 for n in ("0", "NO LAYER"))
    assert "holds no pairs" in layers["WALLS"].reason and "WALL_LAYER_UNKNOWN" in codes(a.issues)
    a.scale = from_user(a.scale.metres_per_unit)
    with pytest.raises(ReconstructionBlocked) as err:
        reconstruct("P", "p", a, prims, {})
    assert codes(err.value.issues) == {"WALL_LAYER_UNKNOWN"}


def test_nothing_is_judged_by_size_before_the_scale_is_known():
    prims = sheet().model_copy(deep=True)
    prims.texts = [t for t in prims.texts if "'" not in t.text]
    a = analyse("D", prims)
    assert a.scale.status is ScaleStatus.UNKNOWN
    assert next(x for x in a.layers if x.name == "0").suggested_role is LayerRole.UNKNOWN
    stated = analyse("D", prims, metres_per_unit=METRES_PER_POINT)
    assert next(x for x in stated.layers if x.name == "0").suggested_role is LayerRole.WALL
    assert stated.scale.status is ScaleStatus.UNKNOWN  # what was detected stays on record


def test_plan_matches_the_ground_truth():
    floor, want = rebuilt().floors[0], HOUSE.floors[0]
    expected = true_footprint(want)
    got = union_of(floor.footprint)
    dx, dy = expected.bounds[0] - got.bounds[0], expected.bounds[1] - got.bounds[1]
    assert translate(got, dx, dy).hausdorff_distance(expected) < 0.015
    house = [w for w in floor.walls if w.wall_type is not WallType.UNKNOWN]
    assert len(house) == len(want.shells[0]) + len(want.partitions)
    assert len(floor.openings) == len(want.openings)
    for op in want.openings:
        near = min(floor.openings, key=lambda o: math.dist((o.center[0] + dx, o.center[1] + dy), op.at))
        assert math.dist((near.center[0] + dx, near.center[1] + dy), op.at) < 0.02
        assert near.width == pytest.approx(op.width, abs=0.02) and near.tag == op.tag
        assert (near.opening_type is OpeningType.DOOR) == (op.kind == "D")
    assert sorted(r.label for r in floor.rooms) == ["KID'S BED", "LIVING / KITCHEN / DINING", "MASTER BED", "TOILET"]
    assert len(floor.columns) == 8 and len(floor.stairs) == 1


def test_walls_outside_the_house_are_kept_apart():
    u = rebuilt()
    outside = [w for w in u.floors[0].walls if w.wall_type is WallType.UNKNOWN]
    assert len(outside) == 2  # the garden wall and the low wall beside the stair
    found = codes(u.issues)
    assert {"DISCONNECTED_WALLS", "OPEN_AREA", "SMALL_SHAPES_IGNORED"} <= found
    assert not found & {"ROOM_NOT_ENCLOSED", "INCONSISTENT_SCHEDULE", "SYMBOL_WITHOUT_WALL", "ROOM_SIZE_DIFFERS"}


def test_the_users_choice_of_layer_wins():
    roles = {**WALLS, "NO LAYER": LayerRole.IGNORE}
    assert {"NO_ENCLOSED_SPACE", "ROOM_NOT_ENCLOSED"} & codes(rebuilt(roles=roles).issues)


def test_joinery_list_with_separate_cells():
    by_tag = {o.tag: o for o in rebuilt().floors[0].openings}
    assert by_tag["ED"].head_height.value == pytest.approx(7 * 0.3048)
    assert by_tag["W1"].scheduled_height == pytest.approx(5 * 0.3048) and not by_tag["W1"].sill_height.usable
    assert by_tag["V2"].opening_type is OpeningType.VENTILATOR


def test_a_mark_listed_twice_is_reported_with_both_sizes():
    u = rebuilt(("KW1 - GLASS WINDOW", "2' 6\" X 3' 0\""))
    found = [i for i in u.issues if i.code == "INCONSISTENT_SCHEDULE"]
    assert len(found) == 1 and "762 x 914" in found[0].message and "1219 x 914" in found[0].message
    assert next(o for o in u.floors[0].openings if o.tag == "KW1").scheduled_height is None


def test_written_room_size_is_checked_against_the_walls():
    prims = sheet().model_copy(deep=True)
    next(t for t in prims.texts if t.text.startswith("12' 7")).text = "9' 0\" X 10' 11\""
    a = analyse("D", prims, WALLS)
    a.scale = from_user(a.scale.metres_per_unit)
    found = [i for i in reconstruct("P", "p", a, prims, WALLS).issues if i.code == "ROOM_SIZE_DIFFERS"]
    assert len(found) == 1 and "MASTER BED" in found[0].message


def reviewed():
    u = rebuilt()
    for i in u.issues:
        i.needs_user = False
    u.orientation = confirm(
        from_candidates(analyse("D", sheet(), WALLS).north_candidates), OrientationConfirmation(front_direction=270), "test"
    )
    return interpret(apply_heights(u, suggestions(u), "test"))


def test_sill_follows_from_the_schedule_height():
    w1 = next(o for o in reviewed().floors[0].openings if o.tag == "W1")
    assert w1.head_height.value == 2.1 and w1.sill_height.value == pytest.approx(2.1 - 1.524, abs=1e-3)
    assert w1.sill_height.origin_type == "DERIVED" and "W1" in w1.sill_height.source


PITCHED = [DesignStyle.TROPICAL, DesignStyle.TRADITIONAL]


@pytest.mark.parametrize("style", PITCHED)
def test_portico_columns_carry_a_proposed_roof(style):
    u = reviewed()
    c = design(u, 1, "C-1", style, DesignPreferences())
    porch = [k for k in c.components if k.component_type == "CANOPY" and k.host_opening_id is None]
    assert len(porch) == 2 and all(k.origin_type == "PROPOSED" for k in porch)
    assert any("Portico" in a.statement and a.critical for a in c.assumptions)
    assert check_concept(u, c, 1).outcome == "APPROVED"
    for a in c.assumptions:
        a.approval_status = ApprovalStatus.APPROVED
    model = build_model(u, c, "M-1")
    probe = GlbProbe(write_glb(model))
    assert check_model(u, c, probe, "M-1", 1).outcome == "APPROVED"
    posts = [k for k in probe.components if k.component_type == "COLUMN" and k.bounds_min[2] == pytest.approx(0, abs=1e-3)]
    assert len(posts) == 2
    for p in posts:  # from the ground to the underside of the roof
        assert p.bounds_max[2] == pytest.approx(porch[0].z_bottom, abs=1e-3)


def test_what_the_model_leaves_out_is_said():
    u = reviewed()
    c = design(u, 1, "C-1", DesignStyle.CONTEMPORARY, DesignPreferences(stair_tower=False))
    said = next(a for a in c.assumptions if a.assumption_id.startswith("A-OUTSIDE"))
    assert said.critical and "1 stair and 2 walls outside the house" in said.statement
    drawn = {s.stair_id for s in u.floors[0].stairs} | {w.wall_id for w in u.floors[0].walls if w.wall_type is WallType.UNKNOWN}
    assert set(said.element_ids) == drawn
    assert not drawn & {k.component_id.removeprefix("WALL-") for k in build_model(u, c, "M-1").manifest.components}


def test_steps_lead_to_doors_only():
    """A ventilator sits high in the wall. It must not get steps, nor a remark that they are missing."""
    u = reviewed()
    kind = {o.opening_id: o.opening_type for o in u.floors[0].openings}
    assert "VENTILATOR" in kind.values()
    c = design(u, 1, "C-1", DesignStyle.TRADITIONAL, DesignPreferences())
    led_to = {k.host_opening_id for k in c.components if k.component_type == "STEPS"}
    led_to |= {i for a in c.assumptions if a.assumption_id.startswith("A-STEPS") for i in a.element_ids}
    assert led_to and {kind[i] for i in led_to} == {"DOOR"}


def test_deep_roof_without_columns_is_refused():
    u = reviewed()
    c = design(u, 1, "C-1", DesignStyle.TRADITIONAL, DesignPreferences())
    porch = max((k for k in c.components if k.component_type == "CANOPY"), key=lambda k: k.projection)
    porch.projection = 3.5
    assert check_concept(u, c, 1).outcome == "APPROVED"  # the drawn columns are under it
    u.floors[0].columns = []
    r = check_concept(u, c, 1)
    assert r.outcome != "APPROVED" and any(f.code == "PROJECTION_UNSUPPORTED" for x in r.checks for f in x.findings)

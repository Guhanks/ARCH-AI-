"""Spec section 20.2: missing or bad information must stop or ask, never be guessed."""

import pytest

from drawing_engine.analysis import analyse
from drawing_engine.ingestion import read_dxf, read_pdf
from drawing_engine.reconstruction.building import ReconstructionBlocked, reconstruct
from drawing_engine.reconstruction.scale import from_calibration, from_user
from shared.contracts import Calibration
from shared.enums import DrawingType, OrientationStatus, ScaleStatus
from tests.benchmarks.draw import draw, to_dxf, to_pdf
from tests.benchmarks.shapes import Op, by_name
from tests.helpers import building


def run(b, scale=0.001, **kw):
    prims = read_dxf(to_dxf(draw(b, **kw)))
    a = analyse("D", prims)
    a.scale = from_user(scale)
    return a, reconstruct("P", "p", a, prims, {})


def codes(items):
    return {i.code for i in items}


def test_missing_north_arrow_is_unknown_not_up():
    from architecture_engine.orientation import from_candidates

    a = analyse("D", read_dxf(to_dxf(draw(by_name("l_shaped"), north=False))))
    assert "NORTH_UNKNOWN" in codes(a.issues)
    record = from_candidates(a.north_candidates)
    assert record.north_angle is None and record.status is OrientationStatus.UNKNOWN


def test_missing_scale_blocks_reconstruction():
    b = by_name("l_shaped")
    ops = draw(b)
    ops.dims.clear()
    prims = read_dxf(to_dxf(ops, insunits=0))
    a = analyse("D", prims)
    assert a.scale.status is ScaleStatus.UNKNOWN and a.scale.metres_per_unit is None
    with pytest.raises(ReconstructionBlocked) as err:
        reconstruct("P", "p", a, prims, {})
    assert "SCALE_UNCONFIRMED" in codes(err.value.issues)


def test_single_source_scale_needs_confirmation():
    ops = draw(by_name("l_shaped"))
    ops.dims.clear()
    a = analyse("D", read_dxf(to_dxf(ops)))
    assert a.scale.status is ScaleStatus.DERIVED
    assert "SCALE_UNCONFIRMED" in codes(a.issues)


def test_two_point_calibration():
    rec = from_calibration(Calibration(p0=(0, 0), p1=(0, 200), distance_m=5))
    assert rec.status is ScaleStatus.CONFIRMED and rec.metres_per_unit == pytest.approx(0.025)


def test_conflicting_dimension_label():
    a = analyse("D", read_dxf(to_dxf(draw(by_name("l_shaped"), bad_dimension=True))))
    assert a.scale.status is ScaleStatus.CONFLICTED
    assert "CONFLICTING_DIMENSIONS" in codes(a.issues)


def test_wrong_declared_units_conflict_with_dimensions():
    a = analyse("D", read_dxf(to_dxf(draw(by_name("l_shaped")), insunits=1)))  # says inches
    assert a.scale.status is ScaleStatus.CONFLICTED and a.scale.metres_per_unit is None


def test_wrong_plot_scale_note_in_pdf():
    ops = draw(by_name("l_shaped"))
    ops.texts.append(("A-ANNO-TEXT", "SCALE 1:50", (125_000, 73_000), 250, 0))
    a = analyse("D", read_pdf(to_pdf(ops, scale_note=False)))
    assert a.scale.status is ScaleStatus.CONFLICTED


def test_missing_upper_floor_plan():
    b = by_name("cantilever")
    b.floors[1].index = 2
    a, _ = run(b)
    assert "MISSING_FLOOR_PLAN" in codes(a.issues)


def test_untitled_plan_is_not_assumed_to_be_the_ground_floor():
    prims = read_dxf(to_dxf(draw(by_name("l_shaped"), titles=False)))
    a = analyse("D", prims)
    assert a.views[0].drawing_type is DrawingType.UNKNOWN and a.views[0].floor_index is None
    assert "VIEW_UNCONFIRMED" in codes(a.issues)


def test_unclear_front_stays_unknown():
    from architecture_engine.interpret import interpret
    from shared.contracts import OrientationRecord

    u = building("l_shaped")
    u.orientation = OrientationRecord()
    interpret(u)
    assert all(f.side is None and f.compass is None for f in u.facades)


def test_unlabelled_room_is_reported():
    b = by_name("l_shaped")
    b.floors[0].labels[2] = ("?", b.floors[0].labels[2][1])
    _, u = run(b)
    assert "UNLABELLED_SPACE" in codes(u.issues)


def test_duplicate_walls_are_ignored_and_reported():
    ops = draw(by_name("l_shaped"))
    ops.lines += [ln for ln in ops.lines if ln[0] == "A-WALL"]
    prims = read_dxf(to_dxf(ops))
    a = analyse("D", prims)
    a.scale = from_user(0.001)
    u = reconstruct("P", "p", a, prims, {})
    assert len(u.floors[0].walls) == 9 and "DUPLICATE_LINES" in codes(u.issues)


def test_disconnected_wall_is_left_out_of_the_footprint():
    ops = draw(by_name("l_shaped"))
    for y in (90_300, 90_530, 95_000, 95_230):  # one near the plan, one far away
        ops.lines.append(("A-WALL", (127_000, y), (133_000, y)))
    prims = read_dxf(to_dxf(ops))
    a = analyse("D", prims)
    a.scale = from_user(0.001)
    u = reconstruct("P", "p", a, prims, {})
    assert {"DISCONNECTED_WALLS", "WALLS_OUTSIDE_PLANS"} <= codes(u.issues)
    assert len(u.floors[0].footprint) == 1


def test_open_perimeter_is_reported():
    ops = draw(by_name("narrow_urban"))
    # Remove the whole right-hand wall.
    ops.lines = [ln for ln in ops.lines if not (ln[0] == "A-WALL" and min(ln[1][0], ln[2][0]) > 129_300)]
    prims = read_dxf(to_dxf(ops))
    a = analyse("D", prims)
    a.scale = from_user(0.001)
    u = reconstruct("P", "p", a, prims, {})
    assert codes(u.issues) & {"NO_ENCLOSED_SPACE", "ROOM_NOT_ENCLOSED"}


def test_schedule_that_disagrees_with_the_plan():
    b = by_name("l_shaped")
    b.floors[0].openings[1] = Op("W", (6.75, 0), 1.8, "W1")  # drawn 1800, schedule 1500
    _, u = run(b)
    found = [i for i in u.issues if i.code == "INCONSISTENT_SCHEDULE"]
    assert found and "1800" in found[0].message


def test_schedule_with_two_sizes_for_one_mark():
    b = by_name("l_shaped")
    b.schedule = [*b.schedule, "W1 1800 X 1200 SILL 900"]
    _, u = run(b)
    assert "INCONSISTENT_SCHEDULE" in codes(u.issues)
    assert all(not o.sill_height.usable for o in u.openings().values() if o.tag == "W1")


def test_unmarked_gap_is_flagged_as_uncertain():
    b = by_name("l_shaped")
    ops = draw(b)
    ops.doors = ops.doors[1:]  # the front door symbol is missing; the gap remains
    prims = read_dxf(to_dxf(ops))
    a = analyse("D", prims)
    a.scale = from_user(0.001)
    u = reconstruct("P", "p", a, prims, {})
    assert "UNMARKED_OPENING" in codes(u.issues)
    assert sum(o.opening_type == "OPENING" for o in u.floors[0].openings) == 1


def test_equal_outlines_are_not_silently_stacked():
    prims = read_dxf(to_dxf(draw(by_name("split_level"))))
    a = analyse("D", prims)
    a.scale = from_user(0.001)
    u = reconstruct("P", "p", a, prims, {})
    assert "FLOOR_ALIGNMENT_UNCONFIRMED" in codes(u.issues)


def test_heights_stay_unknown_until_supplied():
    from architecture_engine.multifloor import missing_vertical

    u = building("l_shaped", heights=False)
    assert u.vertical.levels[0].floor_to_floor.value is None
    assert any("floor-to-floor" in m for m in missing_vertical(u))


def test_pdf_without_layers_uses_pens():
    prims = read_pdf(to_pdf(draw(by_name("l_shaped")), layers=False))
    a = analyse("D", prims)
    assert any(layer.name.startswith("PEN ") for layer in a.layers)
    assert "WALL_LAYER_UNKNOWN" in codes(a.issues)

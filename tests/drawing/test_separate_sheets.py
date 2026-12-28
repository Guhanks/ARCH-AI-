"""Floors drawn on separate files give the same building as floors drawn on one sheet."""

from __future__ import annotations

import pytest

from drawing_engine.analysis import analyse
from drawing_engine.reconstruction.building import ReconstructionBlocked, Sheet, reconstruct_sheets
from drawing_engine.reconstruction.scale import from_user
from shared.contracts.drawing import DrawingPrimitives
from shared.plan_geometry import union_of
from tests.helpers import building, primitives


def _sheet(prims: DrawingPrimitives, drawing_id: str, keep: set[int]) -> Sheet:
    analysis = analyse(drawing_id, prims)
    analysis.scale = from_user(analysis.scale.metres_per_unit)
    analysis.views = [v for v in analysis.views if v.floor_index in keep]
    return Sheet(analysis, prims)


@pytest.mark.parametrize("name", ["different_footprints", "cantilever"])
def test_floors_from_two_files_line_up(name):
    prims = primitives(name)
    whole = building(name, heights=False)
    split = reconstruct_sheets("P", name, [_sheet(prims, "D1", {0}), _sheet(prims, "D2", {1})])
    assert [f.source_drawing_id for f in split.ordered_floors()] == ["D1", "D2"]
    for a, b in zip(split.ordered_floors(), whole.ordered_floors(), strict=True):
        assert union_of(a.footprint).symmetric_difference(union_of(b.footprint)).area < 0.01
        assert len(a.openings) == len(b.openings)


def test_same_floor_twice_is_stopped():
    prims = primitives("l_shaped")
    with pytest.raises(ReconstructionBlocked) as stop:
        reconstruct_sheets("P", "x", [_sheet(prims, "D1", {0}), _sheet(prims, "D2", {0})])
    assert stop.value.issues[0].code == "DUPLICATE_FLOOR"


def test_a_sheet_without_a_plan_is_allowed_beside_one_with_a_plan():
    prims = primitives("l_shaped")
    uabm = reconstruct_sheets("P", "x", [_sheet(prims, "D1", {0}), _sheet(prims, "D2", set())])
    assert len(uabm.floors) == 1

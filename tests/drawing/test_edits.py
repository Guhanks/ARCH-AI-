"""Reviewer corrections and heights."""

from __future__ import annotations

import pytest

from architecture_engine.interpret import interpret
from architecture_engine.multifloor import missing_vertical
from architecture_engine.multifloor.heights import apply_heights, suggestions
from drawing_engine.reconstruction.edits import EditRefused, apply_edits
from shared.contracts import (
    AddOpening,
    AddWall,
    ConfirmIssue,
    DeleteWall,
    HeightInput,
    Issue,
    LabelSpace,
    LevelInput,
    MarkVoid,
    MoveCorner,
    UpdateOpening,
    UpdateWall,
)
from shared.enums import OriginType
from shared.plan_geometry import union_of
from tests.helpers import building


def area(u):
    return sum(union_of(f.footprint).area for f in u.floors)


def test_moving_a_corner_keeps_the_outline_closed():
    u = building("narrow_urban", heights=False)
    floor = u.floors[0]
    x1, y1 = max(p for w in floor.walls for p in (w.start_point, w.end_point))
    others = [p for w in floor.walls for p in (w.start_point, w.end_point) if abs(p[0] - x1) < 0.03]
    edits = [MoveCorner(floor_id=floor.floor_id, at=p, to=(p[0] + 0.5, p[1])) for p in {(round(a, 3), round(b, 3)) for a, b in others}]
    out = apply_edits(u, edits, "Reviewer")
    assert area(out) == pytest.approx(area(u) + 0.5 * (union_of(floor.footprint).bounds[3] - union_of(floor.footprint).bounds[1]), rel=0.02)
    assert area(u) != area(out)
    assert not [i for i in out.issues if i.code == "NO_ENCLOSED_SPACE"]


def test_deleting_an_outer_wall_is_noticed_and_drawing_it_again_repairs_it():
    u = building("l_shaped", heights=False)
    floor = u.floors[0]
    wall = next(w for w in floor.walls if w.wall_type == "EXTERNAL" and not any(o.wall_id == w.wall_id for o in floor.openings))
    names = {r.label for r in floor.rooms}
    broken = apply_edits(u, [DeleteWall(wall_id=wall.wall_id)], "Reviewer")
    assert any(i.code in ("ROOM_NOT_ENCLOSED", "NO_ENCLOSED_SPACE") for i in broken.issues)
    again = AddWall(floor_id=floor.floor_id, start=wall.start_point, end=wall.end_point, thickness=wall.thickness)
    fixed = apply_edits(broken, [again], "Reviewer")
    assert area(fixed) == pytest.approx(area(u), abs=0.01)
    assert {r.label for r in fixed.floors[0].rooms} == names  # room names come back with the rooms
    assert not [i for i in fixed.issues if i.code == "ROOM_NOT_ENCLOSED"]


def test_openings_must_fit_their_wall():
    u = building("l_shaped", heights=False)
    o = next(iter(u.openings().values()))
    with pytest.raises(EditRefused, match="wide but"):
        apply_edits(u, [UpdateOpening(opening_id=o.opening_id, width=8.0)], "R")
    clash = AddOpening(wall_id=o.wall_id, center=o.center, width=0.9, opening_type="WINDOW")
    with pytest.raises(EditRefused, match="overlap"):
        apply_edits(u, [clash], "R")
    assert u.openings()[o.opening_id].width == o.width


def test_all_or_nothing():
    u = building("l_shaped", heights=False)
    before = u.model_dump_json()
    with pytest.raises(EditRefused):
        apply_edits(u, [UpdateWall(wall_id=u.floors[0].walls[0].wall_id, thickness=0.3), DeleteWall(wall_id="nope")], "R")
    assert u.model_dump_json() == before


def test_room_can_become_a_courtyard():
    u = building("l_shaped", heights=False)
    room = min(u.floors[0].rooms, key=lambda r: r.area)
    out = interpret(apply_edits(u, [MarkVoid(room_id=room.room_id)], "R"))
    assert out.building.has_courtyard or any(v.open_to_sky for v in out.floors[0].voids)
    assert area(out) < area(u)


def test_naming_a_room():
    u = building("l_shaped", heights=False)
    room = u.floors[0].rooms[0]
    out = apply_edits(u, [LabelSpace(space_id=room.room_id, label="Study")], "R")
    assert "Study" in {r.label for r in out.floors[0].rooms}


def test_only_visual_points_can_be_accepted():
    u = building("l_shaped", heights=False)
    u.issues += [
        Issue(code="SCAN_NOT_REVIEWED", severity="ERROR", message="x", needs_user=True),
        Issue(code="FLOOR_ALIGNMENT_UNKNOWN", severity="ERROR", message="x", needs_user=True),
    ]
    out = apply_edits(u, [ConfirmIssue(code="SCAN_NOT_REVIEWED")], "Reviewer")
    done = next(i for i in out.issues if i.code == "SCAN_NOT_REVIEWED")
    assert not done.needs_user and done.resolved_by == "Reviewer"
    with pytest.raises(EditRefused):
        apply_edits(u, [ConfirmIssue(code="FLOOR_ALIGNMENT_UNKNOWN")], "Reviewer")


def test_heights_are_suggested_but_only_used_once_stated():
    u = building("different_footprints", heights=False)
    before = missing_vertical(u)
    form = suggestions(u)
    assert missing_vertical(u) == before  # asking for suggestions changes nothing
    done = interpret(apply_heights(u, form, "Reviewer"))
    assert not missing_vertical(done) and not [i for i in done.issues if i.needs_user and i.code.startswith("LEVELS")]


def test_levels_are_worked_out_and_follow_later_changes():
    u = building("different_footprints", heights=False)
    ids = [f.floor_id for f in u.ordered_floors()]
    one = apply_heights(u, HeightInput(plinth_height=0.6, levels=[LevelInput(floor_id=ids[0], floor_to_floor=3.2)]), "R")
    upper = one.vertical.level(ids[1]).elevation
    assert upper.value == pytest.approx(3.8) and upper.origin_type is OriginType.DERIVED
    two = apply_heights(one, HeightInput(levels=[LevelInput(floor_id=ids[0], floor_to_floor=3.6)]), "R")
    assert two.vertical.level(ids[1]).elevation.value == pytest.approx(4.2)


def test_schedule_heights_are_kept_unless_told_otherwise():
    u = building("l_shaped", heights=False)
    known = [o for o in u.openings().values() if o.sill_height.usable and o.opening_type == "WINDOW"]
    assert known
    wanted = known[0].head_height.value
    kept = apply_heights(u, HeightInput(window_sill=0.5, window_head=1.9), "R")
    assert kept.openings()[known[0].opening_id].head_height.value == wanted
    changed = apply_heights(u, HeightInput(window_sill=0.5, window_head=1.9, replace=True), "R")
    assert changed.openings()[known[0].opening_id].head_height.value == 1.9

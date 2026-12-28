"""Apply a reviewer's corrections, then derive rooms, footprint and wall types again."""

from __future__ import annotations

import math

from drawing_engine.detection.text_rules import VOID_RX, clean
from drawing_engine.reconstruction.spaces import DERIVED_ISSUES, derive_spaces
from shared.contracts import edits as E
from shared.contracts.building import UABM, FloorPlan, Opening, PlanLabel, Wall
from shared.contracts.common import Issue, Provenance
from shared.enums import OriginType
from shared.plan_geometry import point_at, project, to_shapely, wall_line

JOINT = 0.03
MIN_WALL = 0.10

#: Things a person can confirm by looking. Anything else has to be corrected.
CONFIRMABLE = {
    "SCAN_NOT_REVIEWED", "UNMARKED_OPENING", "SYMBOL_WITHOUT_WALL", "WALLS_OUTSIDE_PLANS", "DISCONNECTED_WALLS",
    "UNLABELLED_SPACE", "ROOM_NOT_ENCLOSED", "INCONSISTENT_SCHEDULE", "FLOOR_ALIGNMENT_UNCONFIRMED",
}  # fmt: skip


class EditRefused(ValueError):
    """The message is for the user."""


def apply_edits(uabm: UABM, items: list[E.GeometryEdit], user: str) -> UABM:
    """Returns a corrected copy. Either every edit applies or none does."""
    out = uabm.model_copy(deep=True)
    touched: set[str] = set()
    for item in items:
        touched |= _APPLY[item.op](out, item, user)
    for floor in out.floors:
        if floor.floor_id in touched:
            _refresh(out, floor)
    return out


def _refresh(u: UABM, floor: FloorPlan) -> None:
    walls = {w.wall_id: w for w in floor.walls}
    for o in floor.openings:
        _fit(walls[o.wall_id], o, floor.openings)
    fresh = derive_spaces(floor)
    ids = _known_ids(floor)
    checked = {(i.code, tuple(sorted(i.element_ids))): i for i in u.issues if i.resolved_by}
    kept = []
    for i in u.issues:
        if i.code in DERIVED_ISSUES and _on_floor(i, floor, ids):
            continue
        if i.code in ("UNMARKED_OPENING", "INCONSISTENT_SCHEDULE") and i.element_ids:
            left = [e for e in i.element_ids if e in u.openings()]
            if i.code == "UNMARKED_OPENING":
                left = [e for e in left if (u.openings()[e].provenance.confidence or 0) < 0.6]
            if not left:
                continue
            i.element_ids = left
        kept.append(i)
    u.issues = kept + [checked.get((i.code, tuple(sorted(i.element_ids))), i) for i in fresh]


def _known_ids(floor: FloorPlan) -> set[str]:
    return {w.wall_id for w in floor.walls} | {r.room_id for r in floor.rooms} | {t.source_id for t in floor.labels if t.source_id}


def _on_floor(issue: Issue, floor: FloorPlan, ids: set[str]) -> bool:
    tag = "G" if floor.level_index == 0 else (f"B{-floor.level_index}" if floor.level_index < 0 else str(floor.level_index))
    return not issue.element_ids or any(e in ids or e.split("-")[1:2] == [tag] for e in issue.element_ids)


def _fit(wall: Wall, o: Opening, others: list[Opening]) -> None:
    """Put the opening on its wall and make sure it fits."""
    line = wall.centreline()
    length = wall_line(wall).length
    s = project(line, o.center)
    name = o.tag or o.opening_id
    if o.width > length - 0.02:
        raise EditRefused(f"{name} is {o.width:.2f} m wide but {wall.wall_id} is only {length:.2f} m long.")
    s = min(max(s, o.width / 2 + 0.01), length - o.width / 2 - 0.01)
    p, _ = point_at(line, s)
    if math.dist(p, o.center) > 1e-4:
        o.center = (round(p[0], 5), round(p[1], 5))
    for other in others:
        if other is not o and other.wall_id == o.wall_id:
            if abs(project(line, other.center) - s) < (other.width + o.width) / 2 - 0.005:
                raise EditRefused(f"{name} would overlap {other.tag or other.opening_id}.")


def _wall(u: UABM, wall_id: str) -> tuple[FloorPlan, Wall]:
    for f in u.floors:
        for w in f.walls:
            if w.wall_id == wall_id:
                return f, w
    raise EditRefused(f"{wall_id} does not exist.")


def _opening(u: UABM, opening_id: str) -> tuple[FloorPlan, Opening]:
    for f in u.floors:
        for o in f.openings:
            if o.opening_id == opening_id:
                return f, o
    raise EditRefused(f"{opening_id} does not exist.")


def _floor(u: UABM, floor_id: str) -> FloorPlan:
    floor = next((f for f in u.floors if f.floor_id == floor_id), None)
    if floor is None:
        raise EditRefused(f"{floor_id} does not exist.")
    return floor


def _next_id(prefix: str, floor: FloorPlan, used: list[str]) -> str:
    tag = "G" if floor.level_index == 0 else (f"B{-floor.level_index}" if floor.level_index < 0 else str(floor.level_index))
    n = 1
    while f"{prefix}-{tag}-U{n:02d}" in used:  # U marks an element the user added
        n += 1
    return f"{prefix}-{tag}-U{n:02d}"


def _by_user(user: str, action: str) -> Provenance:
    return Provenance(origin_type=OriginType.CONFIRMED, confidence=1.0, note=f"{action} by {user}")


def _long_enough(w: Wall) -> None:
    if math.dist(w.start_point, w.end_point) < MIN_WALL:
        raise EditRefused(f"{w.wall_id} would be shorter than {MIN_WALL:.2f} m.")


def _add_wall(u: UABM, e: E.AddWall, user: str) -> set[str]:
    floor = _floor(u, e.floor_id)
    wall = Wall(
        wall_id=_next_id("W", floor, [w.wall_id for w in floor.walls]), floor_id=floor.floor_id, start_point=e.start,
        end_point=e.end, thickness=e.thickness, provenance=_by_user(user, "added"),
    )  # fmt: skip
    _long_enough(wall)
    floor.walls.append(wall)
    return {floor.floor_id}


def _update_wall(u: UABM, e: E.UpdateWall, user: str) -> set[str]:
    floor, wall = _wall(u, e.wall_id)
    if wall.arc is not None and (e.start or e.end):
        raise EditRefused("The ends of a curved wall cannot be moved. Delete it and draw it again.")
    wall.start_point = e.start or wall.start_point
    wall.end_point = e.end or wall.end_point
    wall.thickness = e.thickness or wall.thickness
    _long_enough(wall)
    wall.provenance.note = f"corrected by {user}"
    return {floor.floor_id}


def _delete_wall(u: UABM, e: E.DeleteWall, user: str) -> set[str]:
    floor, wall = _wall(u, e.wall_id)
    floor.walls.remove(wall)
    floor.openings = [o for o in floor.openings if o.wall_id != wall.wall_id]
    return {floor.floor_id}


def _move_corner(u: UABM, e: E.MoveCorner, user: str) -> set[str]:
    floor = _floor(u, e.floor_id)
    moved = 0
    for w in floor.walls:
        for end in ("start_point", "end_point"):
            if math.dist(getattr(w, end), e.at) <= JOINT:
                if w.arc is not None:
                    raise EditRefused("A curved wall ends here, so this corner cannot be moved.")
                setattr(w, end, e.to)
                moved += 1
                _long_enough(w)
                w.provenance.note = f"corrected by {user}"
    if not moved:
        raise EditRefused("No wall ends at that point.")
    return {floor.floor_id}


def _add_opening(u: UABM, e: E.AddOpening, user: str) -> set[str]:
    floor, wall = _wall(u, e.wall_id)
    floor.openings.append(
        Opening(
            opening_id=_next_id(e.opening_type.value[0], floor, [o.opening_id for o in floor.openings]),
            wall_id=wall.wall_id, opening_type=e.opening_type, center=e.center, width=e.width,
            provenance=_by_user(user, "added"),
        )  # fmt: skip
    )
    return {floor.floor_id}


def _update_opening(u: UABM, e: E.UpdateOpening, user: str) -> set[str]:
    floor, o = _opening(u, e.opening_id)
    if e.center or e.width:
        o.center, o.width = e.center or o.center, e.width or o.width
        o.provenance.note = f"corrected by {user}"
    if e.opening_type and e.opening_type is not o.opening_type:
        o.opening_type = e.opening_type
        o.sill_height, o.head_height = o.sill_height.__class__(), o.head_height.__class__()
        o.provenance.note = f"type set by {user}"
    if e.tag is not None:
        o.tag = e.tag or None
    o.provenance.confidence = 1.0
    return {floor.floor_id}


def _delete_opening(u: UABM, e: E.DeleteOpening, user: str) -> set[str]:
    floor, o = _opening(u, e.opening_id)
    floor.openings.remove(o)
    return {floor.floor_id}


def _space(u: UABM, space_id: str):
    for f in u.floors:
        for s in (*f.rooms, *f.voids):
            if space_id in (getattr(s, "room_id", None), getattr(s, "void_id", None)):
                return f, s
    raise EditRefused(f"{space_id} does not exist.")


def _relabel(floor: FloorPlan, space, text: str) -> None:
    from shapely.geometry import Point

    shape = to_shapely(space.boundary)
    floor.labels = [t for t in floor.labels if not shape.contains(Point(t.position))]
    p = shape.representative_point()
    floor.labels.append(PlanLabel(text=text, position=(round(p.x, 4), round(p.y, 4))))
    floor.voids = [v for v in floor.voids if v is not space]


def _label_space(u: UABM, e: E.LabelSpace, user: str) -> set[str]:
    floor, space = _space(u, e.space_id)
    text = clean(e.label)
    if VOID_RX.search(text.upper()) and hasattr(space, "room_id"):
        raise EditRefused("That name means an open space. Use 'mark as open space' instead.")
    _relabel(floor, space, text)
    return {floor.floor_id}


def _mark_void(u: UABM, e: E.MarkVoid, user: str) -> set[str]:
    floor, space = _space(u, e.room_id)
    _relabel(floor, space, "OPEN TO SKY" if e.open_to_sky else "DOUBLE HEIGHT")
    return {floor.floor_id}


def _confirm_issue(u: UABM, e: E.ConfirmIssue, user: str) -> set[str]:
    if e.code not in CONFIRMABLE:
        raise EditRefused("This has to be corrected. It cannot be accepted as it is.")
    found = [i for i in u.issues if i.code == e.code and (not e.element_ids or set(e.element_ids) == set(i.element_ids))]
    if not found:
        raise EditRefused("That point is no longer open.")
    for i in found:
        i.needs_user, i.resolved_by = False, user
        if e.code == "UNMARKED_OPENING":
            for oid in i.element_ids:
                _opening(u, oid)[1].provenance.confidence = 1.0
    return set()


_APPLY = {
    "ADD_WALL": _add_wall,
    "UPDATE_WALL": _update_wall,
    "DELETE_WALL": _delete_wall,
    "MOVE_CORNER": _move_corner,
    "ADD_OPENING": _add_opening,
    "UPDATE_OPENING": _update_opening,
    "DELETE_OPENING": _delete_opening,
    "LABEL_SPACE": _label_space,
    "MARK_VOID": _mark_void,
    "CONFIRM_ISSUE": _confirm_issue,
}

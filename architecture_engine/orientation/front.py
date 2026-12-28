"""Which side looks like the front, from what the plan shows there."""

from __future__ import annotations

from shapely.geometry import Point

from architecture_engine.massing import outdoor_columns, outdoor_parts
from shared.contracts.building import UABM, FacadeSegment
from shared.contracts.orientation import FrontHint
from shared.plan_geometry import strip_on_path, to_shapely

REACH = 5.0  # metres in front of a wall that still belong to it


def likely_front(uabm: UABM) -> FrontHint | None:
    """None when the plan gives no clear answer. North is no evidence: houses face every direction."""
    floor = next((f for f in uabm.ordered_floors() if f.level_index >= 0), None)
    sides = [f for f in uabm.facades if floor and f.floor_id == floor.floor_id and not f.is_courtyard]
    if not sides:
        return None

    def before(f: FacadeSegment, shapes) -> int:
        strip = strip_on_path(f.path, 0, f.length, 0, REACH)
        return sum(strip.contains(Point(s.centroid)) for s in shapes)

    columns = [to_shapely(c.boundary) for c in outdoor_columns(floor)]
    stairs = [to_shapely(s.boundary) for s in outdoor_parts(floor)[0]]
    door = uabm.reasoning.main_entrance_id
    points: dict[int, int] = {}
    said: dict[int, list[str]] = {}
    for reason, worth, on in (
        ("free-standing columns", 3, [f for f in sides if before(f, columns)]),
        ("the entrance door", 2, [f for f in sides if door in f.opening_ids]),
        ("an outside stair", 1, [f for f in sides if before(f, stairs)]),
    ):
        for angle in {round(f.outward_angle) % 360 for f in on}:
            points[angle] = points.get(angle, 0) + worth
            said.setdefault(angle, []).append(reason)
    ranked = sorted(points, key=points.get, reverse=True)
    if not ranked or points[ranked[0]] < 2 or (len(ranked) > 1 and points[ranked[0]] == points[ranked[1]]):
        return None
    facing = [f for f in sides if round(f.outward_angle) % 360 == ranked[0]]
    best = next((f for f in facing if door in f.opening_ids), None) or max(facing, key=lambda f: f.length)
    return FrontHint(facade_id=best.facade_id, reasons=said[ranked[0]])

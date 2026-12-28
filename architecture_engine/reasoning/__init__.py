"""Room adjacency, external-wall relationships and entrances."""

from __future__ import annotations

from shapely.geometry import Point

from shared.contracts.building import UABM, RoomAdjacency, SpatialReasoning
from shared.enums import FacadeSide, OpeningType
from shared.plan_geometry import to_shapely, wall_line

LIVING_SPACES = {"ENTRANCE", "LIVING", "CIRCULATION", "RETAIL", "OFFICE", "DINING", None}


def reason(uabm: UABM) -> SpatialReasoning:
    out = SpatialReasoning()
    lowest = next((f for f in uabm.ordered_floors() if f.level_index >= 0), None)
    on_facade = {o: f for f in uabm.facades for o in f.opening_ids}
    beside: dict[str, set[str]] = {}
    for floor in uabm.floors:
        shapes = {r.room_id: to_shapely(r.boundary) for r in floor.rooms}
        walls = {w.wall_id: w for w in floor.walls}
        external = {w for f in uabm.facades if f.floor_id == floor.floor_id for w in f.wall_ids}
        for rid, shape in shapes.items():
            touching = [
                wid for wid in external
                if shape.buffer(walls[wid].thickness / 2 + 0.03).intersection(wall_line(walls[wid])).length > 0.3
            ]  # fmt: skip
            out.room_external_walls[rid] = sorted(touching)
        pairs: dict[tuple[str, str], list[str]] = {}
        for o in floor.openings:
            reach = walls[o.wall_id].thickness / 2 + 0.1
            near = sorted(rid for rid, s in shapes.items() if s.distance(Point(o.center)) <= reach)
            beside[o.opening_id] = set(near)
            if len(near) == 2 and o.opening_type in (OpeningType.DOOR, OpeningType.OPENING):
                pairs.setdefault((near[0], near[1]), []).append(o.opening_id)
        ids = list(shapes)
        for i, a in enumerate(ids):
            for b in ids[i + 1 :]:
                shared = shapes[a].buffer(0.13).intersection(shapes[b].buffer(0.13)).area
                key = (min(a, b), max(a, b))
                if shared > 0.05 or key in pairs:
                    out.adjacencies.append(
                        RoomAdjacency(room_a=key[0], room_b=key[1], via_opening_ids=pairs.get(key, []))
                    )
        if floor is lowest:
            for o in floor.openings:
                f = on_facade.get(o.opening_id)
                if f and not f.is_courtyard and o.opening_type in (OpeningType.DOOR, OpeningType.OPENING):
                    out.entrance_opening_ids.append(o.opening_id)

    out.main_entrance_id = _main_entrance(uabm, out.entrance_opening_ids, on_facade, beside)
    if out.main_entrance_id is None and out.entrance_opening_ids:
        out.notes.append("Several external doors could be the main entrance; none was chosen.")
    if not out.entrance_opening_ids:
        out.notes.append("No external door was found on the lowest floor.")
    return out


def _main_entrance(uabm, doors, on_facade, beside) -> str | None:
    """The one external door that fits best; None when the evidence does not decide."""
    if len(doors) == 1:
        return doors[0]
    types = {r.room_id: r.room_type for f in uabm.floors for r in f.rooms}
    openings = uabm.openings()

    def score(oid: str) -> tuple:
        rooms = {types.get(r) for r in beside.get(oid, ())}
        return (
            on_facade[oid].side is FacadeSide.FRONT,
            "ENTRANCE" in rooms,
            bool(rooms & LIVING_SPACES) and "KITCHEN" not in rooms,
            round(openings[oid].width, 2),
        )

    ranked = sorted(doors, key=score, reverse=True)
    if len(ranked) > 1 and score(ranked[0]) == score(ranked[1]):
        return None
    return ranked[0] if ranked else None

"""Vertical values: typical suggestions, and applying what the user states.

Suggestions are never written to the building. They only fill in the form, and the
user has to confirm it.
"""

from __future__ import annotations

from shared.contracts.building import UABM
from shared.contracts.common import Quantity
from shared.contracts.edits import HeightInput, LevelInput
from shared.enums import ApprovalStatus, OpeningType, OriginType


def suggestions(uabm: UABM) -> HeightInput:
    """Common residential values, or the ones already known."""
    v = uabm.vertical
    storey = 3.0

    def known(q: Quantity, typical: float) -> float:
        return q.value if q.value is not None else typical

    plinth = known(v.plinth_height, 0.45)
    ground = sum(f.level_index < 0 for f in uabm.floors)
    levels = []
    for i, f in enumerate(uabm.ordered_floors()):
        level = v.level(f.floor_id)
        levels.append(
            LevelInput(
                floor_id=f.floor_id,
                elevation=known(level.elevation, round(plinth + (i - ground) * storey, 3)),
                floor_to_floor=known(level.floor_to_floor, storey),
            )
        )
    return HeightInput(
        levels=levels, slab_thickness=known(v.slab_thickness, 0.15), plinth_height=plinth,
        parapet_height=known(v.parapet_height, 1.0), window_sill=0.9, window_head=2.1, door_head=2.1,
        ventilator_sill=1.8, ventilator_head=2.4,
    )  # fmt: skip


def apply_heights(uabm: UABM, given: HeightInput, user: str) -> UABM:
    out = uabm.model_copy(deep=True)
    v = out.vertical
    note = f"stated by {user}"
    for name in ("slab_thickness", "plinth_height", "parapet_height"):
        value = getattr(given, name)
        if value is not None:
            setattr(v, name, Quantity.confirmed(value, note))
    for item in given.levels:
        level = v.level(item.floor_id)
        if level is None:
            continue
        if item.floor_to_floor is not None:
            level.floor_to_floor = Quantity.confirmed(item.floor_to_floor, note)
        if item.elevation is not None:
            level.elevation = Quantity.confirmed(item.elevation, note)
    _derive_levels(out)

    exact = {o.opening_id: o for o in given.openings}
    ranges = {
        OpeningType.WINDOW: (given.window_sill, given.window_head),
        OpeningType.VENTILATOR: (given.ventilator_sill, given.ventilator_head),
        OpeningType.DOOR: (0.0, given.door_head),
        OpeningType.OPENING: (0.0, given.door_head),
    }
    for o in out.openings().values():
        if o.opening_id in exact:
            o.sill_height = Quantity.confirmed(exact[o.opening_id].sill, note)
            o.head_height = Quantity.confirmed(exact[o.opening_id].head, note)
            continue
        sill, head = ranges[o.opening_type]
        if o.scheduled_height and head is not None and not given.replace:
            # The drawing gives the height. With the stated head, the sill follows from it.
            o.sill_height = _derived(max(0.0, round(head - o.scheduled_height, 4)), f"head less the height of {o.tag} in the schedule")
            o.head_height = Quantity.confirmed(head, note)
            continue
        individual = o.sill_height.source and not o.sill_height.source.startswith("stated by")
        if head is None or (individual and not given.replace and o.sill_height.usable and o.head_height.usable):
            continue
        if sill is not None:
            o.sill_height = Quantity.confirmed(sill, note)
            o.head_height = Quantity.confirmed(head, note)
    return out


def _derive_levels(uabm: UABM) -> None:
    """A level can be worked out from the plinth and the storey heights below it."""
    v = uabm.vertical
    floors = uabm.ordered_floors()
    ground = next((f for f in floors if f.level_index == 0), None)
    if ground is None:
        return
    first = v.level(ground.floor_id)
    if _open(first.elevation) and v.plinth_height.usable:
        first.elevation = _derived(v.plinth_height.value, "plinth height")
    for lower, upper in zip(floors, floors[1:], strict=False):
        a, b = v.level(lower.floor_id), v.level(upper.floor_id)
        if a.elevation.usable and a.floor_to_floor.usable and _open(b.elevation):
            b.elevation = _derived(round(a.elevation.value + a.floor_to_floor.value, 4), "storey heights")


def _open(q: Quantity) -> bool:
    """Unknown, or worked out earlier and so due to be worked out again."""
    return not q.usable or q.origin_type is OriginType.DERIVED


def _derived(value: float, source: str) -> Quantity:
    return Quantity(
        value=value, origin_type=OriginType.DERIVED, approval_status=ApprovalStatus.NOT_REQUIRED, source=source
    )

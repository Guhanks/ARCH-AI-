"""Which facades and components a structured edit refers to."""

from __future__ import annotations

from shared.contracts.building import UABM, FacadeSegment
from shared.contracts.concept import ExteriorConcept, FacadeComponent, ProposedElement
from shared.contracts.export import RevisionChange
from shared.enums import ComponentType as C
from shared.enums import FacadeSide

#: Parts of the tower and the portico that can go on their own. The rest holds something up or keeps people safe.
LOOSE = {C.SCREEN, C.CANOPY, C.LIGHT}
BOUNDARY = {C.BOUNDARY_WALL, C.GATE, C.PIER, C.COPING, C.LIGHT}
#: What takes the new finish when a whole group is given one.
FACES = {
    "STAIR_TOWER": {C.STAIR_WALL}, "PORCH": {C.PORCH_ROOF, C.PARAPET, C.COPING}, "SETTING": {C.BOUNDARY_WALL, C.PIER},
}  # fmt: skip


def facades(change: RevisionChange, uabm: UABM) -> list[FacadeSegment]:
    """Facades named by the edit. Without a side, every outer facade is meant."""
    if change.facade_id:
        return [f for f in uabm.facades if f.facade_id == change.facade_id]
    out = [f for f in uabm.facades if change.floor_id in (None, f.floor_id)]
    if change.facade_side:
        return [f for f in out if f.side is change.facade_side]
    if change.compass:
        return [f for f in out if f.compass == change.compass and not f.is_courtyard]
    return [f for f in out if not f.is_courtyard]


def components(change: RevisionChange, uabm: UABM, concept: ExteriorConcept) -> list[FacadeComponent]:
    if change.component_ids:
        wanted = set(change.component_ids)
        found = [k for k in concept.components if k.component_id in wanted]
    else:
        anywhere = not (change.facade_side or change.facade_id or change.compass or change.floor_id)
        on = {f.facade_id for f in facades(change, uabm)}
        found = [
            k for k in concept.components
            if (change.component_type is None or k.component_type is change.component_type)
            and (anywhere or k.facade_id in on)
        ]  # fmt: skip
    if change.operation == "REMOVE_COMPONENTS":
        # A railing has no purpose without its balcony.
        gone = {k.host_opening_id for k in found if k.component_type is C.BALCONY}
        found += [
            k for k in concept.components
            if k.component_type is C.RAILING and k.host_opening_id in gone and k not in found
        ]  # fmt: skip
    return found


def elements(change: RevisionChange, concept: ExteriorConcept) -> list[ProposedElement]:
    """Parts of the stair tower, the portico or the setting that an edit refers to."""
    kind, group = change.component_type, change.element_group
    if change.component_ids:
        return [e for e in concept.elements if e.element_id in change.component_ids]
    if group is None:
        elsewhere = change.facade_id or change.compass or change.facade_side not in (None, FacadeSide.FRONT)
        if kind not in LOOSE or elsewhere:
            return []
        return [e for e in concept.elements if e.component_type is kind and change.floor_id in (None, e.floor_id)]
    kinds = BOUNDARY if group == "SETTING" and kind is C.BOUNDARY_WALL else {kind} if kind else None
    if change.operation == "SET_FACADE_MATERIAL":
        kinds = {C.BOUNDARY_WALL, C.PIER} if kind is C.BOUNDARY_WALL else kinds or FACES[group]
    return [e for e in concept.elements if e.group == group and (kinds is None or e.component_type in kinds)]

"""Which facades and components a structured edit refers to."""

from __future__ import annotations

from shared.contracts.building import UABM, FacadeSegment
from shared.contracts.concept import ExteriorConcept, FacadeComponent
from shared.contracts.export import RevisionChange
from shared.enums import ComponentType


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
        gone = {k.host_opening_id for k in found if k.component_type is ComponentType.BALCONY}
        found += [
            k for k in concept.components
            if k.component_type is ComponentType.RAILING and k.host_opening_id in gone and k not in found
        ]  # fmt: skip
    return found

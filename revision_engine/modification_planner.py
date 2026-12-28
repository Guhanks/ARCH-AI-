"""Order and check structured edits before they are applied."""

from __future__ import annotations

from revision_engine import component_selector as select
from revision_engine.vocabulary import GROUP_NAMES
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.export import RevisionChange, RevisionPlan

#: A new style replaces everything, so finer edits must follow it.
_ORDER = (
    "SET_STYLE", "SET_ROOF_TYPE", "REMOVE_COMPONENTS", "ADD_ELEMENTS", "ADD_SUNSHADES", "SET_PROJECTION", "SET_PARAPET_HEIGHT",
    "SET_FACADE_MATERIAL", "SET_MATERIAL_COLOR",
)  # fmt: skip


def order(plan: RevisionPlan) -> RevisionPlan:
    out = plan.model_copy(deep=True)
    out.changes.sort(key=lambda c: _ORDER.index(c.operation))
    return out


def describe(change: RevisionChange, uabm: UABM, concept: ExteriorConcept) -> str:
    """One line in plain words, shown before the user commits to the change."""
    where = ""
    if change.facade_side:
        where = f" on the {change.facade_side.value.lower()}"
    elif change.compass:
        where = f" facing {change.compass}"
    elif change.facade_id:
        where = f" on {change.facade_id}"
    if change.floor_id:
        where += f", {uabm.floor(change.floor_id).name.lower()}"
    part = (change.component_type.value.replace("_", " ").lower() + "s") if change.component_type else "parts"
    texture = "a smooth finish" if change.texture == "NONE" else (change.texture or "").lower()
    look = " ".join(filter(None, [texture, change.color or ""])).strip()
    known = concept.material(change.material_id or "")
    material = known.name if known else (change.material_id or "")
    group = GROUP_NAMES.get(change.element_group or "", "")
    if group and change.component_type:
        group = change.component_type.value.replace("_", " ").lower()
    match change.operation:
        case "SET_FACADE_MATERIAL" if group:
            return f"Finish the {group} in {look or material}."
        case "REMOVE_COMPONENTS" if group:
            return f"Remove the {group}."
        case "ADD_ELEMENTS":
            return f"Add the {group}."
        case "SET_FACADE_MATERIAL":
            count = len(select.facades(change, uabm))
            return f"Finish {count} facade{'s' if count != 1 else ''}{where} in {look or material}."
        case "SET_MATERIAL_COLOR":
            if known and change.texture == known.texture and change.color:
                return f"Change the colour of {material} to {change.color}."
            return f"Change {material} to {look}."
        case "SET_PARAPET_HEIGHT":
            return "Remove the parapet." if not change.value else f"Set the parapet to {change.value:.2f} m{where}."
        case "SET_ROOF_TYPE":
            return f"Change the roof to {change.roof_type.value.lower() if change.roof_type else '?'}."
        case "REMOVE_COMPONENTS":
            count = len(select.components(change, uabm, concept)) + len(select.elements(change, concept))
            return f"Remove {count} {part}{where}."
        case "ADD_SUNSHADES":
            return f"Add sunshades to windows without one{where}."
        case "SET_PROJECTION":
            return f"Set {part}{where} to project {change.value or 0:.2f} m."
        case "SET_STYLE":
            return f"Redesign the exterior in a {change.style.value.lower() if change.style else '?'} style."
    return change.operation

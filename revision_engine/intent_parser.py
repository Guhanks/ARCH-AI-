"""Turn a sentence into structured edits.

Handles short, direct requests. Anything it cannot place is reported back rather than
guessed, and requests that would alter the confirmed building are refused.
"""

from __future__ import annotations

import re

from revision_engine.component_selector import LOOSE
from revision_engine.vocabulary import (
    COMPASS,
    GROUP_NAMES,
    GROUPS,
    PARTS,
    ROOFS,
    SIDES,
    STYLES,
    TEXTURES,
    find,
    find_color,
    find_length,
)
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.export import RevisionChange, RevisionPlan
from shared.enums import ComponentType, RoofType

_VERBS = (
    r"change|make|set|use|add|remove|delete|paint|clad|raise|lower|increase|decrease|reduce|extend|replace|turn|"
    r"give|move|enlarge|widen|shift|put|cover|finish|get rid|take|resize|relocate|shrink|deepen|switch|convert|try"
)
_SPLIT = re.compile(rf"(?:\.(?!\d)|[;\n])+|,?\s*\b(?:and then|then|and|also|,)\s+(?=(?:also\s+|please\s+)?(?:{_VERBS})\b)|,\s*(?=(?:{_VERBS})\b)")
_ADD = r"\b(?:add|put|include|install|build|give|want|need|show|bring back)\b"
_REMOVE = r"\b(?:remove|delete|get rid of|take (?:away|off|out)|without|no more|drop)\b"
_FABRIC = r"(?:windows?|doors?|ventilators?|openings?|walls?|rooms?|floors?|storeys?|stories|columns?|stair(?:case)?s?|courtyards?|footprint|plot|bed ?rooms?|kitchens?)"
_GEOMETRY = re.compile(
    rf"\b(?:move|shift|relocate|resize|widen|enlarge|shrink|extend|narrow)\b.*\b{_FABRIC}\b"
    rf"|\b(?:add|insert|remove|delete|take (?:away|out)|get rid of|close up|block)\b(?:\s+\w+){{0,4}}?\s+{_FABRIC}\b"
    rf"|\b{_FABRIC}\b.*\b(?:bigger|smaller|wider|narrower|taller|larger|shorter)\b"
    rf"|\b(?:bigger|smaller|wider|narrower|taller|larger|extra|another|new)\s+{_FABRIC}\b"
)
_FRAMES = re.compile(r"\b(?:window|door)?\s*frames?\b|\bwindows?\b")
_DOOR = re.compile(r"\bdoors?\b")
_ALL_WALLS = re.compile(r"\b(?:walls?|facades?|façades?|elevations?|exterior|house|building|sides?|outside|storeys?|floors?)\b")


def parse(text: str, concept: ExteriorConcept, uabm: UABM) -> RevisionPlan:
    plan = RevisionPlan(request=text)
    for raw in _SPLIT.split(text):
        clause = " ".join((raw or "").lower().replace("–", "-").split()).strip(" ,")
        clause = re.sub(r"^(?:please|also|and|then|can you|could you|i want to|i would like to|i'd like to)\s+", "", clause)
        if not clause:
            continue
        refusal = _refusal(clause)
        if refusal:
            plan.refused.append(refusal)
            continue
        change = _read(clause, concept, uabm)
        if isinstance(change, RevisionChange):
            plan.changes.append(change)
        else:
            plan.not_understood.append(change or raw.strip())
    return plan


def _refusal(clause: str) -> str | None:
    about_finish = find(TEXTURES, clause) or find_color(clause)
    without_parts = clause
    for words in [*GROUPS.values(), *PARTS.values()]:
        without_parts = re.sub(rf"\b(?:{words})\b", "", without_parts)
    if _GEOMETRY.search(without_parts) and not (about_finish and not re.search(r"\b(?:move|shift|add|insert)\b", clause)):
        if find(PARTS, clause) and not re.search(r"\b(?:move|shift|enlarge|widen)\b", clause):
            return None  # "remove the sunshades on the first floor" is about the shades
        return (
            f'"{clause}" would change the confirmed building. Doors, windows, walls and floors come from the drawing. '
            "Correct them in the geometry review instead."
        )
    if re.search(_REMOVE, clause) and re.search(PARTS[ComponentType.RAILING], clause) and "balcon" not in clause:
        return f'"{clause}": a balcony cannot be left without its railing. Remove the balcony as well if you want it gone.'
    return None


def _read(clause: str, concept: ExteriorConcept, uabm: UABM) -> RevisionChange | str | None:
    where = _where(clause, uabm)
    if isinstance(where, str):
        return where
    if re.search(r"\bparapets?\b", clause):
        return _parapet(clause, concept)
    texture, color = find(TEXTURES, clause), find_color(clause)
    if re.search(r"\broofs?\b", clause):
        kind = find(ROOFS, clause)
        if kind:
            return RevisionChange(operation="SET_ROOF_TYPE", roof_type=kind)
        if texture or color:
            return _recolor("M-ROOF", concept, color, texture)
        return None
    style = find(STYLES, clause)
    if style and re.search(r"\b(?:style|look|feel|more|design|concept|make|switch|convert|try)\b", clause):
        return RevisionChange(operation="SET_STYLE", style=style)
    part, group = find(PARTS, clause), find(GROUPS, clause)
    if group and not part:
        return _group(clause, concept, *group, color, texture)
    in_front = [e for e in concept.elements if e.component_type is part and part in LOOSE]
    if part and re.search(_REMOVE, clause):
        present = [k for k in concept.components if k.component_type is part]
        if not (present or in_front):
            return f"There is no {part.value.lower()} in this design to remove."
        return RevisionChange(operation="REMOVE_COMPONENTS", component_type=part, **where)
    if part is ComponentType.SUNSHADE and re.search(_ADD, clause):
        return RevisionChange(operation="ADD_SUNSHADES", value=find_length(clause), **where)
    if part and not (texture or color):
        return _depth(clause, part, concept, where)
    if part:
        used = {k.material_id for k in [*concept.components, *in_front] if k.component_type is part}
        if not used:
            return f"There is no {part.value.lower()} in this design."
        return _recolor(sorted(used)[0], concept, color, texture)
    if not (texture or color):
        return None
    if _DOOR.search(clause) and not _FRAMES.search(clause):
        return _recolor("M-DOOR", concept, color, texture)
    if _FRAMES.search(clause):
        return _recolor("M-FRAME", concept, color, texture)
    if re.search(r"\btrims?\b", clause):
        return _recolor("M-TRIM", concept, color, texture)
    if where or _ALL_WALLS.search(clause):
        return RevisionChange(operation="SET_FACADE_MATERIAL", color=color, texture=texture, **where)
    return None


def _group(clause, concept, group, kind, color, texture) -> RevisionChange | str | None:
    """An edit to the stair tower, the portico or what stands around the house."""
    name = kind.value.replace("_", " ").lower() if kind else GROUP_NAMES[group]
    there = [e for e in concept.elements if e.group == group and kind in (None, e.component_type)]
    if re.search(_REMOVE, clause):
        if not there:
            return f"There is no {name} in this design to remove."
        return RevisionChange(operation="REMOVE_COMPONENTS", element_group=group, component_type=kind)
    if color or texture:
        if not there or kind is ComponentType.LAWN:
            return None if there else f"There is no {name} in this design."
        return RevisionChange(operation="SET_FACADE_MATERIAL", element_group=group, component_type=kind, color=color, texture=texture)
    if re.search(_ADD, clause):
        return RevisionChange(operation="ADD_ELEMENTS", element_group=group, component_type=kind)
    return None


def _where(clause: str, uabm: UABM) -> dict | str:
    out: dict = {}
    side = find(SIDES, clause)
    if side:
        out["facade_side"] = side
    else:
        compass = find(COMPASS, clause)
        if compass:
            if not uabm.orientation.north_known:
                return f'"{clause}" names a compass direction, but north is not known. Say front, rear, left or right.'
            matching = [f for f in uabm.facades if f.compass == compass and not f.is_courtyard]
            if not matching:
                return f"No facade faces {compass}."
            out["compass"] = compass
    names = {"ground floor": 0, "first floor": 1, "second floor": 2, "third floor": 3, "upper floor": 1, "upstairs": 1}
    for name, level in names.items():
        if name in clause:
            floor = next((f for f in uabm.floors if f.level_index == level), None)
            if floor is None:
                return f"This building has no {name}."
            out["floor_id"] = floor.floor_id
    return out


def _parapet(clause: str, concept: ExteriorConcept) -> RevisionChange | str | None:
    current = max((r.parapet_height for r in concept.roofs), default=0.0)
    if re.search(_REMOVE, clause):
        return RevisionChange(operation="SET_PARAPET_HEIGHT", value=0.0)
    if not any(r.roof_type is RoofType.FLAT for r in concept.roofs):
        return "This design has no flat roof, so it has no parapet."
    size = find_length(clause)
    up = re.search(r"\b(?:raise|increase|higher|taller)\b", clause)
    down = re.search(r"\b(?:lower|reduce|decrease|shorter)\b", clause)
    if size is None:
        if not (up or down):
            return None
        return RevisionChange(operation="SET_PARAPET_HEIGHT", value=round(max(0.0, current + (0.3 if up else -0.3)), 3))
    if re.search(r"\bby\b", clause) and (up or down):
        size = max(0.0, current + (size if up else -size))
    return RevisionChange(operation="SET_PARAPET_HEIGHT", value=round(size, 3))


def _depth(clause: str, part: ComponentType, concept: ExteriorConcept, where: dict) -> RevisionChange | str | None:
    present = [k for k in concept.components if k.component_type is part]
    if not present:
        return f"There is no {part.value.lower()} in this design."
    current = max(k.projection for k in present)
    size = find_length(clause)
    more = re.search(r"\b(?:deeper|longer|bigger|larger|extend|increase|wider|further)\b", clause)
    less = re.search(r"\b(?:shallower|shorter|smaller|reduce|decrease)\b", clause)
    if size is None:
        if not (more or less):
            return None
        size = current * (1.25 if more else 0.75)
    elif re.search(r"\bby\b", clause) and (more or less):
        size = current + (size if more else -size)
    if size <= 0:
        return f'"{clause}" would leave no {part.value.lower()} at all. Ask to remove it instead.'
    return RevisionChange(operation="SET_PROJECTION", component_type=part, value=round(size, 3), **where)


def _recolor(material_id: str, concept: ExteriorConcept, color, texture) -> RevisionChange | str:
    if concept.material(material_id) is None:
        return "That material is not used in this design."
    return RevisionChange(operation="SET_MATERIAL_COLOR", material_id=material_id, color=color, texture=texture)

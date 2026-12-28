"""Apply structured edits to a copy of a concept. The original is never touched."""

from __future__ import annotations

from ai_engine.agents.exterior_design.designer import design
from ai_engine.agents.exterior_design.styles import STYLES
from ai_engine.agents.exterior_design.wording import intent
from revision_engine import component_selector as select
from revision_engine.vocabulary import DEFAULT_COLOR, GROUP_NAMES
from shared.contracts.building import UABM
from shared.contracts.common import Assumption
from shared.contracts.concept import DesignPreferences, ExteriorConcept, MaterialSpec
from shared.contracts.export import RevisionChange, RevisionPlan
from shared.enums import ApprovalStatus, ComponentType, RoofType

MAX_PARAPET = 2.0


class CannotApply(ValueError):
    """The edit is understood but not possible in this design. The message is for the user."""


def apply(uabm: UABM, concept: ExteriorConcept, plan: RevisionPlan, new_id: str) -> ExteriorConcept:
    out = concept.model_copy(deep=True)
    for change in plan.changes:
        out = _STEPS[change.operation](uabm, out, change)
    out.concept_id = new_id
    out.status = "PROPOSED"
    out.design_intent = intent(out)
    known = {(a.assumption_id, a.statement) for a in concept.assumptions if a.approval_status is ApprovalStatus.APPROVED}
    for a in out.assumptions:
        # Approval carries over only for statements that are word for word the same.
        a.approval_status = (
            ApprovalStatus.APPROVED if (a.assumption_id, a.statement) in known else ApprovalStatus.PENDING
        )
    return ExteriorConcept.model_validate(out.model_dump())


def _facade_material(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    if change.element_group:
        return _element_material(c, change)
    on = select.facades(change, uabm)
    if not on:
        raise CannotApply("No facade matches that description.")
    if not (change.color or change.texture or change.material_id):
        raise CannotApply("Say which material or colour to use.")
    ids = {f.facade_id for f in on}
    current = next((t.material_id for t in c.facade_treatments if t.facade_id in ids), None)
    material = change.material_id or _material(c, change, c.material(current)).material_id
    if c.material(material) is None:
        raise CannotApply(f"{material} is not a material in this design.")
    for t in c.facade_treatments:
        if t.facade_id in ids:
            t.material_id = material
    for floor in uabm.floors:
        outer = {f.facade_id for f in uabm.facades if f.floor_id == floor.floor_id and not f.is_courtyard}
        if outer and outer <= ids:  # the whole storey changed, so its slab edge and parapet follow
            c.floor_finishes[floor.floor_id] = material
            for r in c.roofs:
                if r.floor_id == floor.floor_id:
                    r.parapet_material_id = material
    return c


def _element_material(c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    chosen = select.elements(change, c)
    if not chosen:
        raise CannotApply("Nothing in this design matches that description.")
    if not (change.color or change.texture or change.material_id):
        raise CannotApply("Say which material or colour to use.")
    material = change.material_id or _material(c, change, c.material(chosen[0].material_id)).material_id
    if c.material(material) is None:
        raise CannotApply(f"{material} is not a material in this design.")
    for e in chosen:
        e.material_id = material
    return c


def _material(c: ExteriorConcept, change: RevisionChange, base: MaterialSpec | None) -> MaterialSpec:
    texture = change.texture or (base.texture if base else "PLASTER")
    color = (change.color or (DEFAULT_COLOR.get(texture) if change.texture else None) or base.base_color).upper()
    for m in c.materials:
        if m.base_color.upper() == color and m.texture == texture and m.material_id.startswith("M-USER"):
            return m
    number = 1 + max((int(m.material_id[7:]) for m in c.materials if m.material_id.startswith("M-USER-")), default=0)
    metal = texture == "METAL"
    spec = MaterialSpec(
        material_id=f"M-USER-{number}",
        name=f"{'Painted plaster' if texture == 'PLASTER' else texture.capitalize()} {color}",
        base_color=color,
        texture=texture,
        roughness=0.45 if metal else 0.8,
        metallic=0.6 if metal else 0.0,
    )
    c.materials.append(spec)
    return spec


def _material_color(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    m = c.material(change.material_id or "")
    if m is None:
        raise CannotApply("That material is not used in this design.")
    if m.transmission > 0 and change.texture:
        raise CannotApply("Glass keeps its material. Only its tint can change.")
    if change.texture:
        m.texture = change.texture
        m.metallic = 0.6 if change.texture == "METAL" else 0.0
        if not change.color:
            m.base_color = DEFAULT_COLOR.get(change.texture, m.base_color)
    if change.color:
        m.base_color = change.color
    m.name = f"{m.name.split(' (')[0]} (changed)"
    return c


def _parapet(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    if change.value is None or not 0 <= change.value <= MAX_PARAPET:
        raise CannotApply(f"A parapet can be between 0 and {MAX_PARAPET:g} m high.")
    flat = [r for r in c.roofs if r.roof_type is RoofType.FLAT and change.floor_id in (None, r.floor_id)]
    if not flat:
        raise CannotApply("There is no flat roof there, so there is no parapet to change.")
    for r in flat:
        r.parapet_height = change.value
    _restate(c, "A-PARAPET", f"Parapet height of {change.value:.2f} m was requested in a revision.",
             [r.roof_id for r in flat])  # fmt: skip
    return c


def _roof_type(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    if change.roof_type is None:
        raise CannotApply("Say which roof type to use: flat, gable or hip.")
    if change.roof_type is not RoofType.FLAT and any(e.group != "SETTING" for e in c.elements):
        raise CannotApply(
            "The stair tower and the portico of this design belong to a flat roof. "
            "Ask for the tropical or the traditional style to get a pitched roof."
        )
    parapet = max((r.parapet_height for r in c.roofs), default=0.0) or None
    fresh = design(uabm, c.building_version, c.concept_id, c.style,
                   DesignPreferences(roof_type=change.roof_type, parapet_height=parapet, **_kept(c)))  # fmt: skip
    old = {r.roof_id: r for r in c.roofs}
    if not any(r.roof_type is change.roof_type for r in fresh.roofs):
        raise CannotApply(f"A {change.roof_type.value.lower()} roof does not fit the outline of this building.")
    for r in fresh.roofs:
        if r.roof_id in old:
            r.material_id = old[r.roof_id].material_id
            r.parapet_material_id = old[r.roof_id].parapet_material_id
    c.roofs = fresh.roofs
    c.rationale = [r for r in c.rationale if not r.startswith("The roof over")]
    c.rationale += [r for r in fresh.rationale if r.startswith("The roof over")]
    kinds = ", ".join(sorted({r.roof_type.value.lower() for r in c.roofs}))
    _restate(c, "A-ROOF", f"The drawings give no roof construction. The {kinds} roof shown is a proposal.",
             [r.roof_id for r in c.roofs], critical=True)  # fmt: skip
    return c


def _kept(c: ExteriorConcept) -> dict:
    """Preferences that keep what the user has already taken out of this design."""
    groups = {e.group for e in c.elements}
    return {"stair_tower": "STAIR_TOWER" in groups or not STYLES[c.style].modern, "setting": "SETTING" in groups}


def _place(k) -> tuple:
    return k.component_type, k.facade_id, *(round(x, 3) for x in (k.u_start, k.u_end, k.z_bottom, k.z_top))


def _tower(uabm: UABM, c: ExteriorConcept, wanted: bool) -> ExteriorConcept:
    """Put the stair tower up or take it away. The portico and the roof edge next to it follow."""
    flat = next((r.roof_type for r in c.roofs), RoofType.FLAT)
    around = _kept(c)["setting"]
    was, new = (
        design(uabm, c.building_version, c.concept_id, c.style, DesignPreferences(roof_type=flat, stair_tower=t, setting=around))
        for t in (not wanted, wanted)
    )
    if any(e.group == "STAIR_TOWER" for e in new.elements) is not wanted:
        raise CannotApply("A stair tower needs a stair drawn against the front of the house, a flat roof and a modern style.")
    # The ground closes up where the tower stood, so the surroundings are laid out again too.
    finish = {e.element_id: e.material_id for e in c.elements}
    taken = {e.element_id for e in was.elements} - finish.keys()
    c.elements = [e for e in new.elements if e.element_id not in taken]
    for e in c.elements:
        e.material_id = finish.get(e.element_id, e.material_id)
    known = {m.material_id for m in c.materials}
    c.materials += [m for m in new.materials if m.material_id not in known]
    edges = {r.roof_id: r.open_to for r in new.roofs}
    for r in c.roofs:
        r.open_to = edges.get(r.roof_id, r.open_to)
    before, after = ({_place(k): k for k in x.components} for x in (was, new))
    c.components = [k for k in c.components if _place(k) in after or _place(k) not in before]
    used = {k.component_id for k in c.components}
    for place, k in after.items():
        if place not in before:
            k.component_id = k.component_id if k.component_id not in used else f"{k.component_id}-R"
            c.components.append(k)
    about = ("A-TOWER", "A-PORCH", "A-OUTSIDE")
    c.assumptions = [a for a in c.assumptions if not a.assumption_id.startswith(about)]
    c.assumptions += [a for a in new.assumptions if a.assumption_id.startswith(about)]
    return c


def _remove_elements(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    if change.element_group == "PORCH" and change.component_type is None:
        raise CannotApply("The portico roof rests on columns that the drawing shows, so it cannot be left out.")
    chosen = select.elements(change, c)
    if not chosen:
        raise CannotApply(f"There is no {GROUP_NAMES[change.element_group]} in this design to remove.")
    if change.element_group == "STAIR_TOWER" and change.component_type is None:
        return _tower(uabm, c, False)
    c.elements = [e for e in c.elements if e not in chosen]
    return _forget(c)


def _forget(c: ExteriorConcept) -> ExteriorConcept:
    """An assumption about parts that are gone has nothing left to say."""
    needed = {e.assumption_id for e in c.elements}
    c.assumptions = [
        a for a in c.assumptions
        if not a.assumption_id.startswith(("A-TOWER", "A-PORCH", "A-SETTING")) or a.assumption_id in needed
    ]  # fmt: skip
    return c


def _add_elements(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    if change.element_group is None:
        raise CannotApply("Say what to add: the stair tower or the surroundings.")
    there = select.elements(change, c)
    if there and change.element_group != "SETTING":
        raise CannotApply(f"This design already has a {GROUP_NAMES[change.element_group]}.")
    if change.element_group == "PORCH":
        raise CannotApply("A portico needs columns drawn in front of the house, a flat roof and a modern style.")
    if change.element_group == "STAIR_TOWER":
        return _tower(uabm, c, True)
    fresh = design(uabm, c.building_version, c.concept_id, c.style, DesignPreferences(roof_type=c.roofs[0].roof_type))
    have = {e.element_id for e in c.elements}
    some = any(e.group == "SETTING" for e in c.elements)
    wanted = select.elements(change if some else change.model_copy(update={"component_type": None}), fresh)
    added = [e for e in wanted if e.element_id not in have]
    if not added:
        raise CannotApply("The surroundings already show that.")
    c.elements += added
    known = {m.material_id for m in c.materials}
    c.materials += [m for m in fresh.materials if m.material_id not in known and m.material_id in {e.material_id for e in added}]
    if not any(a.assumption_id == "A-SETTING" for a in c.assumptions):
        c.assumptions += [a for a in fresh.assumptions if a.assumption_id == "A-SETTING"]
    return c


def _remove(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    if change.element_group:
        return _remove_elements(uabm, c, change)
    loose = select.elements(change, c)
    c.elements = [e for e in c.elements if e not in loose]
    gone = {k.component_id for k in select.components(change, uabm, c)}
    if not (gone or loose):
        raise CannotApply("Nothing in this design matches that description.")
    _forget(c)
    hosts = {k.host_opening_id for k in c.components if k.component_id in gone}
    c.components = [k for k in c.components if k.component_id not in gone]
    left = {k.host_opening_id for k in c.components if k.component_type is ComponentType.BALCONY}
    c.assumptions = [
        a for a in c.assumptions
        if not (a.assumption_id.startswith("A-BALCONY-") and set(a.element_ids) & hosts and not set(a.element_ids) & left)
    ]  # fmt: skip
    return c


def _add_shades(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    on = {f.facade_id for f in select.facades(change, uabm)}
    fresh = design(uabm, c.building_version, c.concept_id, c.style, DesignPreferences(sunshades=True))
    trim = next((k.material_id for k in c.components if k.component_type is ComponentType.SUNSHADE), "M-TRIM")
    if c.material(trim) is None:
        trim = c.materials[0].material_id
    shaded = {k.host_opening_id for k in c.components if k.component_type is ComponentType.SUNSHADE}
    used = {k.component_id for k in c.components}
    added = 0
    for k in fresh.components:
        if k.component_type is not ComponentType.SUNSHADE or k.facade_id not in on or k.host_opening_id in shaded:
            continue
        blocked = any(
            o.facade_id == k.facade_id and o.u_start < k.u_end and o.u_end > k.u_start
            and o.z_bottom < k.z_top and o.z_top > k.z_bottom
            for o in c.components
        )  # fmt: skip
        if blocked:
            continue
        added += 1
        n = 1
        while f"SUNSHADE-{k.facade_id}-R{n:02d}" in used:
            n += 1
        k.component_id = f"SUNSHADE-{k.facade_id}-R{n:02d}"
        used.add(k.component_id)
        k.material_id = trim
        if change.value:
            k.projection = min(change.value, 3.0)
        c.components.append(k)
    if not added:
        raise CannotApply("Every window there already has a sunshade, or there is no room for one.")
    return c


def _projection(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    if change.value is None or not 0.02 <= change.value <= 3.0:
        raise CannotApply("A projection can be between 0.02 and 3 m.")
    chosen = select.components(change, uabm, c)
    if not chosen:
        raise CannotApply("Nothing in this design matches that description.")
    hosts = {k.host_opening_id for k in chosen if k.component_type is ComponentType.BALCONY}
    for k in c.components:
        rail = k.component_type is ComponentType.RAILING and k.host_opening_id in hosts
        if k in chosen or rail:
            k.projection = change.value
    for a in c.assumptions:
        if a.assumption_id.startswith("A-BALCONY-") and set(a.element_ids) & hosts:
            a.statement = f"The balcony at {a.element_ids[0]} projects {change.value:.2f} m. It needs structural review."
    return c


def _style(uabm: UABM, c: ExteriorConcept, change: RevisionChange) -> ExteriorConcept:
    if change.style is None:
        raise CannotApply("Say which style to use.")
    return design(uabm, c.building_version, c.concept_id, change.style, DesignPreferences(**_kept(c)))


def _restate(c: ExteriorConcept, key: str, statement: str, elements: list[str], critical: bool = False) -> None:
    c.assumptions = [a for a in c.assumptions if a.assumption_id != key]
    c.assumptions.append(Assumption(assumption_id=key, statement=statement, critical=critical, element_ids=elements))


_STEPS = {
    "SET_FACADE_MATERIAL": _facade_material,
    "SET_MATERIAL_COLOR": _material_color,
    "SET_PARAPET_HEIGHT": _parapet,
    "SET_ROOF_TYPE": _roof_type,
    "REMOVE_COMPONENTS": _remove,
    "ADD_ELEMENTS": _add_elements,
    "ADD_SUNSHADES": _add_shades,
    "SET_PROJECTION": _projection,
    "SET_STYLE": _style,
}

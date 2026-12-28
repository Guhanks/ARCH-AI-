"""The one-line description of a design, written from what the design really contains."""

from __future__ import annotations

import re
from collections import Counter

from shared.contracts.concept import ExteriorConcept, MaterialSpec
from shared.enums import ComponentType, DesignStyle, RoofType

MOOD = {
    DesignStyle.CONTEMPORARY: "Crisp planes and strong contrast",
    DesignStyle.MINIMALIST: "Plain volumes and few materials",
    DesignStyle.TROPICAL: "Deep shade and natural materials",
    DesignStyle.TRADITIONAL: "Warm materials and classical details",
}
PARTS = [
    (ComponentType.PORTAL, "a framed entrance"), (ComponentType.CANOPY, "a canopy over the entrance"),
    (ComponentType.SUNSHADE, "shaded windows"), (ComponentType.BAND, "floor bands"),
    (ComponentType.FIN, "vertical fins"), (ComponentType.SCREEN, "slatted screens"),
    (ComponentType.BALCONY, "balconies"),
]  # fmt: skip
GROUPS = [("STAIR_TOWER", "a stair tower up to the roof"), ("PORCH", "a portico on the drawn columns")]
ROOFS = {RoofType.FLAT: "flat", RoofType.GABLE: "gable", RoofType.HIP: "hipped"}
CHOSEN = "in the chosen colour"


def _plain(m: MaterialSpec) -> str:
    """The name without a colour code or a remark: these belong in the material list."""
    name = re.sub(rf"\s*(#[0-9A-Fa-f]{{6}}|\(changed\)|{CHOSEN})", "", m.name).strip()
    return name[:1].lower() + name[1:]


def _roof(c: ExteriorConcept) -> str:
    kinds = [ROOFS[t] for t in ROOFS if any(r.roof_type is t for r in c.roofs)]
    if not kinds:
        return ""
    if kinds == ["flat"]:
        return "a flat roof with a parapet" if any(r.parapet_height for r in c.roofs) else "a flat roof"
    return f"a {kinds[0]} roof" if len(kinds) == 1 else " and ".join(kinds) + " roofs"


def intent(c: ExteriorConcept) -> str:
    walls = Counter(t.material_id for t in c.facade_treatments).most_common(1)
    wall = c.material(walls[0][0]) if walls else None
    present = {k.component_type for k in c.components}
    cladding = Counter(k.material_id for k in c.components if k.component_type is ComponentType.CLADDING).most_common(1)
    accent = c.material(cladding[0][0]) if cladding else None
    said = [f"{_plain(wall)} walls"] if wall else []
    if accent:
        said.append(_plain(accent) if "clad" in accent.name.lower() else f"{_plain(accent)} cladding")
    said += [text for kind, text in PARTS if kind in present]
    said += [r for r in [_roof(c)] if r]
    groups = {e.group for e in c.elements}
    said += [text for group, text in GROUPS if group in groups]
    if not said:
        return f"{MOOD[c.style]}."
    text = said[0] if len(said) == 1 else f"{', '.join(said[:-1])} and {said[-1]}"
    return f"{MOOD[c.style]}: {text}."

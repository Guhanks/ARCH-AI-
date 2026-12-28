"""Structural plausibility: points for an engineer to look at. Never a safety verdict."""

from __future__ import annotations

from shapely.ops import unary_union

from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.validation import Finding
from shared.enums import ComponentType as C
from shared.enums import Severity
from shared.plan_geometry import union_of

WIDE_OPENING = 2.4
LONG_PROJECTION = {C.BALCONY: 0.6, C.CANOPY: 1.0, C.SUNSHADE: 0.9, C.PORTAL: 0.6}
TALL_PARAPET = 1.2


def review(uabm: UABM, concept: ExteriorConcept) -> list[Finding]:
    out: list[Finding] = []
    floors = uabm.ordered_floors()
    for i, floor in enumerate(floors):
        body = union_of(floor.footprint)
        lower = [union_of(f.footprint) for f in floors[:i]]
        if lower:
            under = unary_union(lower)
            loose = body.difference(under.buffer(0.01))
            if 0.002 * body.area < loose.area < 0.95 * body.area:
                out.append(
                    _flag("CANTILEVER", f"{floor.name} projects over {loose.area:.1f} m² with nothing below it. "
                          "The drawings show no support.", [floor.floor_id])
                )  # fmt: skip
    for o in uabm.openings().values():
        if o.width > WIDE_OPENING:
            out.append(_flag("WIDE_OPENING", f"{o.tag or o.opening_id} is {o.width:.2f} m wide and needs a designed "
                             "lintel or beam.", [o.opening_id]))  # fmt: skip
    for k in concept.components:
        limit = LONG_PROJECTION.get(k.component_type)
        if limit is not None and k.projection > limit:
            out.append(_flag("PROJECTION", f"{k.component_type.title()} {k.component_id} projects {k.projection:.2f} m.",
                             [k.component_id]))  # fmt: skip
    for group, what in (("STAIR_TOWER", "The stair tower"), ("PORCH", "The portico roof")):
        if parts := [e.element_id for e in concept.elements if e.group == group]:
            out.append(_flag("PROPOSED_STRUCTURE", f"{what} is a proposal. The drawings show no structure for it.", parts[:1]))
    for r in concept.roofs:
        if r.parapet_height > TALL_PARAPET:
            out.append(_flag("TALL_PARAPET", f"The parapet on {r.roof_id} is {r.parapet_height:.2f} m high.", [r.roof_id]))
        if r.overhang > 0.75:
            out.append(_flag("ROOF_OVERHANG", f"The eaves of {r.roof_id} project {r.overhang:.2f} m.", [r.roof_id]))
    return out


def _flag(code: str, message: str, ids) -> Finding:
    return Finding(
        code=code, severity=Severity.WARNING, message=f"{message} A structural engineer must review this.",
        element_ids=list(ids),
    )  # fmt: skip

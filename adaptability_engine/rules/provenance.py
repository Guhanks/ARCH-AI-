"""Mandatory checks 9 and 10: provenance, and approval of critical assumptions."""

from __future__ import annotations

from adaptability_engine.context import Context
from adaptability_engine.rules import elements
from adaptability_engine.rules.base import fail, note, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import FACADE_ADDITIONS, FREE_STANDING, ApprovalStatus, OriginType


def _proposed_only(kind: str) -> bool:
    return kind in {t.value for t in FACADE_ADDITIONS | FREE_STANDING} | {"PARAPET", "COPING"}


def check_concept(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    c = ctx.concept
    if c.building_version < 1 or c.project_id != ctx.uabm.metadata.project_id:
        out.append(fail("WRONG_BUILDING", "The design was made for a different building.", [c.concept_id],
                        ctx.uabm.metadata.project_id, c.project_id, critical=True))  # fmt: skip
    if not c.source_refs:
        out.append(fail("SOURCE_MISSING", "The design does not name the drawings it was based on.", [c.concept_id]))
    for k in c.components:
        if k.origin_type is not OriginType.PROPOSED:
            out.append(fail("ORIGIN_WRONG", f"{k.component_id} is a design addition but is marked {k.origin_type}.",
                            [k.component_id], "PROPOSED", k.origin_type))  # fmt: skip
    for r in c.roofs:
        if r.origin_type is OriginType.CONFIRMED:
            out.append(fail("ORIGIN_WRONG", f"{r.roof_id} is marked as confirmed, but no drawing shows it.", [r.roof_id]))
    out += elements.declared(ctx)
    return result("PROVENANCE", out, max(1, len(c.components) + len(c.roofs) + len(c.elements)))


def check_model(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    u, c = ctx.uabm, ctx.concept
    known = {f.floor_id for f in u.floors} | set(u.walls()) | set(u.openings())
    known |= {x.column_id for f in u.floors for x in f.columns}
    known |= {k.component_id for k in c.components} | {r.roof_id for r in c.roofs}
    known |= {e.element_id for e in c.elements}
    origins = {o.value for o in OriginType}
    for m in ctx.model.components:
        if not m.origin_type or m.origin_type not in origins:
            out.append(fail("ORIGIN_MISSING", f"{m.component_id} does not say where it came from.", [m.component_id]))
        elif _proposed_only(m.component_type) and m.origin_type != "PROPOSED":
            out.append(fail("ORIGIN_WRONG", f"{m.component_id} is a design addition but is marked {m.origin_type}.",
                            [m.component_id]))  # fmt: skip
        if not m.source_id or m.source_id not in known:
            out.append(fail("SOURCE_MISSING", f"{m.component_id} does not link to the plan or the design.",
                            [m.component_id]))  # fmt: skip
        if not m.material_id or c.material(m.material_id) is None:
            out.append(fail("MATERIAL_UNKNOWN", f"{m.component_id} has no defined material.", [m.component_id]))
    return result("PROVENANCE", out, max(1, len(ctx.model.components)))


def assumptions_in_concept(ctx: Context) -> CheckResult:
    """Open critical assumptions are listed for the user; a rejected one fails the design."""
    out: list[Finding] = []
    for a in ctx.concept.assumptions:
        if a.approval_status is ApprovalStatus.REJECTED:
            out.append(fail("ASSUMPTION_REJECTED", f"Rejected by the user: {a.statement}", [a.assumption_id]))
        elif a.critical and a.approval_status is not ApprovalStatus.APPROVED:
            out.append(note("ASSUMPTION_OPEN", f"Needs your approval: {a.statement}", [a.assumption_id]))
    if any(r.overhang or r.pitch_degrees or r.parapet_height for r in ctx.concept.roofs) and not any(
        "ROOF" in a.assumption_id for a in ctx.concept.assumptions
    ):
        out.append(fail("ASSUMPTION_HIDDEN", "The roof is proposed, but the design does not list it as an assumption."))
    return result("ASSUMPTIONS", out, max(1, len(ctx.concept.assumptions)))


def assumptions_in_model(ctx: Context) -> CheckResult:
    """By the time a model exists, every critical assumption must have been approved."""
    out: list[Finding] = []
    for a in ctx.concept.assumptions:
        if a.approval_status is ApprovalStatus.REJECTED or (
            a.critical and a.approval_status is not ApprovalStatus.APPROVED
        ):
            out.append(fail("ASSUMPTION_NOT_APPROVED", f"Not approved: {a.statement}", [a.assumption_id]))
    return result("ASSUMPTIONS", out, max(1, len(ctx.concept.assumptions)))

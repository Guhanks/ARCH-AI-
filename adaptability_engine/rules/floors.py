"""Mandatory check 4: floor count, levels and heights match confirmed values."""

from __future__ import annotations

from adaptability_engine.context import Context
from adaptability_engine.rules import elements
from adaptability_engine.rules.base import fail, insufficient, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import ComponentType as C
from shared.enums import Severity


def check_concept(ctx: Context) -> CheckResult:
    if not ctx.heights_known:
        return insufficient("LEVELS", "HEIGHTS_UNKNOWN", "Floor levels, floor heights and slab thickness are needed.",
                            [f.floor_id for f in ctx.uabm.floors if f.floor_id not in ctx.spans])  # fmt: skip
    open_issues = [i for i in ctx.uabm.issues if i.needs_user and i.severity in (Severity.ERROR, Severity.CRITICAL)]
    if open_issues:
        return insufficient("LEVELS", open_issues[0].code, open_issues[0].message, open_issues[0].element_ids)
    out: list[Finding] = []
    floors = {f.floor_id: f for f in ctx.uabm.floors}
    for m in ctx.concept.massing:
        if m.floor_id not in floors:
            out.append(fail("FLOOR_INVENTED", f"The design adds a floor ({m.floor_id}) that has no plan.",
                            [m.massing_id], critical=True))  # fmt: skip
            continue
        base, top = ctx.spans[m.floor_id]
        name = floors[m.floor_id].name
        for label, want, got in (("floor level", base, m.base_elevation), ("top", top, m.top_elevation)):
            if abs(want - got) > ctx.tol.level:
                out.append(fail("LEVEL_CHANGED", f"The {label} of {name} changed.", [m.floor_id], round(want, 4),
                                round(got, 4), ctx.tol.level, critical=True))  # fmt: skip
    slab = ctx.uabm.vertical.slab_thickness.value
    if ctx.concept.slab_thickness is None or abs(ctx.concept.slab_thickness - slab) > ctx.tol.level:
        out.append(fail("SLAB_CHANGED", "The slab thickness differs from the confirmed value.", [], slab,
                        ctx.concept.slab_thickness, ctx.tol.level))  # fmt: skip
    out += elements.within_reason(ctx)
    return result("LEVELS", out, max(1, len(floors)))


def check_model(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    slabs = [c for c in ctx.model.components if c.component_type == C.SLAB]
    slab = ctx.uabm.vertical.slab_thickness.value
    for floor in ctx.uabm.floors:
        base, top = ctx.spans[floor.floor_id]
        own = [c for c in slabs if c.source_id == floor.floor_id]
        if not own:
            out.append(fail("FLOOR_MISSING", f"{floor.name} has no floor slab.", [floor.floor_id], critical=True))
        for c in own:
            if abs(c.bounds_max[2] - base) > ctx.tol.level or abs(c.bounds_min[2] - (base - slab)) > ctx.tol.level:
                out.append(fail("LEVEL_CHANGED", f"The slab of {floor.name} is at the wrong level.",
                                [c.component_id], round(base, 4), round(c.bounds_max[2], 4), ctx.tol.level,
                                critical=True))  # fmt: skip
        ids = {w.wall_id for w in floor.walls}
        for c in ctx.model.components:
            if c.component_type == C.WALL and c.source_id in ids and (
                c.bounds_min[2] < base - ctx.tol.level or abs(c.bounds_max[2] - (top - slab)) > ctx.tol.level
            ):
                out.append(fail("WALL_HEIGHT_CHANGED", f"A wall of {floor.name} has the wrong height.",
                                [c.component_id], round(top - slab, 4), round(c.bounds_max[2], 4), ctx.tol.level,
                                critical=True))  # fmt: skip
    highest = max(t for _, t in ctx.spans.values())
    for c in ctx.model.components:
        if c.component_type in (C.WALL, C.SLAB, C.WINDOW, C.DOOR, C.COLUMN) and c.bounds_max[2] > highest + ctx.tol.level:
            if not (c.source_id or "").startswith("ROOF"):
                out.append(fail("FLOOR_INVENTED", f"{c.component_id} rises above the top floor.", [c.component_id],
                                round(highest, 4), round(c.bounds_max[2], 4), ctx.tol.level, critical=True))  # fmt: skip
    return result("LEVELS", out, len(ctx.uabm.floors))

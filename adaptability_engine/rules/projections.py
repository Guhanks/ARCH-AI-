"""Mandatory check 7: no collisions, broken solids or unexplained overlaps."""

from __future__ import annotations

from shapely.ops import unary_union

from adaptability_engine.context import Context
from adaptability_engine.rules import elements
from adaptability_engine.rules.base import fail, note, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import ComponentType as C
from shared.plan_geometry import strip_on_path, to_shapely

#: These pairs are meant to meet: a railing stands on its balcony, a canopy may join a portal.
MAY_TOUCH = {frozenset({C.BALCONY, C.RAILING})}
SMALL = 0.01  # square metres in plan; the builder trims overlaps this small at corners
MAX_UNSUPPORTED = 1.5  # metres a proposed element may project before review is demanded
MAX_CANTILEVER = 3.0  # beyond this it must stand on columns that the plan shows


def check_concept(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    facades = {f.facade_id: f for f in ctx.uabm.facades}
    seen: dict[str, int] = {}
    boxes = []
    for k in ctx.concept.components:
        seen[k.component_id] = seen.get(k.component_id, 0) + 1
        f = facades.get(k.facade_id)
        if f is None:
            continue
        u0, u1 = max(0.0, k.u_start), min(f.length, k.u_end)
        if u1 - u0 <= 0.001:
            out.append(fail("ELEMENT_INVALID", f"{k.component_id} lies outside its wall.", [k.component_id]))
            continue
        plan = strip_on_path(f.path, u0, u1, k.offset, k.offset + k.projection)
        if not plan.is_valid or plan.area < 1e-5:
            out.append(fail("ELEMENT_INVALID", f"{k.component_id} has no valid shape.", [k.component_id]))
            continue
        boxes.append((k, plan))
        body = [
            ctx.footprints[fid] for fid, (b, t) in ctx.solid_spans.items() if b < k.z_top - 0.01 and t > k.z_bottom + 0.01
        ]
        if body:
            inside = unary_union(body).intersection(plan).area
            if inside > max(SMALL, 0.05 * plan.area):
                out.append(fail("ELEMENT_IN_BUILDING", f"{k.component_id} runs into another part of the building.",
                                [k.component_id], 0.0, round(inside, 3)))  # fmt: skip
        if k.projection > MAX_CANTILEVER and k.component_type is not C.STEPS and not _on_columns(ctx, f, plan):
            out.append(fail("PROJECTION_UNSUPPORTED", f"{k.component_id} projects {k.projection:.2f} m with no drawn column "
                            "to carry it.", [k.component_id], MAX_CANTILEVER, round(k.projection, 3)))  # fmt: skip
        if k.projection > MAX_UNSUPPORTED and k.component_type is not C.STEPS:
            out.append(note("PROJECTION_NEEDS_REVIEW", f"{k.component_id} projects {k.projection:.2f} m. A structural "
                            "engineer must review it.", [k.component_id]))  # fmt: skip
    for e in ctx.concept.elements:
        seen[e.element_id] = seen.get(e.element_id, 0) + 1
    out += elements.outside_the_house(ctx)
    for cid, n in seen.items():
        if n > 1:
            out.append(fail("DUPLICATE_ID", f"{cid} is used {n} times.", [cid]))
    for i, (a, pa) in enumerate(boxes):
        for b, pb in boxes[i + 1 :]:
            if frozenset({a.component_type, b.component_type}) in MAY_TOUCH:
                continue
            if min(a.z_top, b.z_top) - max(a.z_bottom, b.z_bottom) <= 0.001 or not pa.intersects(pb):
                continue
            shared = pa.intersection(pb).area
            if shared > SMALL:
                out.append(fail("ELEMENTS_COLLIDE", f"{a.component_id} and {b.component_id} overlap.",
                                [a.component_id, b.component_id], 0.0, round(shared, 4), SMALL))  # fmt: skip
    return result("COLLISIONS", out, max(1, len(boxes) + len(ctx.concept.elements)))


def _on_columns(ctx: Context, facade, plan) -> bool:
    """Whether a column from the plan stands under the outer part of an element, or right beside it."""
    columns = [to_shapely(c.boundary) for fl in ctx.uabm.floors if fl.floor_id == facade.floor_id for c in fl.columns]
    house = ctx.footprints[facade.floor_id]
    return any(c.distance(plan) < 0.05 and c.distance(house) > 0.3 for c in columns)


def check_model(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    ids = set()
    for c in ctx.model.components:
        if c.component_id in ids:
            out.append(fail("DUPLICATE_ID", f"{c.component_id} appears twice in the model.", [c.component_id]))
        ids.add(c.component_id)
        if not c.watertight:
            out.append(fail("SOLID_OPEN", f"{c.component_id} is not a closed solid.", [c.component_id]))
        elif not c.winding_consistent or c.volume <= 0:
            out.append(fail("SOLID_INVERTED", f"{c.component_id} has faces pointing the wrong way.", [c.component_id]))
    worst = 0.0
    for a, b, volume in ctx.model.overlaps():
        worst = max(worst, volume)
        out.append(fail("SOLIDS_OVERLAP", f"{a} and {b} share {volume * 1000:.1f} litres of space.", [a, b], 0.0,
                        round(volume, 6), ctx.tol.overlap))  # fmt: skip
    return result("COLLISIONS", out, max(1, len(ctx.model.components)),
                  {"components": len(ctx.model.components), "worst_overlap_m3": round(worst, 6)})  # fmt: skip


__all__ = ["check_concept", "check_model"]

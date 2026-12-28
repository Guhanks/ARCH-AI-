"""Mandatory check 6: roofs cover the building, no more and no less."""

from __future__ import annotations

from shapely.ops import unary_union

from adaptability_engine.context import Context
from adaptability_engine.geometry_checks import exposed_roof
from adaptability_engine.rules.base import fail, insufficient, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import ComponentType as C
from shared.enums import RoofType
from shared.plan_geometry import union_of

SLIVER = 0.35  # strips narrower than this between floors need no roof


def _core(geom):
    return geom.buffer(-SLIVER / 2).buffer(SLIVER / 2, join_style="mitre")


def check_concept(ctx: Context) -> CheckResult:
    if not ctx.heights_known:
        return insufficient("ROOF", "HEIGHTS_UNKNOWN", "Floor heights are needed to place a roof.")
    out: list[Finding] = []
    slab = ctx.uabm.vertical.slab_thickness.value
    floors = {f.floor_id: f for f in ctx.uabm.floors}
    for r in ctx.concept.roofs:
        if r.floor_id not in floors:
            out.append(fail("ROOF_UNKNOWN_FLOOR", f"{r.roof_id} covers a floor that does not exist.", [r.roof_id]))
    for floor in ctx.uabm.floors:
        base, top = ctx.spans[floor.floor_id]
        need = exposed_roof(ctx, floor)
        roofs = [r for r in ctx.concept.roofs if r.floor_id == floor.floor_id]
        have = unary_union([union_of(r.outline) for r in roofs]) if roofs else need.buffer(-1e9)
        bare = _core(need).difference(have.buffer(ctx.tol.boundary)).area
        if bare > 0.02 * need.area + 0.05:
            out.append(fail("ROOF_INCOMPLETE", f"{bare:.1f} m² of {floor.name} has no roof.", [floor.floor_id], 0.0,
                            round(bare, 3)))  # fmt: skip
        extra = have.difference(need.buffer(ctx.tol.boundary)).area
        if extra > 0.02 * need.area + 0.05:
            out.append(fail("ROOF_OUTSIDE_FOOTPRINT", f"The roof over {floor.name} reaches {extra:.1f} m² beyond it.",
                            [r.roof_id for r in roofs], 0.0, round(extra, 3)))  # fmt: skip
        for r in roofs:
            if abs(r.base_elevation - (top - slab)) > ctx.tol.level:
                out.append(fail("ROOF_LEVEL", f"{r.roof_id} is not at the top of {floor.name}.", [r.roof_id],
                                round(top - slab, 4), r.base_elevation, ctx.tol.level))  # fmt: skip
            if r.roof_type is not RoofType.FLAT and not r.pitch_degrees:
                out.append(fail("ROOF_PITCH_MISSING", f"{r.roof_id} is pitched but has no slope.", [r.roof_id]))
            if r.overhang:
                reach = union_of(r.outline).buffer(r.overhang, join_style="mitre")
                for other, (_, other_top) in ctx.spans.items():
                    if other != floor.floor_id and other_top > top + 0.05:
                        clash = reach.intersection(ctx.footprints[other]).area
                        if clash > 0.02:
                            out.append(fail("ROOF_HITS_BUILDING", f"The eaves of {r.roof_id} cut into a taller part.",
                                            [r.roof_id, other], 0.0, round(clash, 3)))  # fmt: skip
    return result("ROOF", out, max(1, len(ctx.concept.roofs)))


def check_model(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    slab = ctx.uabm.vertical.slab_thickness.value
    overhang = max([r.overhang for r in ctx.concept.roofs], default=0.0)
    uncovered = 0.0
    for floor in ctx.uabm.floors:
        base, top = ctx.spans[floor.floor_id]
        need = exposed_roof(ctx, floor)
        have = ctx.model.section(top - slab / 2, [C.ROOF, C.SLAB])
        bare = _core(need).difference(have.buffer(ctx.tol.boundary)).area
        uncovered = max(uncovered, bare)
        if bare > 0.02 * need.area + 0.05:
            out.append(fail("ROOF_INCOMPLETE", f"{bare:.1f} m² of {floor.name} is open to the sky.",
                            [floor.floor_id], 0.0, round(bare, 3)))  # fmt: skip
        near = need.buffer(overhang + 0.05, join_style="mitre")
        every = unary_union([*ctx.footprints.values(), near])
        extra = have.difference(every.buffer(ctx.tol.boundary)).area
        if extra > 0.05:
            out.append(fail("ROOF_OUTSIDE_FOOTPRINT", f"The roof over {floor.name} reaches {extra:.1f} m² beyond it.",
                            [floor.floor_id], 0.0, round(extra, 3)))  # fmt: skip
    return result("ROOF", out, len(ctx.uabm.floors), {"uncovered_m2": round(uncovered, 3)})

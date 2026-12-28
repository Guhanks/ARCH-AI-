"""Mandatory check 3: the outline on every floor matches the approved plan."""

from __future__ import annotations

from shapely.geometry import Polygon
from shapely.ops import unary_union

from adaptability_engine.context import Context
from adaptability_engine.geometry_checks import deviation, on_path, part_of
from adaptability_engine.rules.base import fail, insufficient, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import ComponentType as C
from shared.plan_geometry import polygons, union_of, wall_line


def check_concept(ctx: Context) -> CheckResult:
    empty = [f.floor_id for f in ctx.uabm.floors if ctx.footprints[f.floor_id].is_empty]
    if empty or not ctx.uabm.floors:
        return insufficient("FOOTPRINT", "FOOTPRINT_UNKNOWN", "The plan has no closed outline to compare with.", empty)
    out: list[Finding] = []
    worst = {"area_ratio": 0.0, "boundary_m": 0.0}
    for floor in ctx.uabm.floors:
        mass = [m for m in ctx.concept.massing if m.floor_id == floor.floor_id]
        if not mass:
            out.append(fail("FLOOR_MASS_MISSING", f"{floor.name} has no volume in the design.", [floor.floor_id],
                            critical=True))  # fmt: skip
            continue
        out += _compare(ctx, floor, unary_union([union_of(m.footprint) for m in mass]), worst)
    return result("FOOTPRINT", out, len(ctx.uabm.floors), worst)


def check_model(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    worst = {"area_ratio": 0.0, "boundary_m": 0.0}
    slab = ctx.uabm.vertical.slab_thickness.value
    for floor in ctx.uabm.floors:
        base, top = ctx.spans[floor.floor_id]
        # Walls cut at several heights, with the plan's own openings closed so the ring is whole.
        # Whether those openings are right is the OPENINGS check's business, not this one's.
        ceiling = top - slab
        heights = [base + 0.05, base + 0.5 * (ceiling - base), ceiling - 0.05]
        walls = {w.wall_id: w for w in floor.walls}
        closed = [
            part_of(wall_line(walls[o.wall_id]), *on_path(wall_line(walls[o.wall_id]).coords, o.center, o.width + 0.02))
            .buffer(walls[o.wall_id].thickness / 2, cap_style="flat")
            for o in floor.openings
        ]
        cut = unary_union([*(ctx.model.section(z, [C.WALL]) for z in heights), *closed])
        own = cut.intersection(ctx.footprints[floor.floor_id].buffer(1.0))
        filled = unary_union([Polygon(p.exterior) for p in polygons(own, 0.01)])
        voids = [p for p in polygons(filled.difference(own), 0.5) if _is_void(p, floor)]
        solid = filled.difference(unary_union(voids)) if voids else filled
        others = [f for f, (b, t) in ctx.spans.items() if f != floor.floor_id and b < heights[-1] and t > heights[0]]
        if others:  # split levels: ignore the neighbour's walls
            solid = solid.difference(
                unary_union([ctx.footprints[o] for o in others]).difference(ctx.footprints[floor.floor_id])
            )
        out += _compare(ctx, floor, solid, worst)
    return result("FOOTPRINT", out, len(ctx.uabm.floors), worst)


def _is_void(poly, floor) -> bool:
    return any(
        poly.intersection(Polygon(h)).area > 0.5 * poly.area for p in floor.footprint for h in p.holes
    )


def _compare(ctx: Context, floor, actual, worst) -> list[Finding]:
    want = ctx.footprints[floor.floor_id]
    d = deviation(actual, want)
    worst["area_ratio"] = max(worst["area_ratio"], round(d.area_ratio, 5))
    worst["boundary_m"] = max(worst["boundary_m"], round(min(d.boundary, 1e3), 4))
    out = []
    if d.area_ratio > ctx.tol.area_ratio:
        out.append(fail("FOOTPRINT_AREA_CHANGED", f"The outline of {floor.name} differs from the plan by "
                        f"{d.area_ratio:.1%}.", [floor.floor_id], 0.0, round(d.area_ratio, 5), ctx.tol.area_ratio,
                        critical=True))  # fmt: skip
    if d.boundary > ctx.tol.boundary:
        out.append(fail("FOOTPRINT_EDGE_MOVED", f"An edge of {floor.name} is {min(d.boundary, 999):.3f} m from the plan.",
                        [floor.floor_id], 0.0, round(min(d.boundary, 1e3), 4), ctx.tol.boundary, critical=True))  # fmt: skip
    return out

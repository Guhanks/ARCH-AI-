"""Mandatory check 5: courtyards, atria and double-height spaces are preserved."""

from __future__ import annotations

from shapely.ops import unary_union

from adaptability_engine.context import Context
from adaptability_engine.rules import elements
from adaptability_engine.rules.base import fail, insufficient, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import ComponentType as C
from shared.plan_geometry import to_shapely, union_of


def _open_areas(ctx: Context, floor) -> list[tuple[str, object]]:
    """Open-to-sky voids plus every hole in the approved outline."""
    areas = [(v.void_id, to_shapely(v.boundary)) for v in floor.voids if v.open_to_sky]
    known = unary_union([a for _, a in areas]) if areas else None
    for p in floor.footprint:
        for i, hole in enumerate(p.holes):
            poly = to_shapely(type(p)(exterior=hole))
            if known is None or poly.intersection(known).area < 0.5 * poly.area:
                areas.append((f"{floor.floor_id}-HOLE-{i + 1}", poly))
    return areas


def check_concept(ctx: Context) -> CheckResult:
    if not ctx.uabm.floors:
        return insufficient("VOIDS", "FOOTPRINT_UNKNOWN", "There is no plan to check.")
    out: list[Finding] = []
    total = 0
    for floor in ctx.uabm.floors:
        mass = [union_of(m.footprint) for m in ctx.concept.massing if m.floor_id == floor.floor_id]
        roofs = [union_of(r.outline) for r in ctx.concept.roofs]
        for void_id, area in _open_areas(ctx, floor):
            total += 1
            for what, cover in (("volume", mass), ("roof", roofs)):
                hit = unary_union(cover).intersection(area).area if cover else 0.0
                if hit > max(0.05, ctx.tol.area_ratio * area.area * 4):
                    out.append(fail("VOID_COVERED", f"The design's {what} covers {hit:.1f} m² of an open space.",
                                    [void_id, floor.floor_id], 0.0, round(hit, 3), critical=True))  # fmt: skip
    out += elements.voids_open(ctx)
    return result("VOIDS", out, max(total, 1), {"open_spaces": total})


def check_model(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    total = 0
    slab = ctx.uabm.vertical.slab_thickness.value
    for floor in ctx.uabm.floors:
        base, top = ctx.spans[floor.floor_id]
        for void_id, area in _open_areas(ctx, floor):
            total += 1
            # Above every opening's sill the only things allowed inside are shallow facade additions.
            heights = {base - slab / 2, base + 0.05, top - slab / 2, top - slab - 0.05}
            hit = max(
                ctx.model.section(z, [C.SLAB, C.ROOF, C.WALL, C.PLINTH]).intersection(area).area for z in heights
            )
            if hit > max(0.05, ctx.tol.area_ratio * area.area * 4):
                out.append(fail("VOID_COVERED", f"The model fills {hit:.1f} m² of an open space.",
                                [void_id, floor.floor_id], 0.0, round(hit, 3), critical=True))  # fmt: skip
        for v in floor.voids:
            if v.open_to_sky or floor.level_index == min(f.level_index for f in ctx.uabm.floors):
                continue
            total += 1
            area = to_shapely(v.boundary)
            hit = ctx.model.section(base - slab / 2, [C.SLAB]).intersection(area).area
            if hit > max(0.05, 0.02 * area.area):
                out.append(fail("VOID_FLOORED", f"A slab covers {hit:.1f} m² of a double-height space.",
                                [v.void_id], 0.0, round(hit, 3), critical=True))  # fmt: skip
    return result("VOIDS", out, max(total, 1), {"open_spaces": total})

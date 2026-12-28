"""Mandatory check 1: every source opening survives, in place and uncovered."""

from __future__ import annotations

import math
from collections import Counter

from adaptability_engine.context import Context
from adaptability_engine.geometry_checks import gap_along, on_path
from adaptability_engine.rules.base import fail, insufficient, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import ComponentType as C
from shared.enums import OpeningType
from shared.plan_geometry import strip_on_path, wall_line

#: Additions that may pass in front of an opening because they stand clear of it.
CLEAR_DISTANCE = 0.60
COVER_LIMIT = 0.02  # share of an opening that may be overlapped


def check_concept(ctx: Context) -> CheckResult:
    if not ctx.heights_known:
        return insufficient("OPENINGS", "HEIGHTS_UNKNOWN", "Floor heights are needed to check openings.")
    source = {o.opening_id: (o, f) for f in ctx.uabm.floors for o in f.openings}
    unknown = [i for i, (o, _) in source.items() if not (o.sill_height.usable and o.head_height.usable)]
    if unknown:
        return insufficient("OPENINGS", "OPENING_HEIGHTS_UNKNOWN",
                            f"{len(unknown)} opening(s) have no confirmed sill or head height.", unknown)  # fmt: skip
    out: list[Finding] = []
    counts = Counter(m.source_opening_id for m in ctx.concept.opening_mappings)
    for oid, n in counts.items():
        if oid not in source:
            out.append(fail("OPENING_INVENTED", f"{oid} is not in the drawing.", [oid], critical=True))
        elif n > 1:
            out.append(fail("OPENING_DUPLICATED", f"{oid} is mapped {n} times.", [oid], 1, n))
    mapped = {m.source_opening_id: m for m in ctx.concept.opening_mappings}
    for oid, (o, floor) in source.items():
        m = mapped.get(oid)
        name = o.tag or oid
        if m is None:
            out.append(fail("OPENING_MISSING", f"{name} is in the drawing but not in the design.", [oid], critical=True))
            continue
        if m.exception_approved_by:
            continue
        base, _ = ctx.spans[floor.floor_id]
        if m.wall_id != o.wall_id:
            out.append(fail("OPENING_WRONG_WALL", f"{name} moved to another wall.", [oid], o.wall_id, m.wall_id,
                            critical=True))  # fmt: skip
        if m.opening_type is not o.opening_type:
            out.append(fail("OPENING_TYPE_CHANGED", f"{name} changed type.", [oid], o.opening_type, m.opening_type,
                            critical=True))  # fmt: skip
        moved = math.dist(m.center, o.center)
        if moved > ctx.tol.position:
            out.append(fail("OPENING_MOVED", f"{name} moved {moved:.3f} m.", [oid], 0.0, round(moved, 4),
                            ctx.tol.position, critical=True))  # fmt: skip
        for label, want, got in (
            ("width", o.width, m.width),
            ("sill", base + o.sill_height.value, m.sill_elevation),
            ("head", base + o.head_height.value, m.head_elevation),
        ):
            if abs(want - got) > ctx.tol.size:
                out.append(fail(f"OPENING_{label.upper()}_CHANGED", f"The {label} of {name} changed.", [oid],
                                round(want, 4), round(got, 4), ctx.tol.size, critical=True))  # fmt: skip
    out += _covered_in_concept(ctx, source)
    return result("OPENINGS", out, len(source))


def _covered_in_concept(ctx: Context, source) -> list[Finding]:
    out = []
    facades = {f.facade_id: f for f in ctx.uabm.facades}
    for k in ctx.concept.components:
        facade = facades.get(k.facade_id)
        if facade is None or k.offset >= CLEAR_DISTANCE:
            continue
        if k.component_type is C.RAILING and k.projection >= CLEAR_DISTANCE:
            continue
        for oid in facade.opening_ids:
            if k.component_type is C.PORTAL and k.host_opening_id == oid:
                continue  # built as a frame around its opening; the model gate measures it
            o, floor = source[oid]
            base, _ = ctx.spans[floor.floor_id]
            u0, u1 = on_path(facade.path, o.center, o.width)
            z0, z1 = base + o.sill_height.value, base + o.head_height.value
            across = min(k.u_end, u1) - max(k.u_start, u0)
            up = min(k.z_top, z1) - max(k.z_bottom, z0)
            if across > 0 and up > 0 and across * up > COVER_LIMIT * (u1 - u0) * (z1 - z0):
                share = across * up / ((u1 - u0) * (z1 - z0))
                out.append(fail("OPENING_COVERED", f"{k.component_id} covers {share:.0%} of {o.tag or oid}.",
                                [oid, k.component_id], 0.0, round(share, 3), COVER_LIMIT))  # fmt: skip
    return out


def check_model(ctx: Context) -> CheckResult:
    """Measure each hole in the finished walls instead of trusting the build list."""
    out: list[Finding] = []
    model, tol = ctx.model, ctx.tol
    walls = ctx.uabm.walls()
    filled = {}
    for c in model.components:
        if c.component_type in (C.WINDOW, C.DOOR):
            filled.setdefault(c.source_id, []).append(c)
    known = ctx.uabm.openings()
    excepted = {m.source_opening_id for m in ctx.concept.opening_mappings if m.exception_approved_by}
    for oid in filled:
        if oid not in known:
            out.append(fail("OPENING_INVENTED", f"The model has an opening ({oid}) that is not in the drawing.",
                            [str(oid)], critical=True))  # fmt: skip
    worst_position = worst_width = 0.0
    checked = 0
    for floor in ctx.uabm.floors:
        base, top = ctx.spans[floor.floor_id]
        ceiling = top - ctx.uabm.vertical.slab_thickness.value
        for o in floor.openings:
            if o.opening_id in excepted:
                continue
            checked += 1
            name = o.tag or o.opening_id
            wall = walls[o.wall_id]
            line = wall_line(wall)
            z0, z1 = base + o.sill_height.value, base + o.head_height.value
            want = on_path(line.coords, o.center, o.width)
            solid = model.section((z0 + z1) / 2, [C.WALL])
            gap = gap_along(line, solid, sum(want) / 2)
            if gap is None:
                out.append(fail("OPENING_MISSING", f"{name} is not cut through its wall.", [o.opening_id], critical=True))
                continue
            shift = abs(sum(gap) - sum(want)) / 2
            width = gap[1] - gap[0]
            worst_position = max(worst_position, shift)
            worst_width = max(worst_width, abs(width - o.width))
            if shift > tol.position:
                out.append(fail("OPENING_MOVED", f"{name} is {shift:.3f} m from its place in the plan.",
                                [o.opening_id], 0.0, round(shift, 4), tol.position, critical=True))  # fmt: skip
            if abs(width - o.width) > tol.size:
                out.append(fail("OPENING_WIDTH_CHANGED", f"{name} measures {width:.3f} m wide.", [o.opening_id],
                                round(o.width, 4), round(width, 4), tol.size, critical=True))  # fmt: skip
            out += _heights(ctx, o, line, sum(want) / 2, z0, z1, base, ceiling)
            if o.opening_type is not OpeningType.OPENING and o.opening_id not in filled:
                out.append(fail("OPENING_NOT_FILLED", f"{name} has a hole but no door or window in it.",
                                [o.opening_id]))  # fmt: skip
    out += _covered_in_model(ctx)
    return result("OPENINGS", out, checked,
                  {"worst_position_m": round(worst_position, 4), "worst_width_m": round(worst_width, 4)})  # fmt: skip


def _heights(ctx, o, line, at, z0, z1, base, ceiling) -> list[Finding]:
    """Probe just inside and outside the sill and head."""
    t = ctx.tol.size
    middle = line.interpolate(at)

    def solid(z: float) -> bool:
        return ctx.model.section(z, [C.WALL]).covers(middle)

    out = []
    if solid(z0 + t) or (z0 - t > base + 0.001 and not solid(z0 - t)):
        out.append(fail("OPENING_SILL_CHANGED", f"The sill of {o.tag or o.opening_id} is not at {z0:.2f} m.",
                        [o.opening_id], round(z0, 4), None, t, critical=True))  # fmt: skip
    if solid(z1 - t) or (z1 + t < ceiling - 0.001 and not solid(z1 + t)):
        out.append(fail("OPENING_HEAD_CHANGED", f"The head of {o.tag or o.opening_id} is not at {z1:.2f} m.",
                        [o.opening_id], round(z1, 4), None, t, critical=True))  # fmt: skip
    return out


def _covered_in_model(ctx: Context) -> list[Finding]:
    out = []
    openings = ctx.uabm.openings()
    floor_of = {o.opening_id: f for f in ctx.uabm.floors for o in f.openings}
    blocking = [C.CLADDING, C.SCREEN, C.FIN, C.PORTAL, C.BAND, C.SUNSHADE, C.CANOPY, C.PARAPET, C.ROOF, C.SLAB, C.BALCONY]
    for facade in ctx.uabm.facades:
        for oid in facade.opening_ids:
            o = openings[oid]
            base, _ = ctx.spans[floor_of[oid].floor_id]
            z0, z1 = base + o.sill_height.value, base + o.head_height.value
            u0, u1 = on_path(facade.path, o.center, o.width)
            front = strip_on_path(facade.path, u0 + 0.01, u1 - 0.01, 0.005, 0.30)
            for share in (0.15, 0.5, 0.85):
                hit = ctx.model.section(z0 + share * (z1 - z0), blocking).intersection(front).area / front.area
                if hit > COVER_LIMIT:
                    out.append(fail("OPENING_COVERED", f"Something covers {hit:.0%} of {o.tag or oid}.", [oid], 0.0,
                                    round(hit, 3), COVER_LIMIT))  # fmt: skip
                    break
    return out

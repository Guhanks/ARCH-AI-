"""Mandatory check 8: front, sides and north agree with the confirmed record."""

from __future__ import annotations

import math

from adaptability_engine.context import Context
from adaptability_engine.rules.base import fail, insufficient, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import ComponentType as C
from shared.enums import FacadeSide, OrientationStatus
from shared.plan_geometry import angle_difference, project

FACING = 60.0  # a facade within this angle of the front direction can be the front


def _compare(ctx: Context, north, front, subject: str) -> list[Finding]:
    record = ctx.uabm.orientation
    out = []
    if record.north_known:
        if north is None:
            out.append(fail("NORTH_LOST", f"The {subject} does not record north.", [], record.north_angle, None))
        elif angle_difference(north, record.north_angle) > ctx.tol.angle:
            out.append(fail("NORTH_CHANGED", f"North in the {subject} differs from the confirmed direction.", [],
                            record.north_angle, north, ctx.tol.angle, critical=True))  # fmt: skip
    elif north is not None:
        out.append(fail("NORTH_INVENTED", f"The {subject} states a north direction nobody confirmed.", [], None, north,
                        critical=True))  # fmt: skip
    if front is None or angle_difference(front, record.front_direction) > ctx.tol.angle:
        out.append(fail("FRONT_CHANGED", f"The front of the {subject} differs from the confirmed front.", [],
                        record.front_direction, front, ctx.tol.angle, critical=True))  # fmt: skip
    return out


def _missing(ctx: Context) -> CheckResult | None:
    record = ctx.uabm.orientation
    if record.status is OrientationStatus.CONFLICTED:
        return insufficient("ORIENTATION", "ORIENTATION_CONFLICTED", "The drawings disagree about direction.")
    if not record.front_known:
        return insufficient("ORIENTATION", "FRONT_UNKNOWN", "Nobody has confirmed which side is the front.")
    return None


def check_concept(ctx: Context) -> CheckResult:
    missing = _missing(ctx)
    if missing:
        return missing
    out = _compare(ctx, ctx.concept.north_angle, ctx.concept.front_direction, "design")
    out += _sides(ctx)
    return result("ORIENTATION", out, 3)


def _sides(ctx: Context) -> list[Finding]:
    """The label on each facade must agree with the direction its wall really faces."""
    front = ctx.uabm.orientation.front_direction
    wrong = []
    for f in ctx.uabm.facades:
        if f.is_courtyard or f.side is None:
            continue
        turn = angle_difference(f.outward_angle, front)
        if (f.side is FacadeSide.FRONT and turn > FACING) or (f.side is FacadeSide.REAR and turn < 180 - FACING):
            wrong.append(f.facade_id)
    if wrong:
        return [fail("SIDE_MISLABELLED", "Some facades are labelled with the wrong side.", wrong, critical=True)]
    return []


def check_model(ctx: Context) -> CheckResult:
    missing = _missing(ctx)
    if missing:
        return missing
    out = _compare(ctx, ctx.model.north_angle, ctx.model.front_direction, "model")
    out += _sides(ctx)
    # A mirrored or rotated export would put doors on the wrong side even if labels survive.
    walls_facing = 0
    openings = ctx.uabm.openings()
    placed: dict[str, list] = {}
    for c in ctx.model.components:
        if c.component_type in (C.DOOR, C.WINDOW):
            placed.setdefault(c.source_id, []).append(c)
    for f in ctx.uabm.facades:
        for oid in f.opening_ids:
            units = placed.get(oid)
            if not units:
                continue
            walls_facing += 1
            middle = tuple((min(c.bounds_min[i] for c in units) + max(c.bounds_max[i] for c in units)) / 2 for i in (0, 1))
            off = math.dist(middle, openings[oid].center)
            if off > 0.35:
                out.append(fail("OPENING_ON_WRONG_SIDE", f"{openings[oid].tag or oid} is {off:.2f} m from its place.",
                                [oid], None, round(off, 3), critical=True))  # fmt: skip
            elif abs(project(f.path, middle) - project(f.path, openings[oid].center)) > 0.05 and not f.is_curved:
                out.append(fail("OPENING_ON_WRONG_SIDE", f"{openings[oid].tag or oid} shifted along its wall.", [oid],
                                critical=True))  # fmt: skip
    return result("ORIENTATION", out, 3, {"openings_located": walls_facing})


__all__ = ["check_concept", "check_model"]

"""Coordinate floors: levels, support and overhangs. Never assumes repeated outlines."""

from __future__ import annotations

import math

from shared.constants import Tolerance
from shared.contracts.building import UABM
from shared.contracts.common import Issue
from shared.enums import Severity
from shared.plan_geometry import union_of


def coordinate(uabm: UABM) -> list[Issue]:
    issues: list[Issue] = []
    floors = uabm.ordered_floors()
    indices = [f.level_index for f in floors]
    missing = sorted(set(range(min(indices), max(indices) + 1)) - set(indices)) if indices else []
    if missing:
        issues.append(
            _issue("MISSING_FLOOR_PLAN", Severity.ERROR, f"No plan was supplied for floor(s) {missing}.", ask=True)
        )
    for lower, upper in zip(floors, floors[1:], strict=False):
        below, above = union_of(lower.footprint), union_of(upper.footprint)
        if below.is_empty or above.is_empty:
            continue
        over = above.difference(below.buffer(0.01))
        share = over.area / above.area
        if share > 0.95:
            issues.append(
                _issue(
                    "SPLIT_LEVEL",
                    Severity.INFO,
                    f"{upper.name} sits beside {lower.name}, not above it (split level).",
                    [upper.floor_id],
                )
            )
        elif share > 0.002:
            depth = _depth(over)
            issues.append(
                _issue(
                    "CANTILEVER",
                    Severity.WARNING,
                    f"{upper.name} projects up to {depth:.2f} m beyond {lower.name}. "
                    "A structural engineer must review this projection.",
                    [upper.floor_id],
                )
            )
    issues += _shared_doorways(uabm)
    issues += check_levels(uabm)
    return issues


def _shared_doorways(uabm: UABM) -> list[Issue]:
    """A doorway between split levels is drawn on both plans but exists once, at the higher floor."""
    out = []
    floors = uabm.ordered_floors()
    for o in uabm.openings().values():
        o.same_as = None
    for i, lower in enumerate(floors):
        for upper in floors[i + 1 :]:
            if not stands_beside(upper, lower):
                continue
            for a in lower.openings:
                for b in upper.openings:
                    if math.dist(a.center, b.center) < 0.10 and abs(a.width - b.width) < 0.05:
                        a.same_as = b.opening_id
                        out.append(
                            _issue(
                                "SHARED_DOORWAY",
                                Severity.INFO,
                                f"{a.tag or a.opening_id} is drawn on both {lower.name} and {upper.name}. It is built "
                                "once, at the higher floor level, and needs steps on the lower side.",
                                [a.opening_id, b.opening_id],
                            )
                        )
    return out


def stands_beside(upper, lower) -> bool:
    """True for split-level floors: next to each other, at most sharing a wall."""
    above, below = union_of(upper.footprint), union_of(lower.footprint)
    return above.intersection(below).area < 0.05 * min(above.area, below.area)


def _depth(geom) -> float:
    """Half-width of the widest overhang, found by shrinking until nothing is left."""
    lo, hi = 0.0, 20.0
    for _ in range(18):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if geom.buffer(-mid).is_empty else (mid, hi)
    return 2 * lo


def missing_vertical(uabm: UABM) -> list[str]:
    """Human-readable list of vertical values still needed to build in 3D."""
    v = uabm.vertical
    need = []
    for f in uabm.ordered_floors():
        level = v.level(f.floor_id)
        if level is None or not level.elevation.usable:
            need.append(f"{f.name}: floor level")
        if level is None or not level.floor_to_floor.usable:
            need.append(f"{f.name}: floor-to-floor height")
    if not v.slab_thickness.usable:
        need.append("Slab thickness")
    if not v.plinth_height.usable:
        need.append("Plinth height")
    on_facade = {o for f in uabm.facades for o in f.opening_ids}
    for f in uabm.ordered_floors():
        lacking = [
            o for o in f.openings if not o.same_as and not (o.sill_height.usable and o.head_height.usable)
        ]
        outer = [o for o in lacking if o.opening_id in on_facade]
        if outer:
            need.append(f"{f.name}: sill and head height of {len(outer)} external opening(s)")
        if len(lacking) > len(outer):
            need.append(f"{f.name}: head height of {len(lacking) - len(outer)} internal opening(s)")
    return need


def check_levels(uabm: UABM) -> list[Issue]:
    issues = []
    floors = uabm.ordered_floors()
    v = uabm.vertical
    for lower, upper in zip(floors, floors[1:], strict=False):
        a, b = v.level(lower.floor_id), v.level(upper.floor_id)
        if not (a and b and a.elevation.usable and b.elevation.usable):
            continue
        rise = b.elevation.value - a.elevation.value
        beside = stands_beside(upper, lower)
        if rise <= 0 and not beside:
            issues.append(
                _issue("LEVELS_REVERSED", Severity.ERROR, f"{upper.name} is not above {lower.name}.", ask=True)
            )
        elif a.floor_to_floor.usable and not beside and abs(rise - a.floor_to_floor.value) > Tolerance.LEVEL:
            issues.append(
                _issue(
                    "LEVELS_INCONSISTENT",
                    Severity.ERROR,
                    f"{lower.name} is {a.floor_to_floor.value:.2f} m floor to floor, but {upper.name} is "
                    f"{rise:.2f} m above it.",
                    ask=True,
                )
            )
    for f in floors:
        level = v.level(f.floor_id)
        if not (level and level.floor_to_floor.usable):
            continue
        slab = v.slab_thickness.value if v.slab_thickness.usable else 0.0
        clear = level.floor_to_floor.value - (slab or 0.0)
        for o in f.openings:
            if o.same_as:
                continue
            if o.head_height.usable and o.head_height.value > clear + Tolerance.LEVEL:
                issues.append(
                    _issue(
                        "HEAD_ABOVE_CEILING",
                        Severity.ERROR,
                        f"{o.tag or o.opening_id} reaches {o.head_height.value:.2f} m, above the clear height "
                        f"of {clear:.2f} m.",
                        [o.opening_id],
                        ask=True,
                    )
                )
            if o.sill_height.usable and o.head_height.usable and o.head_height.value <= o.sill_height.value:
                issues.append(
                    _issue("SILL_ABOVE_HEAD", Severity.ERROR, f"{o.tag or o.opening_id}: the sill is above the head.",
                           [o.opening_id], ask=True)
                )
    return issues


def _issue(code, severity, message, ids=(), ask=False) -> Issue:
    return Issue(code=code, severity=severity, message=message, element_ids=list(ids), needs_user=ask)

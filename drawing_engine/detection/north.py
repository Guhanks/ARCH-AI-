"""Find north arrows. The top of the sheet is never assumed to be north."""

from __future__ import annotations

import math
import re

from drawing_engine.detection.layers import RoleMap, role_from_block
from shared.contracts.common import Evidence
from shared.contracts.drawing import DrawingPrimitives, NorthCandidate
from shared.enums import LayerRole

_N = re.compile(r"^\s*(N|NORTH)\.?\s*$", re.IGNORECASE)


def _centroid(prims: DrawingPrimitives, keep) -> tuple[float, float] | None:
    pts = [p for ln in prims.lines if keep(ln) for p in (ln.p0, ln.p1)]
    circles = [a for a in prims.arcs if keep(a)]
    if circles:  # a compass circle gives the most reliable centre
        big = max(circles, key=lambda a: a.radius)
        return big.center
    if not pts:
        return None
    xs, ys = zip(*pts, strict=True)
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def find_north(prims: DrawingPrimitives, roles: RoleMap) -> list[NorthCandidate]:
    out: list[NorthCandidate] = []
    used: set[str] = set()

    for ins in prims.inserts:
        if role_from_block(ins.name) is not LayerRole.NORTH:
            continue
        used.add(ins.id)
        by_rotation = (ins.rotation + (90 if ins.scale[1] >= 0 else 270)) % 360
        letters = [t for t in prims.texts if t.insert_id == ins.id and _N.match(t.text)]
        centre = _centroid(prims, lambda p, i=ins.id: p.insert_id == i)
        angle, conf, how = by_rotation, 0.6, "block rotation only"
        if letters and centre and math.dist(letters[0].position, centre) > 1e-6:
            by_letter = _direction(centre, letters[0].position)
            if abs((by_letter - by_rotation + 180) % 360 - 180) < 10:
                conf, how = 0.95, "block rotation and position of the letter N agree"
            else:
                angle, conf, how = by_letter, 0.6, "position of the letter N in the block"
        out.append(_candidate(angle, conf, f"North arrow block '{ins.name}': {how}", [ins.id]))

    # Arrows drawn as loose geometry: a letter N beside something on a north layer,
    # or beside a circle.
    for t in prims.texts:
        if not _N.match(t.text) or t.insert_id in used:
            continue
        near = t.height * 12

        def keep(p, t=t, near=near) -> bool:
            if roles.of(p.layer, p.block) not in (LayerRole.NORTH, LayerRole.UNKNOWN):
                return False
            q = p.center if hasattr(p, "center") else p.p0
            return math.dist(q, t.position) < near

        centre = _centroid(prims, keep)
        if centre and math.dist(centre, t.position) > t.height * 0.3:
            on_north = roles.of(t.layer, t.block) is LayerRole.NORTH
            angle, shaft = _along_shaft(prims, keep, _direction(centre, t.position))
            out.append(
                _candidate(
                    angle,
                    0.75 if on_north or shaft else 0.5,
                    "Letter N beside an arrow drawn as separate lines",
                    [t.id],
                )
            )
    return out


def _direction(a, b) -> float:
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360


def _along_shaft(prims: DrawingPrimitives, keep, rough: float) -> tuple[float, bool]:
    """The letter only shows which end is north; the longest line gives the angle."""
    shafts = [ln for ln in prims.lines if keep(ln)]
    for ln in sorted(shafts, key=lambda ln: -math.dist(ln.p0, ln.p1)):
        angle = _direction(ln.p0, ln.p1)
        for a in (angle, (angle + 180) % 360):
            if abs((a - rough + 180) % 360 - 180) < 15:
                return a, True
    return rough, False


def _candidate(angle: float, conf: float, text: str, ids: list[str]) -> NorthCandidate:
    return NorthCandidate(
        angle=round(angle % 360, 2),
        confidence=conf,
        evidence=Evidence(kind="north_arrow", description=text, element_ids=ids),
    )

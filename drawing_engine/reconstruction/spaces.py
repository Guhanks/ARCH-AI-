"""Derive rooms, voids, footprint and wall types from walls.

Runs after detection and again after every user edit, so everything here is a
pure function of the walls, columns and labels.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from drawing_engine.detection.text_rules import COVERED_VOID_RX, VOID_RX, clean, room_type
from shared.contracts.building import FloorPlan, Room, VoidSpace, Wall
from shared.contracts.common import Issue, Provenance
from shared.enums import OriginType, Severity, WallType
from shared.plan_geometry import from_shapely, polygons, simplify, to_shapely, wall_line, wall_region

MIN_ROOM_AREA = 0.4
SLIVER = 0.03


@dataclass
class Label:
    text: str
    position: tuple[float, float]
    source_id: str | None = None


def labels_of(floor: FloorPlan) -> list[Label]:
    """Labels already on a floor, so an edit does not lose them."""
    out = []
    for item in (*floor.rooms, *floor.voids):
        if item.label and item.label_position:
            ids = item.provenance.source_element_ids
            out.append(Label(item.label, item.label_position, ids[0] if ids else None))
    return out


def derive_spaces(floor: FloorPlan, labels: list[Label]) -> list[Issue]:
    """Fill ``rooms``, ``voids``, ``footprint`` and wall types in place."""
    issues: list[Issue] = []
    tag = _floor_tag(floor)
    region = wall_region(floor.walls)
    region = unary_union([region, *(to_shapely(c.boundary) for c in floor.columns)])
    explicit_voids = [v for v in floor.voids if v.provenance.source_element_ids and not v.label]

    rooms: list[Room] = []
    voids: list[VoidSpace] = []
    footprint: list[Polygon] = []
    stray: list[Polygon] = []
    for outer in polygons(region):
        shell = Polygon(outer.exterior)
        spaces = [
            p
            for p in polygons(shell.difference(region.buffer(1e-4)))
            if p.area >= MIN_ROOM_AREA and not p.buffer(-SLIVER).is_empty
        ]
        if not spaces:
            stray.append(outer)
            continue
        holes = []
        for space in sorted(spaces, key=lambda p: (round(-p.bounds[3], 1), round(p.bounds[0], 1))):
            space = simplify(space.buffer(1e-4, join_style="mitre"))
            inside = [lb for lb in labels if space.contains(Point(lb.position))]
            void_label = next((lb for lb in inside if VOID_RX.search(clean(lb.text).upper())), None)
            drawn_void = any(
                space.intersection(to_shapely(v.boundary)).area > 0.6 * space.area for v in explicit_voids
            )
            if void_label or drawn_void:
                text = clean(void_label.text) if void_label else None
                open_sky = not (text and COVERED_VOID_RX.search(text.upper()))
                voids.append(
                    VoidSpace(
                        void_id=f"V-{tag}-{len(voids) + 1:02d}",
                        floor_id=floor.floor_id,
                        label=text,
                        open_to_sky=open_sky,
                        label_position=void_label.position if void_label else None,
                        boundary=from_shapely(space),
                        provenance=_prov(floor, [void_label] if void_label else []),
                    )
                )
                if open_sky:
                    holes.append(space)
                continue
            named = _room_label(inside)
            rooms.append(
                Room(
                    room_id=f"R-{tag}-{len(rooms) + 1:02d}",
                    floor_id=floor.floor_id,
                    label=clean(named.text) if named else None,
                    room_type=room_type(named.text) if named else None,
                    label_position=named.position if named else None,
                    boundary=from_shapely(space),
                    area=round(space.area, 3),
                    provenance=_prov(floor, [named] if named else []),
                )
            )
        body = shell.difference(unary_union(holes)) if holes else shell
        footprint += [simplify(p) for p in polygons(body)]

    floor.rooms, floor.voids = rooms, voids
    floor.footprint = [from_shapely(p) for p in footprint]
    issues += _type_walls(floor, footprint, stray)

    if not footprint:
        issues.append(
            Issue(
                code="NO_ENCLOSED_SPACE",
                severity=Severity.ERROR,
                message="The walls do not enclose any room. Check the wall layer and close the gaps.",
                needs_user=True,
            )
        )
    whole = unary_union(footprint) if footprint else Polygon()
    lost = [
        lb for lb in labels
        if room_type(lb.text) and not whole.buffer(0.05).contains(Point(lb.position))
        and not VOID_RX.search(lb.text.upper())
        and not any(to_shapely(v.boundary).contains(Point(lb.position)) for v in voids)
    ]  # fmt: skip
    if lost and footprint:
        names = ", ".join(sorted({clean(lb.text) for lb in lost})[:5])
        issues.append(
            Issue(
                code="ROOM_NOT_ENCLOSED",
                severity=Severity.ERROR,
                message=f"These rooms are not enclosed by walls: {names}. A wall or opening is missing.",
                element_ids=[lb.source_id for lb in lost if lb.source_id],
                needs_user=True,
            )
        )
    unnamed = [r.room_id for r in rooms if not r.label]
    if unnamed:
        issues.append(
            Issue(
                code="UNLABELLED_SPACE",
                severity=Severity.WARNING,
                message=f"{len(unnamed)} space(s) have no label. If one is open to the sky, mark it as a void.",
                element_ids=unnamed,
                needs_user=True,
            )
        )
    return issues


def _room_label(inside: list[Label]) -> Label | None:
    known = [lb for lb in inside if room_type(lb.text)]
    if known:
        return known[0]
    words = [lb for lb in inside if any(c.isalpha() for c in lb.text) and len(clean(lb.text)) > 2]
    return words[0] if words else None


def _prov(floor: FloorPlan, labels: list[Label]) -> Provenance:
    return Provenance(
        origin_type=OriginType.DERIVED,
        source_drawing_id=floor.source_drawing_id,
        source_element_ids=[lb.source_id for lb in labels if lb.source_id],
        note="enclosed by walls",
    )


def _type_walls(floor: FloorPlan, footprint: list[Polygon], stray: list[Polygon]) -> list[Issue]:
    whole = unary_union(footprint) if footprint else Polygon()
    loose = unary_union(stray) if stray else Polygon()
    disconnected = []
    for wall in floor.walls:
        line = wall_line(wall)
        if not whole.is_empty and whole.buffer(0.01).intersects(line.interpolate(0.5, normalized=True)):
            wall.wall_type = (
                WallType.EXTERNAL if _outside_share(wall, whole) > 0.02 else WallType.INTERNAL
            )
        else:
            wall.wall_type = WallType.UNKNOWN
            if not loose.is_empty:
                disconnected.append(wall.wall_id)
    if not disconnected:
        return []
    return [
        Issue(
            code="DISCONNECTED_WALLS",
            severity=Severity.WARNING,
            message=f"{len(disconnected)} wall(s) are not connected to the building and are left out of "
            "the footprint. Delete them, or close the gap that separates them.",
            element_ids=disconnected,
            needs_user=True,
        )
    ]


def _outside_share(wall: Wall, whole) -> float:
    """Share of the wall's length with open air on one side."""
    pts = wall.centreline()
    total = outside = 0
    for a, b in zip(pts, pts[1:], strict=False):
        d = math.dist(a, b)
        if d < 1e-6:
            continue
        ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
        n = max(2, int(d / 0.1))
        off = wall.thickness / 2 + 0.03
        for i in range(n):
            s = d * (i + 0.5) / n
            x, y = a[0] + ux * s, a[1] + uy * s
            total += 1
            left = whole.contains(Point(x - uy * off, y + ux * off))
            right = whole.contains(Point(x + uy * off, y - ux * off))
            outside += not (left and right)
    return outside / total if total else 0.0


def _floor_tag(floor: FloorPlan) -> str:
    i = floor.level_index
    return "G" if i == 0 else (f"B{-i}" if i < 0 else str(i))

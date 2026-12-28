"""Split each floor's outline into facade segments and link walls and openings."""

from __future__ import annotations

import math

from shapely.geometry import LineString, Point

from shared.contracts.building import UABM, FacadeSegment, FloorPlan
from shared.enums import FacadeSide, WallType
from shared.plan_geometry import angle_difference, angle_of, project, wall_line

CORNER = 20.0  # degrees; smaller turns belong to a curve


def build_facades(uabm: UABM) -> list[FacadeSegment]:
    """Segments for every floor, with the building on the left of each path."""
    out = []
    for floor in uabm.ordered_floors():
        out += _floor_facades(floor)
    return out


def _floor_facades(floor: FloorPlan) -> list[FacadeSegment]:
    tag = "G" if floor.level_index == 0 else str(floor.level_index).replace("-", "B")
    found: list[tuple[list, bool]] = []
    for poly in floor.footprint:
        # Exteriors are counter-clockwise and holes clockwise, so "building on the
        # left" already holds for both.
        found += [(p, False) for p in _split(poly.exterior)]
        for hole in poly.holes:
            found += [(p, True) for p in _split(hole)]
    out = []
    for i, (path, court) in enumerate(found, 1):
        line = LineString(path)
        mid = line.length / 2
        a, b = line.interpolate(mid - 0.01), line.interpolate(mid + 0.01)
        outward = (angle_of((a.x, a.y), (b.x, b.y)) - 90) % 360
        seg = FacadeSegment(
            facade_id=f"F-{tag}-{i:02d}",
            floor_id=floor.floor_id,
            path=path,
            length=round(line.length, 4),
            outward_angle=round(outward, 3),
            is_courtyard=court,
            is_curved=len(path) > 2,
            side=FacadeSide.COURTYARD if court else None,
        )
        _attach(seg, floor, line)
        out.append(seg)
    return out


def _split(ring: list) -> list[list]:
    """Break a closed ring at its corners."""
    n = len(ring)
    turns = []
    for i in range(n):
        a, b, c = ring[i - 1], ring[i], ring[(i + 1) % n]
        turns.append(angle_difference(angle_of(b, c), angle_of(a, b)))
    corners = [i for i, t in enumerate(turns) if t > CORNER]
    # Where a straight wall runs smoothly into a curve there is no sharp corner, but
    # the facade still changes; edge length tells curve chords from straight runs.
    lengths = [math.dist(ring[i], ring[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        before, after = lengths[i - 1], lengths[i]
        if 0.05 < turns[i] <= CORNER and (max(before, after) > 6 * min(before, after)) and i not in corners:
            corners.append(i)
        elif 0.05 < turns[i] <= CORNER and min(before, after) > 1.0 and i not in corners:
            corners.append(i)
    corners.sort()
    if not corners:
        return [[*ring, ring[0]]]
    out = []
    for k, start in enumerate(corners):
        end = corners[(k + 1) % len(corners)]
        path = [ring[start]]
        i = start
        while True:
            i = (i + 1) % n
            path.append(ring[i])
            if i == end:
                break
        out.append(path)
    return out


def _attach(seg: FacadeSegment, floor: FloorPlan, line: LineString) -> None:
    for wall in floor.walls:
        if wall.wall_type is not WallType.EXTERNAL:
            continue
        near = line.buffer(wall.thickness / 2 + 0.03, cap_style="flat")
        shared = wall_line(wall).intersection(near)
        if shared.length > min(0.3, 0.5 * seg.length):
            seg.wall_ids.append(wall.wall_id)
    hosts = set(seg.wall_ids)
    half = {w.wall_id: w.thickness / 2 for w in floor.walls}
    for o in floor.openings:
        if o.wall_id in hosts and line.distance(Point(o.center)) <= half[o.wall_id] + 0.03:
            s = line.project(Point(o.center))
            if 0 < s < line.length:
                seg.opening_ids.append(o.opening_id)


def opening_range(seg: FacadeSegment, center, width: float) -> tuple[float, float]:
    """Start and end of an opening along the facade path."""
    s = project(seg.path, center)
    return s - width / 2, s + width / 2


def facing(uabm: UABM, side: FacadeSide) -> list[FacadeSegment]:
    return [f for f in uabm.facades if f.side is side]

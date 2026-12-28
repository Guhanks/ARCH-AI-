"""Which parts of each floor are exposed roof, slab or ground-bearing."""

from __future__ import annotations

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from shared.contracts.building import UABM, Column, FloorPlan, Stair, Wall
from shared.enums import WallType
from shared.plan_geometry import polygons, simplify, to_shapely, union_of

LEVEL_TOLERANCE = 0.02
MIN_ROOF_WIDTH = 0.30


def floor_span(uabm: UABM, floor: FloorPlan) -> tuple[float, float]:
    """(finished floor level, top of the structure above it). Requires confirmed heights."""
    level = uabm.vertical.level(floor.floor_id)
    base = level.elevation.value
    return base, base + level.floor_to_floor.value


def sits_on_ground(uabm: UABM, floor: FloorPlan) -> bool:
    """True for the lowest floor and for split-level floors standing beside it."""
    below = [f for f in uabm.floors if f.level_index < floor.level_index]
    if not below:
        return True
    own = union_of(floor.footprint)
    under = unary_union([union_of(f.footprint) for f in below])
    return own.intersection(under).area < 0.05 * own.area


def roof_region(uabm: UABM, floor: FloorPlan) -> list[Polygon]:
    """Parts of a floor with no other floor directly above."""
    _, top = floor_span(uabm, floor)
    above = []
    for other in uabm.floors:
        if other is floor:
            continue
        base, other_top = floor_span(uabm, other)
        if other_top > top + LEVEL_TOLERANCE and base < top + LEVEL_TOLERANCE:
            above.append(union_of(other.footprint))
    region: BaseGeometry = union_of(floor.footprint)
    if above:
        region = region.difference(unary_union(above))
    keep = region.buffer(-MIN_ROOF_WIDTH / 2).buffer(MIN_ROOF_WIDTH / 2, join_style="mitre")
    return [simplify(p) for p in polygons(region.intersection(keep.buffer(0.001)), 0.05)]


def slab_region(floor: FloorPlan) -> list[Polygon]:
    """Floor slab with openings left for covered voids such as a double-height space."""
    region = union_of(floor.footprint)
    holes = [to_shapely(v.boundary) for v in floor.voids if not v.open_to_sky]
    if holes:
        region = region.difference(unary_union(holes))
    return [simplify(p) for p in polygons(region, 0.05)]


def cover_rectangles(poly: Polygon, limit: int = 8) -> list[Polygon] | None:
    """Rectangles that together cover a rectilinear outline exactly, or None.

    Used to put gable and hip roofs on L, T and U shaped buildings wing by wing.
    """
    if poly.interiors:
        return None
    pts = list(poly.exterior.coords)[:-1]
    if any(
        min(abs(a[0] - b[0]), abs(a[1] - b[1])) > 0.01
        for a, b in zip(pts, pts[1:] + pts[:1], strict=True)
    ):
        return None  # not aligned to the axes
    xs = sorted({round(p[0], 3) for p in pts})
    ys = sorted({round(p[1], 3) for p in pts})
    rects = []
    for i, x0 in enumerate(xs):
        for x1 in xs[i + 1 :]:
            for j, y0 in enumerate(ys):
                for y1 in ys[j + 1 :]:
                    r = Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                    if poly.buffer(0.01).covers(r):
                        rects.append(r)
    rects.sort(key=lambda r: -r.area)
    chosen: list[Polygon] = []
    done: BaseGeometry = Polygon()
    for r in rects:
        if r.difference(done.buffer(0.01)).area > 0.05:
            chosen.append(r)
            done = done.union(r)
        if poly.difference(done.buffer(0.02)).area < 0.01:
            return chosen if len(chosen) <= limit else None
    return None


def outdoor_columns(floor: FloorPlan) -> list[Column]:
    """Columns that stand free outside the walls, as under a portico."""
    house = union_of(floor.footprint)
    return [c for c in floor.columns if house.distance(to_shapely(c.boundary)) > 0.3]


def outdoor_parts(floor: FloorPlan) -> tuple[list[Stair], list[Wall]]:
    """Stairs and walls drawn outside the house. The model holds the house only, so these are not in it."""
    house = union_of(floor.footprint)
    shapes = [(s, to_shapely(s.boundary)) for s in floor.stairs]
    stairs = [s for s, p in shapes if p.intersection(house).area < 0.5 * p.area]
    return stairs, [w for w in floor.walls if w.wall_type is WallType.UNKNOWN]

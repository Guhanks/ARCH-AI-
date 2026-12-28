"""Shapely helpers for plan geometry in metres.

Not imported by ``shared.contracts``, so the Blender worker (which has no
shapely) can still load the contracts.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from shapely import make_valid
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient
from shapely.ops import substring, unary_union

from shared.contracts.building import Wall
from shared.geometry_types import Point2, Polygon2

ROUND = 5
CRACK = 0.006  # metres


@dataclass(frozen=True)
class Frame:
    """Plan coordinates as a person on the road sees them: ``u`` to the right, ``v`` towards the road."""

    front: float  # plan angle of the front

    @property
    def _axes(self) -> tuple[Point2, Point2]:
        a = math.radians(self.front)
        out = (round(math.cos(a), 12), round(math.sin(a), 12))
        return (-out[1], out[0]), out

    def uv(self, p: Sequence[float]) -> Point2:
        right, out = self._axes
        return p[0] * right[0] + p[1] * right[1], p[0] * out[0] + p[1] * out[1]

    def xy(self, u: float, v: float) -> Point2:
        right, out = self._axes
        return u * right[0] + v * out[0], u * right[1] + v * out[1]

    def bounds(self, geom: BaseGeometry) -> tuple[float, float, float, float]:
        """(u0, v0, u1, v1)"""
        pts = [self.uv(p) for g in polygons(geom, 0.0) for p in g.exterior.coords]
        us, vs = [p[0] for p in pts], [p[1] for p in pts]
        return min(us), min(vs), max(us), max(vs)

    def rect(self, u0: float, v0: float, u1: float, v1: float) -> Polygon:
        return Polygon([self.xy(u0, v0), self.xy(u1, v0), self.xy(u1, v1), self.xy(u0, v1)])


def to_shapely(poly: Polygon2) -> Polygon:
    return Polygon(poly.exterior, poly.holes)


def from_shapely(poly: Polygon) -> Polygon2:
    """Counter-clockwise exterior, clockwise holes, open rings."""
    p = orient(poly, 1.0)

    def ring(r) -> list[Point2]:
        return [(round(x, ROUND), round(y, ROUND)) for x, y in list(r.coords)[:-1]]

    return Polygon2(exterior=ring(p.exterior), holes=[ring(h) for h in p.interiors])


def polygons(geom: BaseGeometry, min_area: float = 1e-6) -> list[Polygon]:
    """Every polygon inside any geometry, largest first."""
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        parts = [geom]
    elif isinstance(geom, MultiPolygon) or hasattr(geom, "geoms"):
        parts = [p for g in geom.geoms for p in polygons(g, min_area)]
    else:
        parts = []
    return sorted((p for p in parts if p.area >= min_area), key=lambda p: -p.area)


def union_of(polys: Iterable[Polygon2]) -> BaseGeometry:
    return unary_union([to_shapely(p) for p in polys])


def simplify(poly: Polygon, tolerance: float = 0.002) -> Polygon:
    """Drop collinear and duplicate vertices without moving real corners."""
    out = poly.simplify(tolerance, preserve_topology=True)
    return out if isinstance(out, Polygon) and out.is_valid else poly


def unit(a: Point2, b: Point2) -> Point2:
    d = math.dist(a, b)
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d)


def angle_of(a: Point2, b: Point2) -> float:
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360


def angle_difference(a: float, b: float) -> float:
    """Smallest absolute difference between two directions, in degrees."""
    return abs((a - b + 180) % 360 - 180)


def line_intersection(p: Point2, d: Point2, q: Point2, e: Point2) -> Point2 | None:
    """Intersection of the infinite lines p + t*d and q + s*e."""
    cross = d[0] * e[1] - d[1] * e[0]
    if abs(cross) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / cross
    return (p[0] + t * d[0], p[1] + t * d[1])


def wall_line(wall: Wall) -> LineString:
    return LineString(wall.centreline())


def wall_strip(wall: Wall) -> Polygon:
    """Plan area of a wall including its openings, with square-cut ends."""
    return wall_line(wall).buffer(wall.thickness / 2, cap_style="flat", join_style="mitre")


def _end_direction(wall: Wall, at_start: bool) -> tuple[Point2, Point2]:
    pts = wall.centreline()
    return (pts[0], unit(pts[0], pts[1])) if at_start else (pts[-1], unit(pts[-1], pts[-2]))


def corner_fill(a: Wall, a_start: bool, b: Wall, b_start: bool) -> Polygon | None:
    """The outer corner square missing where two walls meet end to end."""
    p, da = _end_direction(a, a_start)
    q, db = _end_direction(b, b_start)
    cross = da[0] * db[1] - da[1] * db[0]
    if abs(cross) < 0.05:
        return None
    # Outward normal of each wall: the side away from the other wall.
    na = (da[1], -da[0]) if cross > 0 else (-da[1], da[0])
    nb = (-db[1], db[0]) if cross > 0 else (db[1], -db[0])
    pa = (p[0] + na[0] * a.thickness / 2, p[1] + na[1] * a.thickness / 2)
    pb = (q[0] + nb[0] * b.thickness / 2, q[1] + nb[1] * b.thickness / 2)
    corner = line_intersection(pa, da, pb, db)
    if corner is None or math.dist(corner, p) > 4 * max(a.thickness, b.thickness):
        return None
    poly = Polygon([p, pa, corner, pb]).convex_hull
    return poly if isinstance(poly, Polygon) and poly.area > 1e-8 else None


def wall_region(walls: Sequence[Wall], snap: float = 0.02) -> BaseGeometry:
    """Union of all wall strips with their outer corners filled in."""
    parts: list[BaseGeometry] = [wall_strip(w) for w in walls]
    ends = [(w, s, _end_direction(w, s)[0]) for w in walls for s in (True, False)]
    for i, (a, sa, pa) in enumerate(ends):
        for b, sb, pb in ends[i + 1 :]:
            if a.wall_id != b.wall_id and math.dist(pa, pb) <= snap:
                fill = corner_fill(a, sa, b, sb)
                if fill is not None:
                    parts.append(fill)
    # Growing then shrinking closes hairline cracks between wall ends without moving faces.
    grown = unary_union([p.buffer(CRACK, join_style="mitre") for p in parts])
    return make_valid(grown.buffer(-CRACK, join_style="mitre"))


def strip_on_path(path: Sequence[Point2], u0: float, u1: float, near: float, far: float) -> Polygon:
    """Plan area between two offsets on the right-hand (outer) side of a facade path.

    Facade paths keep the building on their left, so the outside is on the right.
    """
    line = LineString(path)
    part = substring(line, max(0.0, u0), min(line.length, u1))
    if not isinstance(part, LineString) or part.length <= 0:
        raise ValueError("facade range is empty")
    outer = part.buffer(-far, single_sided=True, join_style="mitre")
    if near > 1e-9:
        outer = outer.difference(part.buffer(-near, single_sided=True, join_style="mitre"))
    found = polygons(outer)
    if not found:
        raise ValueError("facade strip is empty")
    return found[0]


def point_at(path: Sequence[Point2], u: float) -> tuple[Point2, Point2]:
    """Point and unit direction at distance ``u`` along a path."""
    line = LineString(path)
    u = min(max(u, 0.0), line.length)
    a = line.interpolate(max(0.0, u - 0.01))
    b = line.interpolate(min(line.length, u + 0.01))
    p = line.interpolate(u)
    return (p.x, p.y), unit((a.x, a.y), (b.x, b.y))


def project(path: Sequence[Point2], p: Point2) -> float:
    return LineString(path).project(Point(p))

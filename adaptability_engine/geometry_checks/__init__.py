"""Shared measurements used by several rules."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import shapely
from shapely.geometry import LineString
from shapely.geometry.base import BaseGeometry
from shapely.ops import substring, unary_union

from shared.contracts.building import FloorPlan
from shared.plan_geometry import polygons, project


@dataclass(frozen=True)
class Deviation:
    area_ratio: float  # symmetric difference over the reference area
    boundary: float  # Hausdorff distance between outlines


def deviation(actual: BaseGeometry, reference: BaseGeometry) -> Deviation:
    if reference.is_empty or actual.is_empty:
        return Deviation(1.0, float("inf"))
    changed = actual.symmetric_difference(reference).area / reference.area
    a, b = outline(actual), outline(reference)
    return Deviation(changed, shapely.hausdorff_distance(a, b, densify=0.25))


def outline(geom: BaseGeometry) -> BaseGeometry:
    return unary_union([p.boundary for p in polygons(geom)])


def exposed_roof(ctx, floor: FloorPlan) -> BaseGeometry:
    """Area of a floor that nothing sits on, worked out from confirmed plans only."""
    _, top = ctx.spans[floor.floor_id]
    region = ctx.footprints[floor.floor_id]
    above = [
        ctx.footprints[f]
        for f, (base, other_top) in ctx.spans.items()
        if f != floor.floor_id and other_top > top + 0.02 and base < top + 0.02
    ]
    return region.difference(unary_union(above)) if above else region


def on_path(path: Sequence, center, width: float) -> tuple[float, float]:
    s = project(path, center)
    return s - width / 2, s + width / 2


def gap_along(line: LineString, solid: BaseGeometry, near: float) -> tuple[float, float] | None:
    """Extent of the empty stretch of ``line`` around distance ``near``, or None if solid."""
    empty = line.difference(solid)
    parts = [empty] if isinstance(empty, LineString) else list(getattr(empty, "geoms", []))
    for part in parts:
        if part.is_empty or part.length < 1e-6:
            continue
        a, b = line.project(_first(part)), line.project(_last(part))
        lo, hi = min(a, b), max(a, b)
        if lo - 1e-6 <= near <= hi + 1e-6:
            return lo, hi
    return None


def _first(line: LineString):
    return line.interpolate(0)


def _last(line: LineString):
    return line.interpolate(line.length)


def part_of(line: LineString, a: float, b: float) -> LineString:
    return substring(line, max(0.0, a), min(line.length, b))

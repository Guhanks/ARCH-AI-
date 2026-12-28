"""Describe the building's shape and complexity from its geometry."""

from __future__ import annotations

from shapely.geometry import Polygon

from shared.contracts.building import UABM, BuildingInfo
from shared.enums import BuildingShape, Complexity
from shared.plan_geometry import angle_difference, angle_of, polygons, to_shapely, union_of


def _corners(poly: Polygon) -> list[tuple[float, float]]:
    """(turn, edge length after) at each real corner of the exterior, counter-clockwise."""
    pts = list(poly.exterior.coords)[:-1]
    out = []
    n = len(pts)
    for i in range(n):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        turn = (angle_of(b, c) - angle_of(a, b) + 180) % 360 - 180
        if abs(turn) > 8:
            out.append((turn, angle_of(b, c)))
    return out


def classify_outline(poly: Polygon, curved: bool) -> BuildingShape:
    if poly.interiors:
        return BuildingShape.COURTYARD
    if curved:
        return BuildingShape.CURVED
    corners = _corners(poly)
    square = all(abs(abs(t) - 90) < 3 for t, _ in corners)
    if not square:
        return BuildingShape.IRREGULAR
    signs = "".join("+" if t > 0 else "-" for t, _ in corners)
    n = len(signs)
    if n == 4:
        return BuildingShape.RECTANGULAR
    if n == 6:
        return BuildingShape.L_SHAPED
    if n == 8:
        doubled = signs + signs
        if "--" in doubled:  # two inner corners next to each other: a recess
            return BuildingShape.U_SHAPED
        if "-++-" in doubled:  # inner corners either side of a stem
            return BuildingShape.T_SHAPED
    return BuildingShape.RECTILINEAR


def classify(uabm: UABM) -> BuildingInfo:
    floors = uabm.ordered_floors()
    base = next((f for f in floors if f.level_index == 0), floors[0])
    parts = polygons(union_of(base.footprint))
    curved = any(w.arc for f in floors for w in f.walls)
    shapes = [classify_outline(p, any(w.arc for w in base.walls)) for p in parts]
    shape = shapes[0] if len(shapes) == 1 else BuildingShape.MULTI_BLOCK
    yard = any(v.open_to_sky for f in floors for v in f.voids)

    areas = [union_of(f.footprint) for f in floors]
    differ = any(a.symmetric_difference(areas[0]).area > 0.01 * areas[0].area for a in areas[1:])
    features = []
    if curved:
        features.append("curved walls")
    if yard:
        features.append("courtyard or open shaft")
    if any(not v.open_to_sky for f in floors for v in f.voids):
        features.append("double-height space")
    if differ:
        features.append("floors with different outlines")
    types = {r.room_type for f in floors for r in f.rooms}
    mixed = "RETAIL" in types and bool(types & {"BEDROOM", "LIVING", "KITCHEN"})
    if mixed:
        kind = "MIXED_USE"
    elif types & {"BEDROOM", "KITCHEN"}:
        kind = "RESIDENTIAL"
    elif types & {"OFFICE"}:
        kind = "OFFICE"
    elif "RETAIL" in types:
        kind = "RETAIL"
    else:
        kind = None  # not enough evidence

    outer = parts[0] if parts else Polygon()
    reflex = sum(1 for t, _ in _corners(outer) if t < 0) if parts else 0
    wings = len(parts) if len(parts) > 1 else {
        BuildingShape.L_SHAPED: 2, BuildingShape.U_SHAPED: 3, BuildingShape.T_SHAPED: 3
    }.get(shape, 1 + (reflex + 1) // 2 if shape is BuildingShape.RECTILINEAR else 1)  # fmt: skip
    points = reflex + 2 * len(features) + 2 * (len(floors) > 2) + 2 * (len(parts) > 1)
    points += 2 * (shape is BuildingShape.IRREGULAR)
    level = Complexity.SIMPLE if points <= 1 else Complexity.MODERATE if points <= 4 else Complexity.COMPLEX
    return BuildingInfo(
        building_type=kind,
        shape=shape,
        complexity=level,
        wing_count=wings,
        has_courtyard=yard,
        has_curves=curved,
        differing_floor_footprints=differ,
        storeys=len(floors),
        features=features,
    )


__all__ = ["angle_difference", "classify", "classify_outline", "to_shapely"]

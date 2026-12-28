"""Flat roofs with parapets, and gable or hip roofs over rectangular wings."""

from __future__ import annotations

import math

from manifold3d import Manifold
from shapely.geometry import Polygon
from shapely.ops import linemerge, substring, unary_union

from architecture_engine.massing import cover_rectangles, floor_span
from geometry_engine.kernel.model import Assembly, Part
from geometry_engine.kernel.solids import hull, prism, union
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept, RoofSpec
from shared.enums import ComponentType as C
from shared.enums import OriginType, RoofType
from shared.plan_geometry import polygons, union_of

COPING = 0.05
COPING_LIP = 0.03
SHELL = 0.12  # vertical thickness of a pitched roof
SEAT = 0.10  # the slope clears floor bands that project up to this far
GABLE_WALL = 0.20


def build_roofs(asm: Assembly, uabm: UABM, concept: ExteriorConcept) -> None:
    for roof in concept.roofs:
        area = union_of(roof.outline)
        top = roof.base_elevation + roof.thickness
        taller = unary_union([_taller(uabm, roof.floor_id, top), union_of(roof.open_to)])
        common = {"origin_type": OriginType.PROPOSED, "source_id": roof.roof_id, "floor_id": roof.floor_id}
        walls = roof.parapet_material_id or roof.material_id
        flat = roof.roof_type is RoofType.FLAT
        asm.add(Part(roof.roof_id, C.ROOF, "Roof slab", prism(area, roof.base_elevation, top),
                     roof.material_id if flat else walls, **common))  # fmt: skip
        if flat:
            _parapet(asm, roof, area, taller, top, walls, concept, common)
        else:
            _pitched(asm, roof, area, top, walls, common)


def _taller(uabm: UABM, floor_id: str, top: float):
    parts = []
    for f in uabm.floors:
        if f.floor_id != floor_id and floor_span(uabm, f)[1] > top + 0.05:
            parts.append(union_of(f.footprint))
    return unary_union(parts) if parts else Polygon()


def _parapet(asm, roof: RoofSpec, area, taller, top, material, concept, common) -> None:
    if roof.parapet_height < 0.1:
        return
    t = roof.parapet_thickness
    ring = area.difference(area.buffer(-t, join_style="mitre"))
    if not taller.is_empty:
        # No parapet where the roof runs up against a taller part of the building.
        for p in polygons(area):
            for edge in (p.exterior, *p.interiors):
                shared = edge.intersection(taller.buffer(0.03))
                if shared.is_empty:
                    continue
                merged = linemerge(shared) if shared.geom_type == "MultiLineString" else shared
                for line in getattr(merged, "geoms", [merged]):
                    if line.length > 2 * t + 0.05:
                        ring = ring.difference(substring(line, t, line.length - t).buffer(t + 0.004, cap_style="flat"))
                    elif line.length > 0.05:
                        ring = ring.difference(line.buffer(0.004))
        ring = ring.difference(taller)
    ring = unary_union([p for p in polygons(ring, 0.01) if p.area > 0.02])
    if ring.is_empty:
        return
    height = roof.parapet_height - COPING
    asm.add(Part(f"PARAPET-{roof.roof_id}", C.PARAPET, "Parapet", prism(ring, top, top + height), material,
                 host_id=roof.roof_id, **common))  # fmt: skip
    cap = ring.buffer(COPING_LIP, join_style="mitre")
    if not taller.is_empty:
        cap = cap.difference(taller.buffer(0.001))
    trim = "M-TRIM" if concept.material("M-TRIM") else material
    asm.add(Part(f"COPING-{roof.roof_id}", C.COPING, "Parapet coping", prism(cap, top + height, top + height + COPING),
                 trim, host_id=f"PARAPET-{roof.roof_id}", **common))  # fmt: skip


def _pitched(asm, roof: RoofSpec, area, top, wall_material, common) -> None:
    slope = math.tan(math.radians(roof.pitch_degrees))
    covers, rooms, walls = [], [], []
    for poly in polygons(area):
        rects = cover_rectangles(poly)
        if rects is None:
            raise ValueError(f"{roof.roof_id}: a pitched roof needs a rectangular or stepped outline")
        for r in rects:
            shape = _wedge(r, roof, top + SEAT * slope, slope)
            under = shape(0.0)
            covers.append(shape(SHELL) - under)
            # Only the space over the wing itself stays clear: a lower roof passes under its overhang.
            rooms.append(prism(r, top - 50, top + 50) ^ under)
            walls.append(prism(_rim(r), top, top + 50) ^ under)
    shell = union(covers) - union(rooms)
    asm.add(Part(f"{roof.roof_id}-COVER", C.ROOF, f"{roof.roof_type.title()} roof", shell, roof.material_id,
                 host_id=roof.roof_id, **common))  # fmt: skip
    # Close the space between the ceiling slab and the slope around every wing. Where a lower roof
    # runs up against a higher one, the end of the higher one stands free.
    infill = union(walls)
    if not infill.is_empty():
        asm.add(Part(f"PARAPET-{roof.roof_id}", C.PARAPET, "Gable and eaves wall", infill, wall_material,
                     host_id=roof.roof_id, **common))  # fmt: skip


def _rim(area):
    return area.difference(area.buffer(-GABLE_WALL, join_style="mitre"))


def _wedge(rect: Polygon, roof: RoofSpec, z_wall: float, slope: float):
    """Returns ``lift -> solid``: everything below the slope, raised by ``lift``."""
    x0, y0, x1, y1 = rect.bounds
    o = roof.overhang
    along_x = (x1 - x0) >= (y1 - y0)
    short = (y1 - y0) if along_x else (x1 - x0)
    eave = z_wall - o * slope
    ridge = z_wall + short / 2 * slope
    ex0, ey0, ex1, ey1 = x0 - o, y0 - o, x1 + o, y1 + o
    inset = (short / 2) if roof.roof_type is RoofType.HIP else -o
    if along_x:
        mid = (y0 + y1) / 2
        ends = [(x0 + inset, mid), (x1 - inset, mid)]
    else:
        mid = (x0 + x1) / 2
        ends = [(mid, y0 + inset), (mid, y1 - inset)]
    corners = [(ex0, ey0), (ex1, ey0), (ex1, ey1), (ex0, ey1)]

    def shape(lift: float) -> Manifold:
        points = [(x, y, eave - 1.0) for x, y in corners]
        points += [(x, y, eave + lift) for x, y in corners]
        points += [(x, y, ridge + lift) for x, y in ends]
        return hull(points)

    return shape

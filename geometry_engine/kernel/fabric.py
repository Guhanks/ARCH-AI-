"""Building fabric from the UABM: plinths, slabs, walls, columns, doors and windows."""

from __future__ import annotations

import math

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from architecture_engine.massing import floor_span, outdoor_columns, sits_on_ground, slab_region
from geometry_engine.kernel.model import Assembly, Part
from geometry_engine.kernel.solids import prism, ribbon, union
from shared.contracts.building import UABM, FloorPlan, Opening, Wall
from shared.contracts.concept import ExteriorConcept, OpeningMapping
from shared.enums import ComponentType as C
from shared.enums import OpeningType, OriginType, WallType
from shared.plan_geometry import polygons, strip_on_path, to_shapely, union_of, wall_line, wall_region

FRAME = 0.05  # width of a frame member
FRAME_DEPTH = 0.07
GLASS = 0.012
LEAF = 0.04
REVEAL = 0.07  # how far frames sit back from the outer face
MULLION_EVERY = 1.0
BAR = 0.03  # thin bars between rows of panes


def split_walls(floor: FloorPlan) -> dict[str, Polygon]:
    """Give every bit of wall area to exactly one wall, external walls first."""
    walls = [w for w in floor.walls if w.wall_type is not WallType.UNKNOWN]
    region = wall_region(walls)
    walls.sort(key=lambda w: (w.wall_type is not WallType.EXTERNAL, w.wall_id))
    out: dict[str, Polygon] = {}
    taken = None
    for w in walls:
        area = wall_line(w).buffer(w.thickness / 2, cap_style="square", join_style="mitre").intersection(region)
        if taken is not None:
            area = area.difference(taken)
        area = unary_union(polygons(area, 1e-5))
        out[w.wall_id] = area
        taken = area if taken is None else taken.union(area)
    for scrap in polygons(region.difference(taken.buffer(1e-6)), 1e-5):
        host = max(out, key=lambda k: out[k].intersection(scrap.buffer(0.002)).area)
        out[host] = unary_union([out[host], scrap.buffer(1e-6)])
    return {k: v for k, v in out.items() if not v.is_empty}


def build_fabric(asm: Assembly, uabm: UABM, concept: ExteriorConcept) -> None:
    slab = uabm.vertical.slab_thickness.value
    plinth = uabm.vertical.plinth_height.value
    treatment = {w: t.material_id for t in reversed(concept.facade_treatments) for w in t.wall_ids}
    on_floor = {f.facade_id: f.floor_id for f in uabm.facades}
    finish = {on_floor[t.facade_id]: t.material_id for t in reversed(concept.facade_treatments)}
    finish.update(concept.floor_finishes)
    mapping = {m.source_opening_id: m for m in concept.opening_mappings}
    floors = uabm.ordered_floors()

    hosts = uabm.walls()
    for floor in floors:
        for o in floor.openings:
            if not o.same_as:
                asm.add_hole(_hole(hosts[o.wall_id], o, *uabm.opening_span(o.opening_id)))

    paths = {f.facade_id: f.path for f in uabm.facades}
    porches = [
        (k.z_bottom, strip_on_path(paths[k.facade_id], k.u_start, k.u_end, k.offset, k.offset + k.projection))
        for k in concept.components if k.component_type is C.CANOPY
    ]  # fmt: skip

    # The ceiling of a portico is flat and level, so its columns end at one height.
    porches += [
        (min(b.span[0] for b in e.blocks), to_shapely(b.outline).buffer(0.05))
        for e in concept.elements if e.group == "PORCH" and e.component_type in (C.PORCH_ROOF, C.CLADDING)
        for b in e.blocks if b.outline
    ]  # fmt: skip

    # Walls first: slabs and plinths are trimmed around them where levels are split.
    for floor in floors:
        base, top = floor_span(uabm, floor)
        areas = split_walls(floor)
        for wall in floor.walls:
            if wall.wall_id not in areas:
                continue
            solid = prism(areas[wall.wall_id], base, top - slab)
            external = wall.wall_type is WallType.EXTERNAL
            asm.add(
                Part(
                    component_id=f"WALL-{wall.wall_id}",
                    component_type=C.WALL,
                    name=f"{'External' if external else 'Internal'} wall {wall.wall_id}",
                    solid=solid,
                    material_id=treatment.get(wall.wall_id, finish[floor.floor_id]) if external else "M-INTERIOR",
                    origin_type=wall.provenance.origin_type,
                    source_id=wall.wall_id,
                    floor_id=floor.floor_id,
                )
            )
    for floor in floors:
        base, top = floor_span(uabm, floor)
        asm.add(
            Part(f"SLAB-{floor.floor_id}", C.SLAB, f"{floor.name} slab",
                 prism(unary_union(slab_region(floor)), base - slab, base), finish[floor.floor_id], OriginType.DERIVED,
                 floor.floor_id, floor.floor_id)
        )  # fmt: skip
        if sits_on_ground(uabm, floor) and base - slab > 0.01:
            bottom = min(0.0, base - plinth)
            asm.add(
                Part(f"PLINTH-{floor.floor_id}", C.PLINTH, f"{floor.name} plinth",
                     prism(union_of(floor.footprint), bottom, base - slab), "M-PLINTH", OriginType.DERIVED,
                     floor.floor_id, floor.floor_id)
            )  # fmt: skip
        free = {c.column_id for c in outdoor_columns(floor)} if sits_on_ground(uabm, floor) else set()
        for col in floor.columns:
            shape = to_shapely(col.boundary)
            # A column outside the house stands on the ground and carries the porch roof.
            foot = min(0.0, base - plinth) if col.column_id in free else base
            head = min([top - slab, *(z for z, area in porches if col.column_id in free and area.intersects(shape))])
            asm.add(
                Part(f"COLUMN-{col.column_id}", C.COLUMN, f"Column {col.column_id}",
                     prism(shape, foot, head), concept.column_finishes.get(col.column_id, finish[floor.floor_id]),
                     col.provenance.origin_type,
                     col.column_id, floor.floor_id)
            )  # fmt: skip
    outside = {o: f for f in uabm.facades for o in f.opening_ids}
    for floor in floors:
        for o in floor.openings:
            if o.same_as or o.opening_type is OpeningType.OPENING or f"WALL-{o.wall_id}" not in asm._ids:
                continue
            _fill(asm, floor, hosts[o.wall_id], o, uabm.opening_span(o.opening_id), mapping[o.opening_id],
                  outside.get(o.opening_id))  # fmt: skip


def _station(wall: Wall, o: Opening) -> tuple[LineString, float, float]:
    from shapely.geometry import Point

    line = wall_line(wall)
    s = line.project(Point(o.center))
    return line, s - o.width / 2, s + o.width / 2


def _hole(wall: Wall, o: Opening, z0: float, z1: float):
    line, u0, u1 = _station(wall, o)
    half = wall.thickness / 2 + 0.001
    return prism(ribbon(line.coords, u0, u1, -half, half), z0, z1)


def _fill(asm: Assembly, floor, wall, o: Opening, span: tuple[float, float], design: OpeningMapping, facade) -> None:
    frame_material = design.frame_material_id
    line, u0, u1 = _station(wall, o)
    path = list(line.coords)
    z0, z1 = span
    # Work out which side of the wall centreline faces outdoors.
    side = 1.0
    if facade is not None:
        probe = ribbon(path, (u0 + u1) / 2 - 0.05, (u0 + u1) / 2 + 0.05, 0.0, wall.thickness)
        side = 1.0 if LineString(facade.path).distance(probe.centroid) < wall.thickness * 0.4 else -1.0
    face = wall.thickness / 2 - (REVEAL if facade is not None and wall.thickness > 0.15 else 0.02)
    if facade is None:
        face = FRAME_DEPTH / 2
    outer, inner = face, max(face - FRAME_DEPTH, -wall.thickness / 2)

    def strip(a, b, near, far):
        lo, hi = sorted((near * side, far * side))
        return ribbon(path, a, b, lo, hi)

    is_door = o.opening_type is OpeningType.DOOR
    kind = C.DOOR if is_door else C.WINDOW
    label = f"{'Door' if is_door else 'Window'} {o.tag or o.opening_id}"
    frame = prism(strip(u0, u1, inner, outer), z0, z1)
    middle = (inner + outer) / 2
    bottom = z0 if is_door else z0 + FRAME
    cells = 1 if is_door else max(1, math.ceil((o.width - FRAME) / MULLION_EVERY))
    if is_door and o.width > 1.25:
        cells = 2
    rows = 1
    if design.panes and not is_door:
        cells, rows = design.panes
    pitch = (o.width - FRAME) / cells
    panes, holes, bars = [], [], []
    thickness = LEAF if is_door else GLASS
    for i in range(cells):
        a = u0 + FRAME + i * pitch if not is_door else u0 + FRAME + i * (o.width - 2 * FRAME) / cells
        b = a + pitch - FRAME if not is_door else a + (o.width - 2 * FRAME) / cells
        holes.append(prism(strip(a, b, inner - 0.02, outer + 0.02), bottom - (0.02 if is_door else 0), z1 - FRAME))
        for r in range(1, rows):
            z = bottom + r * (z1 - FRAME - bottom) / rows
            bars.append(prism(strip(a, b, inner, outer), z - BAR / 2, z + BAR / 2))
        gap = 0.004 if is_door else 0.0
        panes.append(
            prism(strip(a + gap, b - gap, middle - thickness / 2, middle + thickness / 2), bottom + gap, z1 - FRAME - gap)
        )
    common = {
        "origin_type": o.provenance.origin_type, "source_id": o.opening_id, "floor_id": floor.floor_id,
        "facade_id": facade.facade_id if facade is not None else None,
    }  # fmt: skip
    host = f"WALL-{wall.wall_id}"
    asm.add(Part(f"{kind}-{o.opening_id}", kind, f"{label} frame", frame - union(holes) + union(bars), frame_material,
                 host_id=host, **common))  # fmt: skip
    if bars:
        panes = [p - union(bars) for p in panes]
    if is_door and cells == 1 and facade is not None:
        # A long handle on the side away from the hinges, clear of the leaf and inside the opening.
        at = u1 - 0.17
        z = z0 + 0.55 * (z1 - z0)
        front = middle + thickness / 2
        pull = [prism(strip(at - 0.012, at + 0.012, front + 0.035, front + 0.06), z - 0.30, z + 0.30)]
        pull += [prism(strip(at - 0.01, at + 0.01, front, front + 0.045), z + d - 0.01, z + d + 0.01) for d in (-0.22, 0.22)]
        asm.add(Part(f"{kind}-{o.opening_id}-HANDLE", kind, f"{label} handle", union(pull),
                     "M-METAL" if "M-METAL" in asm.materials else frame_material,
                     host_id=f"{kind}-{o.opening_id}", **common))  # fmt: skip
    fill = "LEAF" if is_door else "GLASS"
    asm.add(
        Part(f"{kind}-{o.opening_id}-{fill}", kind, f"{label} {'leaf' if is_door else 'glass'}", union(panes),
             frame_material if is_door else "M-GLASS", host_id=f"{kind}-{o.opening_id}", **common)
    )  # fmt: skip

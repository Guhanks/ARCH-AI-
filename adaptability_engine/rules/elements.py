"""Free-standing proposals: a stair tower, a portico and the setting.

They are measured here and reported through the ten mandatory checks. Three ideas hold throughout:
the house is never changed, nothing stands without a drawn reason, and nothing is built unseen.
"""

from __future__ import annotations

from shapely.geometry import MultiPoint
from shapely.ops import unary_union

from adaptability_engine.context import Context
from adaptability_engine.geometry_checks import on_path
from adaptability_engine.rules.base import fail
from shared.contracts.concept import Block, ProposedElement
from shared.contracts.validation import Finding
from shared.enums import FACADE_ADDITIONS, FREE_STANDING, OriginType, WallType
from shared.enums import ComponentType as C
from shared.plan_geometry import strip_on_path, to_shapely, wall_strip

TOWER_ABOVE_ROOF = 3.6  # headroom over the last step, a roof slab and a parapet
TOWER_BEYOND_STAIR = 1.0  # a landing
TOWER_BEYOND_WALLS = 0.9  # a canopy over its door
PORCH_ABOVE_ROOF = 1.3
PORCH_BEYOND_COLUMNS = 0.6
SETTING_HEIGHT = 2.5
CLEAR_DISTANCE = 0.60
SMALL = 0.01  # square metres in plan
#: What can stand in the way of a door or window. Floors, paving and lamps cannot.
BLOCKING = (
    C.STAIR_WALL, C.STAIR_ROOF, C.STAIR, C.GLAZING, C.PORCH_ROOF, C.PIER, C.BOUNDARY_WALL, C.GATE,
)  # fmt: skip


def plan_of(block: Block):
    return to_shapely(block.outline) if block.outline else MultiPoint([p[:2] for p in block.points]).convex_hull


def _box(e: ProposedElement) -> tuple[float, float, float, float]:
    boxes = [plan_of(b).bounds for b in e.blocks]
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def mapping(ctx: Context) -> list[Finding]:
    """Check 2, design: every element has a defined finish."""
    materials = {m.material_id for m in ctx.concept.materials}
    out = [
        fail("MATERIAL_UNKNOWN", f"{e.element_id} uses a material that is not defined.", [e.element_id])
        for e in ctx.concept.elements if e.material_id not in materials
    ]  # fmt: skip
    columns = {c.column_id for f in ctx.uabm.floors for c in f.columns}
    for cid, material in ctx.concept.column_finishes.items():
        if cid not in columns or material not in materials:
            out.append(fail("MATERIAL_UNKNOWN", f"{cid} has a finish that does not fit the plan or the design.", [cid]))
    return out


def built_as_planned(ctx: Context) -> list[Finding]:
    """Check 2, model: each element is there, no larger than planned, and nothing else is."""
    out = []
    measured = {c.component_id: c for c in ctx.model.components}
    planned = {e.element_id: e for e in ctx.concept.elements}
    for eid, e in planned.items():
        c = measured.get(eid)
        if c is None:
            out.append(fail("ELEMENT_MISSING", f"{eid} is in the design but not in the model.", [eid]))
            continue
        z0, z1 = e.span
        if c.component_type != e.component_type:
            out.append(fail("ELEMENT_CHANGED", f"{eid} was built as something else.", [eid], e.component_type,
                            c.component_type))  # fmt: skip
        if c.bounds_min[2] < z0 - 0.02 or abs(c.bounds_max[2] - z1) > 0.05:
            out.append(fail("ELEMENT_WRONG_HEIGHT", f"{eid} was built at the wrong height.", [eid],
                            [round(z0, 3), round(z1, 3)], [round(c.bounds_min[2], 3), round(c.bounds_max[2], 3)]))  # fmt: skip
        x0, y0, x1, y1 = _box(e)
        if c.bounds_min[0] < x0 - 0.02 or c.bounds_min[1] < y0 - 0.02 or c.bounds_max[0] > x1 + 0.02 or c.bounds_max[1] > y1 + 0.02:
            out.append(fail("ELEMENT_MOVED", f"{eid} reaches beyond its place in the design.", [eid]))
    known = set(planned) | {k.component_id for k in ctx.concept.components}
    for cid, c in measured.items():
        if c.component_type in FREE_STANDING | FACADE_ADDITIONS and cid not in known:
            out.append(fail("ELEMENT_UNPLANNED", f"{cid} is in the model but not in the approved design.", [cid]))
    return out


def openings_clear(ctx: Context) -> list[Finding]:
    """Check 1, design: nothing stands in front of a drawn door or window."""
    out = []
    openings = ctx.uabm.openings()
    solid = [
        (e, plan_of(b), *b.span) for e in ctx.concept.elements for b in e.blocks
        if e.component_type in BLOCKING or e.component_type in (C.CLADDING, C.SCREEN, C.PARAPET, C.CANOPY)
    ]  # fmt: skip
    for f in ctx.uabm.facades:
        for oid in f.opening_ids:
            o = openings[oid]
            u0, u1 = on_path(f.path, o.center, o.width)
            z0, z1 = ctx.uabm.opening_span(oid)
            front = strip_on_path(f.path, u0 + 0.01, u1 - 0.01, 0.0, CLEAR_DISTANCE)
            for e, plan, low, high in solid:
                up = min(high, z1) - max(low, z0)
                if up <= 0.02 * (z1 - z0):
                    continue
                area = plan.intersection(front).area
                if area > 0.02 * front.area:
                    out.append(fail("OPENING_COVERED", f"{e.element_id} stands in front of {o.tag or oid}.",
                                    [oid, e.element_id], 0.0, round(area / front.area, 3)))  # fmt: skip
                    break
    return out


def outside_the_house(ctx: Context) -> list[Finding]:
    """Checks 5 and 7, design: elements stay out of the house, its open spaces and its facade parts."""
    out = []
    facades = {f.facade_id: f for f in ctx.uabm.facades}
    parts = []
    for k in ctx.concept.components:
        f = facades.get(k.facade_id)
        if f is not None and min(f.length, k.u_end) - max(0.0, k.u_start) > 0.001:
            parts.append((k, strip_on_path(f.path, max(0.0, k.u_start), min(f.length, k.u_end), k.offset, k.offset + k.projection)))
    for e in ctx.concept.elements:
        inside, clash = 0.0, None
        for b in e.blocks:
            plan, (z0, z1) = plan_of(b), b.span
            if e.group == "SETTING":
                body = list(ctx.footprints.values())
            else:
                body = [ctx.footprints[i] for i, (lo, hi) in ctx.solid_spans.items() if lo < z1 - 0.01 and hi > z0 + 0.01]
            if body:
                inside = max(inside, unary_union(body).intersection(plan).area)
            clash = clash or next(
                (k for k, p in parts if k.z_bottom < z1 - 0.001 and k.z_top > z0 + 0.001 and p.intersection(plan).area > SMALL),
                None,
            )
        if inside > SMALL:
            out.append(fail("ELEMENT_IN_BUILDING", f"{e.element_id} runs into the house.", [e.element_id], 0.0, round(inside, 3)))
        if clash is not None:
            out.append(fail("ELEMENTS_COLLIDE", f"{e.element_id} and {clash.component_id} overlap.",
                            [e.element_id, clash.component_id]))  # fmt: skip
    return out


def voids_open(ctx: Context) -> list[Finding]:
    """Check 5, design: a courtyard or shaft is not built over."""
    voids = [(v.void_id, to_shapely(v.boundary)) for f in ctx.uabm.floors for v in f.voids if v.open_to_sky]
    voids += [(f.floor_id, to_shapely(type(p)(exterior=h))) for f in ctx.uabm.floors for p in f.footprint for h in p.holes]
    out = []
    for e in ctx.concept.elements:
        for vid, area in voids:
            hit = max(plan_of(b).intersection(area).area for b in e.blocks)
            if hit > 0.05:
                out.append(fail("VOID_COVERED", f"{e.element_id} covers {hit:.1f} m² of an open space.", [vid, e.element_id],
                                0.0, round(hit, 3), critical=True))  # fmt: skip
    return out


def within_reason(ctx: Context) -> list[Finding]:
    """Check 4, design: no hidden storeys. A tower encloses a drawn stair; a portico stands on drawn columns."""
    out = []
    highest = max(t for _, t in ctx.spans.values())
    stairs = {s.stair_id: to_shapely(s.boundary) for f in ctx.uabm.floors for s in f.stairs}
    columns = {c.column_id: to_shapely(c.boundary) for f in ctx.uabm.floors for c in f.columns}
    walls = {w.wall_id: wall_strip(w) for f in ctx.uabm.floors for w in f.walls if w.wall_type is WallType.UNKNOWN}
    house = unary_union(list(ctx.footprints.values()))
    for e in ctx.concept.elements:
        top = e.span[1]
        if e.group == "SETTING":
            if top > SETTING_HEIGHT:
                out.append(fail("SETTING_TOO_TALL", f"{e.element_id} is {top:.2f} m high, too tall for a boundary.",
                                [e.element_id], SETTING_HEIGHT, round(top, 3)))  # fmt: skip
            continue
        tower = e.group == "STAIR_TOWER"
        shapes = stairs if tower else columns
        drawn = [shapes[i] for i in e.source_ids if i in shapes]
        limit = highest + (TOWER_ABOVE_ROOF if tower else PORCH_ABOVE_ROOF)
        if not drawn:
            what = "stair" if tower else "column"
            out.append(fail("ELEMENT_WITHOUT_REASON", f"{e.element_id} is not based on a {what} in the plan.", [e.element_id],
                            critical=True))  # fmt: skip
            continue
        if top > limit + ctx.tol.level:
            out.append(fail("FLOOR_INVENTED", f"{e.element_id} rises {top - highest:.2f} m above the house.", [e.element_id],
                            round(limit, 3), round(top, 3), critical=True))  # fmt: skip
        if tower:
            stair = unary_union(drawn)
            beside = [walls[i] for i in e.source_ids if i in walls and walls[i].distance(stair) < TOWER_BEYOND_STAIR]
            room = unary_union([stair.buffer(TOWER_BEYOND_STAIR), *beside]).envelope.buffer(TOWER_BEYOND_WALLS, join_style="mitre")
        else:
            room = unary_union([*drawn, house]).convex_hull.buffer(PORCH_BEYOND_COLUMNS, join_style="mitre")
        beyond = unary_union([plan_of(b) for b in e.blocks]).difference(room).area
        if beyond > 0.05:
            out.append(fail("ELEMENT_TOO_LARGE", f"{e.element_id} covers {beyond:.1f} m² more than the plan gives reason for.",
                            [e.element_id], 0.0, round(beyond, 3), critical=True))  # fmt: skip
    return out


def declared(ctx: Context) -> list[Finding]:
    """Checks 9 and 10, design: each element says what it is based on and hangs on an open assumption."""
    out = []
    u = ctx.uabm
    known = set(u.walls()) | {s.stair_id for f in u.floors for s in f.stairs} | {c.column_id for f in u.floors for c in f.columns}
    listed = {a.assumption_id: a for a in ctx.concept.assumptions}
    floors = {f.floor_id for f in u.floors}
    for e in ctx.concept.elements:
        if e.origin_type is not OriginType.PROPOSED:
            out.append(fail("ORIGIN_WRONG", f"{e.element_id} is a proposal but is marked {e.origin_type}.", [e.element_id],
                            "PROPOSED", e.origin_type))  # fmt: skip
        lost = [i for i in e.source_ids if i not in known]
        if lost or (e.floor_id is not None and e.floor_id not in floors):
            out.append(fail("SOURCE_MISSING", f"{e.element_id} names parts that are not in the plan.", [e.element_id, *lost]))
        a = listed.get(e.assumption_id)
        if a is None or not a.critical:
            out.append(fail("ASSUMPTION_HIDDEN", f"{e.element_id} is a proposal that the design does not list for approval.",
                            [e.element_id]))  # fmt: skip
    return out


__all__ = [
    "BLOCKING", "built_as_planned", "declared", "mapping", "openings_clear", "outside_the_house", "plan_of",
    "voids_open", "within_reason",
]  # fmt: skip

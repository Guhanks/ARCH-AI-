"""Proposed facade elements, built in facade coordinates."""

from __future__ import annotations

import math

from architecture_engine.facade import opening_range
from architecture_engine.massing import floor_span
from geometry_engine.kernel.model import Assembly, Part
from geometry_engine.kernel.solids import prism, ribbon, union
from shared.contracts.building import UABM, FacadeSegment
from shared.contracts.concept import ExteriorConcept, FacadeComponent
from shared.enums import ComponentType as C
from shared.plan_geometry import angle_of

WRAP = {C.BAND, C.CLADDING}


def build_additions(asm: Assembly, uabm: UABM, concept: ExteriorConcept) -> None:
    facades = {f.facade_id: f for f in uabm.facades}
    # Larger pieces first, so small overlaps at corners are cut from the smaller one.
    order = [C.STEPS, C.BALCONY, C.PORTAL, C.CANOPY, C.BAND, C.CLADDING, C.FIN, C.SUNSHADE, C.SCREEN, C.RAILING]
    for k in sorted(concept.components, key=lambda k: (order.index(k.component_type), k.component_id)):
        f = facades[k.facade_id]
        solid = _build(uabm, concept, f, k)
        asm.add(
            Part(k.component_id, k.component_type, k.component_type.replace("_", " ").title(), solid, k.material_id,
                 k.origin_type, k.component_id, f.floor_id, f.facade_id, k.host_opening_id)
        )  # fmt: skip


def _build(uabm: UABM, concept: ExteriorConcept, f: FacadeSegment, k: FacadeComponent):
    near, far = k.offset, k.offset + k.projection
    if k.component_type is C.PORTAL:
        return _portal(uabm, f, k)
    if k.component_type is C.SCREEN:
        return _screen(f, k)
    if k.component_type is C.RAILING:
        return _railing(f, k)
    if k.component_type is C.STEPS:
        return _steps(f, k)
    solid = prism(ribbon(f.path, k.u_start, k.u_end, near, far), k.z_bottom, k.z_top)
    if k.component_type in WRAP and k.u_end > f.length - 0.001:
        corner = _corner(uabm, concept, f, k)
        if corner is not None:
            solid = solid + corner
    return solid


def _corner(uabm: UABM, concept, f: FacadeSegment, k: FacadeComponent):
    """Fill the small square left where the same trim continues round an outside corner."""
    after = next(
        (g for g in uabm.facades if g.floor_id == f.floor_id and math.dist(g.path[0], f.path[-1]) < 0.01), None
    )
    if after is None:
        return None
    continues = any(
        o.component_type is k.component_type and o.facade_id == after.facade_id and o.u_start < 0.001
        and abs(o.z_top - k.z_top) < 0.01
        for o in concept.components
    )  # fmt: skip
    turn = (angle_of(after.path[0], after.path[1]) - angle_of(f.path[-2], f.path[-1]) + 180) % 360 - 180
    if not continues or not 20 < turn < 120:
        return None
    p = f.path[-1]
    d = k.projection
    a = math.radians(angle_of(f.path[-2], p) - 90)
    b = math.radians(angle_of(p, after.path[1]) - 90)
    m = (a + math.radians(turn) / 2, d / math.cos(math.radians(turn) / 2))
    from shapely.geometry import Polygon

    square = Polygon(
        [
            p,
            (p[0] + d * math.cos(a), p[1] + d * math.sin(a)),
            (p[0] + m[1] * math.cos(m[0]), p[1] + m[1] * math.sin(m[0])),
            (p[0] + d * math.cos(b), p[1] + d * math.sin(b)),
        ]
    )
    return prism(square, k.z_bottom, k.z_top)


def _portal(uabm: UABM, f: FacadeSegment, k: FacadeComponent):
    solid = prism(ribbon(f.path, k.u_start, k.u_end, k.offset, k.offset + k.projection), k.z_bottom, k.z_top)
    o = uabm.openings()[k.host_opening_id]
    base, _ = floor_span(uabm, uabm.floor(f.floor_id))
    _, head = uabm.opening_span(o.opening_id)
    u0, u1 = opening_range(f, o.center, o.width)
    hole = ribbon(f.path, u0, u1, k.offset - 0.05, k.offset + k.projection + 0.05)
    return solid - prism(hole, min(k.z_bottom, base) - 0.05, head)


def _screen(f: FacadeSegment, k: FacadeComponent):
    near, far = k.offset, k.offset + k.projection
    slat, gap = 0.045, k.slat_spacing or 0.12
    n = max(1, int((k.u_end - k.u_start - slat) // gap))
    step = (k.u_end - k.u_start - slat) / n
    solids = [
        prism(ribbon(f.path, k.u_start + i * step, k.u_start + i * step + slat, near, far), k.z_bottom, k.z_top)
        for i in range(n + 1)
    ]
    for z in (k.z_bottom, (k.z_bottom + k.z_top) / 2 - 0.02, k.z_top - 0.04):
        # Rails reach back to the wall so the screen is fixed to something.
        solids.append(prism(ribbon(f.path, k.u_start, k.u_end, 0.0, near + 0.02), z, z + 0.04))
    return union(solids)


def _steps(f: FacadeSegment, k: FacadeComponent):
    risers = max(1, math.ceil((k.z_top - k.z_bottom) / 0.17 - 1e-9))
    rise = (k.z_top - k.z_bottom) / risers
    tread = 0.30
    landing = k.projection - tread * (risers - 1)
    blocks = [
        prism(ribbon(f.path, k.u_start, k.u_end, k.offset, k.offset + landing + tread * i),
              k.z_bottom, k.z_top - rise * i)
        for i in range(risers)
    ]  # fmt: skip
    return union(blocks)


def _railing(f: FacadeSegment, k: FacadeComponent):
    depth, bar = k.projection, 0.02
    edge = 0.05
    rails = []
    for z0, z1 in ((k.z_top - 0.05, k.z_top), (k.z_bottom + 0.08, k.z_bottom + 0.11)):
        rails += [
            prism(ribbon(f.path, k.u_start, k.u_end, depth - edge, depth), z0, z1),
            prism(ribbon(f.path, k.u_start, k.u_start + edge, 0.0, depth), z0, z1),
            prism(ribbon(f.path, k.u_end - edge, k.u_end, 0.0, depth), z0, z1),
        ]
    bars = []
    count = max(2, math.ceil((k.u_end - k.u_start) / 0.11))
    for i in range(count + 1):
        u = k.u_start + edge / 2 + i * (k.u_end - k.u_start - edge) / count
        bars.append(prism(ribbon(f.path, u - bar / 2, u + bar / 2, depth - 0.035, depth - 0.015), k.z_bottom, k.z_top))
    count = max(1, math.ceil(depth / 0.11))
    for u in (k.u_start + edge / 2, k.u_end - edge / 2):
        for i in range(count):
            d = 0.01 + i * (depth - 0.06) / count
            bars.append(prism(ribbon(f.path, u - bar / 2, u + bar / 2, d, d + bar), k.z_bottom, k.z_top))
    return union([*rails, *bars])

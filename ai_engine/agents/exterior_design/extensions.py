"""What stands in front of the house: a stair tower, a portico, and the setting around them.

The tower and the portico start from parts the plan shows (a stair, walls and columns drawn outside
the house). The plan gives no heights for them, so each hangs on an assumption the user must approve.
Nothing here changes the house. Positions are in :class:`Frame` coordinates, metres.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

from shapely import set_precision
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from ai_engine.agents.exterior_design.styles import GLASS, LAMP, METAL, PLINTH, SETTING, Style
from architecture_engine.facade import opening_range
from architecture_engine.massing import floor_span, outdoor_columns, outdoor_parts, sits_on_ground
from drawing_engine.detection.text_rules import OPEN_AREA_RX
from shared.contracts.building import UABM, FloorPlan
from shared.contracts.common import Assumption
from shared.contracts.concept import Block, DesignPreferences, ExteriorConcept, ProposedElement
from shared.enums import ComponentType as C
from shared.enums import FacadeSide, RoofType
from shared.plan_geometry import Frame, from_shapely, polygons, strip_on_path, to_shapely, union_of, wall_strip

WALL = 0.15
SLAB = 0.15
HEADROOM = 2.40  # above the roof, inside the tower
CROWN = 0.55  # tower wall above its own roof
DOOR = 2.10
RISER = 0.17
TREAD = 0.30
MAX_PORCH = 4.0  # columns farther out than this belong to something else
GUARD = 1.10
FRONT_YARD = 3.0


@dataclass
class Tower:
    floor_id: str
    plan: BaseGeometry  # with the back wall that stands on the house roof
    edge: float  # u of the face where people come in and go out
    right: bool  # that face looks to the right
    lap: float  # u where the portico's fascia starts to pass in front of the tower
    flight: float
    top: float


@dataclass
class Porch:
    floor_id: str
    plan: BaseGeometry  # the roof
    region: BaseGeometry  # the floor below it
    u: tuple[float, float]
    v: float
    walls: set[str] = field(default_factory=set)  # facades under its roof


class Extensions:
    def __init__(self, uabm: UABM, style: Style, prefs: DesignPreferences, concept: ExteriorConcept) -> None:
        self.u, self.s, self.p, self.c = uabm, style, prefs, concept
        self.frame = Frame(uabm.orientation.front_direction)
        self.house = unary_union([union_of(f.footprint) for f in uabm.floors])
        self.tower: Tower | None = None
        self.porch: Porch | None = None
        self.flat = style.modern and (prefs.roof_type or style.roof_type) is RoofType.FLAT
        self._solid: list[tuple[BaseGeometry, float, float]] = []

    # -- pieces ----------------------------------------------------------
    def _box(self, u0, v0, u1, v1, z0, z1) -> Block:
        u0, u1 = sorted((u0, u1))
        v0, v1 = sorted((v0, v1))
        return Block(outline=from_shapely(self.frame.rect(u0, v0, u1, v1)), z_bottom=round(z0, 4), z_top=round(z1, 4))

    def _shape(self, geom: BaseGeometry, z0, z1) -> list[Block]:
        return [Block(outline=from_shapely(p), z_bottom=round(z0, 4), z_top=round(z1, 4))
                for p in polygons(set_precision(geom, 1e-4).simplify(5e-4), 1e-3)]  # fmt: skip

    def _hull(self, corners: Iterable[tuple[float, float, float]]) -> Block:
        return Block(points=[(*(round(c, 5) for c in self.frame.xy(u, v)), round(z, 5)) for u, v, z in corners])

    def _put(self, group, kind, eid, name, material, blocks, why="", cuts=(), floor=None, sources=()) -> None:
        blocks = [b for b in blocks if b is not None]
        if not blocks:
            return
        e = ProposedElement(
            element_id=eid, component_type=kind, group=group, name=name, blocks=blocks, cuts=list(cuts),
            material_id=material.material_id, floor_id=floor, source_ids=list(sources),
            assumption_id={"STAIR_TOWER": "A-TOWER", "PORCH": "A-PORCH", "SETTING": "A-SETTING"}[group]
            + (f"-{floor}" if floor else ""),
            rationale=why,
        )  # fmt: skip
        self.c.elements.append(e)
        if self.c.material(e.material_id) is None:
            self.c.materials.append(material)
        if group != "SETTING":
            for b in blocks:
                plan = to_shapely(b.outline) if b.outline else Polygon([p[:2] for p in b.points]).convex_hull
                self._solid.append((plan, *b.span))

    def hits(self, plan: BaseGeometry, z0: float, z1: float) -> bool:
        """Whether something on a wall would run into the tower or the portico."""
        return any(
            z0 < b - 0.001 and z1 > a + 0.001 and s.intersection(plan).area > 0.001 for s, a, b in self._solid
        )

    def _glazing(self, group, eid, name, box, at, cols, rows, why, **more) -> None:
        """A grid window. ``box(a0, a1, near, far, z0, z1)`` places a piece in the wall; ``at`` is (a0, a1, z0, z1)."""
        a0, a1, z0, z1 = at
        edge, bar = 0.05, 0.035
        bars = [box(a0, a1, 0, 1, z0, z0 + edge), box(a0, a1, 0, 1, z1 - edge, z1),
                box(a0, a0 + edge, 0, 1, z0, z1), box(a1 - edge, a1, 0, 1, z0, z1)]  # fmt: skip
        for i in range(1, cols):
            m = a0 + i * (a1 - a0) / cols
            bars.append(box(m - bar / 2, m + bar / 2, 0, 1, z0, z1))
        for i in range(1, rows):
            m = z0 + i * (z1 - z0) / rows
            bars.append(box(a0, a1, 0, 1, m - bar / 2, m + bar / 2))
        self._put(group, C.GLAZING, eid, f"{name} frame", self.s.frame, bars, why, **more)
        self._put(group, C.GLAZING, f"{eid}-GLASS", f"{name} glass", GLASS, [box(a0, a1, 0.42, 0.58, z0, z1)], why, **more)

    # -- stair tower -----------------------------------------------------
    def build_tower(self, floor: FloorPlan) -> bool:
        """Enclose a dog-leg stair drawn against the front of a house whose roof it must reach."""
        if not (self.flat and self.s.stone and self.p.stair_tower and sits_on_ground(self.u, floor)):
            return False
        if any(f.level_index > floor.level_index for f in self.u.floors):
            return False  # it climbs to a storey, not to the roof
        stairs, walls = outdoor_parts(floor)
        for stair in stairs:
            if self._tower_around(floor, stair, walls):
                return True
        return False

    def _front_line(self, floor, u0, u1, limit) -> float | None:
        """How far forward the house comes behind a stretch, if it backs most of it with one straight wall."""
        backing: dict[float, float] = {}
        for f in self.u.facades:
            if f.floor_id != floor.floor_id or f.side is not FacadeSide.FRONT or f.is_curved:
                continue
            (a, va), (b, vb) = (self.frame.uv(f.path[i]) for i in (0, -1))
            shared = min(u1, max(a, b)) - max(u0, min(a, b))
            if abs(va - vb) < 0.02 and shared > 0 and va <= limit:
                backing[round(va, 3)] = backing.get(round(va, 3), 0.0) + shared
        if not backing:
            return None
        v = max(backing)
        return v if backing[v] >= 0.6 * (u1 - u0) else None

    def _tower_around(self, floor, stair, walls) -> bool:  # noqa: PLR0915 - one building, told in order
        base, top = floor_span(self.u, floor)
        su0, _, su1, sv1 = self.frame.bounds(to_shapely(stair.boundary))
        back = self._front_line(floor, su0, su1, self.frame.bounds(to_shapely(stair.boundary))[1] + 0.35)
        if back is None:
            return False
        w = (sv1 - back) / 2
        if not 0.75 <= w <= 1.6 or su1 - su0 < 1.5:
            return False  # not two flights side by side
        reach = self.frame.rect(su0 - w - 0.5, back - 0.3, su1 + w + 0.5, sv1 + 0.4)
        near = [x for x in walls if wall_strip(x).intersects(reach)]
        spans = [self.frame.bounds(wall_strip(x)) for x in near]
        e0, e1 = min([su0, *(s[0] for s in spans)]), max([su1, *(s[2] for s in spans)])
        front = max([sv1, *(s[3] for s in spans if s[3] < sv1 + 0.5)])
        front = max(front, sv1 + 0.10)
        entry = self.u.openings().get(self.u.reasoning.main_entrance_id or "")
        left, right = su0 - e0, e1 - su1
        if max(left, right) >= 0.7:
            opens_right = left > right
        else:  # the landing is part of the drawn outline: put it away from the entrance
            opens_right = entry is None or self.frame.uv(entry.center)[0] > (su0 + su1) / 2
            su0, su1 = (su0 + w, su1) if opens_right else (su0, su1 - w)
            if su1 - su0 < 1.5:
                return False
        e0, e1 = (e0, max(e1, su1 + WALL)) if opens_right else (min(e0, su0 - WALL), e1)
        length, depth = e1 - e0, front - back
        plan = self.frame.rect(e0, back, e1, front)
        if self.house.intersection(plan).area > 0.05 or self._behind(plan):
            return False

        def box(a0, b0, a1, b1, z0, z1) -> Block:
            """``a`` runs from the landing towards the door, ``b`` from the road towards the house."""
            u0, u1 = (e0 + a0, e0 + a1) if opens_right else (e1 - a0, e1 - a1)
            return self._box(u0, front - b0, u1, front - b1, z0, z1)

        s0, s1 = (su0 - e0, su1 - e0) if opens_right else (e1 - su1, e1 - su0)
        inner = depth - 2 * w  # thickness of the front wall
        ceiling, crown = top + HEADROOM, top + HEADROOM + SLAB + CROWN
        behind = self.frame.rect(e0, back - WALL, e1, back)
        shafts = [
            to_shapely(c.boundary) for c in outdoor_columns(floor) if to_shapely(c.boundary).intersects(plan.buffer(-0.02))
        ]
        far = length  # where the portico's fascia begins to pass in front
        for x in shafts:
            q = self.frame.bounds(x)
            a = q[0] - e0 if opens_right else e1 - q[2]
            if a > length / 2 and q[3] > front - 0.3:
                far = min(far, a)
        ids = [stair.stair_id, *(x.wall_id for x in near)]
        own = {"floor": floor.floor_id, "sources": ids}
        why = "Encloses the stair drawn in front of the house and brings it up to the roof."

        def put(kind, key, name, material, blocks, reason=why, cuts=()):
            self._put("STAIR_TOWER", kind, f"{kind}-T-{key}", name, material, blocks, reason, cuts, **own)

        s = self.s
        # windows in the front wall
        band, strip = min(0.42, 0.11 * length), 0.20
        a0, a1 = band + strip, min(far, length - 0.10)
        free = a1 - a0
        z0, z1 = base + 1.30, ceiling - 0.70
        ring, gap = 0.09, 0.06 * free
        windows: list[tuple[str, str, tuple[float, float, float, float], int, int]] = []
        small = free >= 2.0
        wide = min(1.9, max(0.8, 0.48 * free))
        begin = a0 + gap + (0.60 + gap if small else 0.0)
        windows.append(("MAIN", "Stair window", (begin + ring, begin + wide - ring, z0 + ring, z1 - ring), 4, 5))
        if small:
            x0, x1 = a0 + gap + ring, a0 + gap + 0.60 - ring
            windows.append(("UPPER", "Small stair window", (x0, x1, z1 - 0.60 + ring, z1 - ring), 2, 2))
            windows.append(("LOWER", "Small stair window", (x0, x1, z0 + 0.95 + ring, z0 + 1.55 - ring), 2, 2))
        holes = [box(a, -0.05, b, inner + 0.05, lo, hi) for *_, (a, b, lo, hi), _, _ in windows]

        # walls: front, landing side, door side, and the back above the house roof
        put(C.STAIR_WALL, "FRONT", "Stair tower front wall", s.stone, [box(0, 0, length, inner, 0, crown)], cuts=holes)
        put(C.STAIR_WALL, "LANDING", "Stair tower side wall", s.dark, [box(0, inner, WALL, depth, 0, crown)])
        entry_head = min(base + DOOR, top - 0.65)
        ways = [box(length - WALL - 0.05, inner, length + 0.05, inner + w, base, entry_head),
                box(length - WALL - 0.05, depth - w + 0.06, length + 0.05, depth - 0.06, top, top + DOOR)]  # fmt: skip
        put(C.STAIR_WALL, "DOOR", "Stair tower side wall", s.stone, [box(length - WALL, inner, length, depth, 0, crown)],
            cuts=ways)  # fmt: skip
        open_back = behind.difference(self.house.buffer(0.001))
        put(C.STAIR_WALL, "BACK", "Stair tower back wall", s.primary,
            [*self._shape(behind, top, crown), *self._shape(open_back, 0, top)])  # fmt: skip
        put(C.STAIR_ROOF, "ROOF", "Stair tower roof", s.roof, [box(WALL, inner, length - WALL, depth, ceiling, ceiling + SLAB)])
        whole = self.frame.rect(e0, back - WALL, e1, front)
        rim = whole.buffer(0.03, join_style="mitre").difference(whole.buffer(-WALL, join_style="mitre"))
        put(C.COPING, "COPING", "Stair tower coping", s.trim, self._shape(rim, crown, crown + 0.05))

        # stair: two flights and a landing
        count = 2 * round(((stair.tread_count or 0) - 1) / 2)
        if not count or not 0.13 <= (top - base) / count <= 0.19:
            count = 2 * math.ceil((top - base) / 2 / RISER)
        rise, half = (top - base) / count, count // 2
        going = (s1 - s0) / (half - 1)
        middle = base + half * rise
        steps = [box(WALL, inner, s0, depth, middle - 0.15, middle),
                 box(s1, depth - w, length - WALL, depth, top - 0.15, top)]  # fmt: skip
        for i in range(half - 1):  # a finger's width between the flights keeps them separate bodies
            z = base + (i + 1) * rise
            steps.append(box(s1 - (i + 1) * going, inner, s1 - i * going, inner + w - 0.01, max(base, z - rise - 0.12), z))
            z = middle + (i + 1) * rise
            steps.append(box(s0 + i * going, depth - w + 0.01, s0 + (i + 1) * going, depth, z - rise - 0.12, z))
        put(C.STAIR, "FLOOR", "Stair hall floor", PLINTH, [box(WALL, inner, length - WALL, depth, 0, base)])
        put(C.STAIR, "FLIGHTS", f"Stair, {count} risers", s.concrete, steps)
        rails = []

        def rail(a_from, z_from, a_to, z_to, b, up, size) -> None:
            pts = [(a, b + k, z + up + h) for a, z in ((a_from, z_from), (a_to, z_to)) for k in (0, 0.035) for h in (0, size)]
            rails.append(self._hull((e0 + a if opens_right else e1 - a, front - k, z) for a, k, z in pts))

        for up, size in ((0.90, 0.05), (0.68, 0.02), (0.46, 0.02), (0.24, 0.02)):
            rail(s0 + 0.05, middle + rise, s1 - 0.05, top, depth - w + 0.03, up, size)
            rail(s0 + 0.05, middle, s1 - 0.05, base + rise, depth - w - 0.065, up, size)
        for i in range(0, half - 1, 2):
            a = s0 + (i + 0.5) * going
            z = middle + (i + 1) * rise
            rails.append(box(a - 0.015, depth - w + 0.03, a + 0.015, depth - w + 0.065, z - 0.02, z + 0.90))
        put(C.RAILING, "RAIL", "Stair handrail", METAL, rails)

        # glass
        for key, name, at, cols, rows in windows:
            self._glazing(
                "STAIR_TOWER", f"GLAZING-T-{key}", name,
                lambda a, b, n, f, lo, hi: box(a, inner - 0.04 - 0.06 * f, b, inner - 0.04 - 0.06 * n, lo, hi),
                at, cols, rows, "Lights the stair and shows it to the road.", **own,
            )  # fmt: skip
            a, b, lo, hi = at
            put(C.CLADDING, f"SURROUND-{key}", "Window surround", s.dark,
                [box(a - ring, -0.07, b + ring, 0, lo - ring, hi + ring)], "Frames the window in dark stone.",
                [box(a, -0.10, b, 0.01, lo, hi)])  # fmt: skip
        b0, b1 = depth - w + 0.06, depth - 0.06
        self._glazing(
            "STAIR_TOWER", "GLAZING-T-DOOR", "Terrace door",
            lambda a, b, n, f, lo, hi: box(length - 0.10 + 0.05 * n, a, length - 0.10 + 0.05 * f, b, lo, hi),
            (b0, b1, top, top + DOOR), 1, 3, "Lets people out onto the roof.", **own,
        )  # fmt: skip

        # finishes: a dark stone corner and crown, with a timber line inside it
        line = ceiling + 0.13
        put(C.CLADDING, "STONE", "Dark stone edge", s.dark,
            [box(0, -0.04, band, 0, 0, crown), box(band, -0.04, length, 0, line + 0.22, crown)],
            "A dark edge gives the tall wall a clear outline.")  # fmt: skip
        put(C.CLADDING, "TIMBER", "Timber edge", s.accent, [box(band, -0.25, band + strip, 0, 0, line)],
            "A line of timber leads the eye up and over the terrace door.")  # fmt: skip
        put(C.CANOPY, "CANOPY", "Timber canopy over the terrace door", s.accent,
            [box(band, -0.40, length + 0.75, 0, line, line + 0.22), box(length, 0, length + 0.75, depth, line, line + 0.22)],
            "Shelters the door to the roof terrace.")  # fmt: skip
        spots = [(a, -0.20) for a in (begin - gap / 2, begin + wide + gap)] + [
            (length + 0.40, b) for b in (0.25 * depth, 0.75 * depth)
        ]
        put(C.LIGHT, "DOWN", "Downlights", LAMP, [box(a - 0.05, b - 0.05, a + 0.05, b + 0.05, line - 0.012, line) for a, b in spots],
            "Light the tall wall and the terrace door in the evening.")  # fmt: skip
        if small:
            x, z = (x0 + x1) / 2, (z0 + 1.55 + z1 - 0.60) / 2
            put(C.LIGHT, "WALL", "Wall light", METAL, [box(x - 0.07, -0.10, x + 0.07, 0, z - 0.09, z + 0.09)])
            put(C.LIGHT, "WALL-GLOW", "Wall light glow", LAMP,
                [box(x - 0.05, -0.08, x + 0.05, -0.02, z - 0.10, z - 0.09), box(x - 0.05, -0.08, x + 0.05, -0.02, z + 0.09, z + 0.10)])  # fmt: skip
        self.tower = Tower(
            floor.floor_id, plan.union(behind), e1 if opens_right else e0, opens_right,
            e0 + far if opens_right else e1 - far, w, crown + 0.05,
        )  # fmt: skip
        extra = f" and {len(near)} wall{'s' if len(near) > 1 else ''}" if near else ""
        self.c.assumptions.append(
            Assumption(
                assumption_id=f"A-TOWER-{floor.floor_id}", critical=True, element_ids=ids,
                statement=f"The plan shows a stair{extra} in front of the house, without heights. A stair tower "
                f"{length:.2f} m wide, {depth:.2f} m deep and {crown + 0.05:.2f} m high is proposed around them, with "
                f"{count} risers up to the roof and new windows. It needs structural review.",
            )
        )  # fmt: skip
        return True

    def _behind(self, plan: BaseGeometry) -> bool:
        """True when a drawn door or window would open into this area."""
        openings = self.u.openings()
        for f in self.u.facades:
            for oid in f.opening_ids:
                u0, u1 = opening_range(f, openings[oid].center, openings[oid].width)
                if strip_on_path(f.path, u0, u1, 0.0, 0.6).intersection(plan).area > 0.01:
                    return True
        return False

    # -- portico ---------------------------------------------------------
    def build_porch(self, floor: FloorPlan) -> bool:  # noqa: PLR0915
        """A flat roof over the columns drawn in front of the house. With a tower it is also a terrace."""
        columns = outdoor_columns(floor) if self.flat and self.s.stone and sits_on_ground(self.u, floor) else []
        if not columns or any(f.level_index > floor.level_index for f in self.u.floors):
            return False
        base, top = floor_span(self.u, floor)
        tower = self.tower if self.tower and self.tower.floor_id == floor.floor_id else None
        boxes = [self.frame.bounds(to_shapely(c.boundary)) for c in columns]
        u0, u1 = min(b[0] for b in boxes), max(b[2] for b in boxes)
        if tower:
            u0, u1 = (tower.edge, max(u1, tower.edge)) if tower.right else (min(u0, tower.edge), tower.edge)
        front = max(b[3] for b in boxes)
        lines = []
        for f in self.u.facades:
            if f.floor_id == floor.floor_id and f.side is FacadeSide.FRONT and not f.is_curved:
                (a, va), (b, vb) = (self.frame.uv(f.path[i]) for i in (0, -1))
                if min(u1, max(a, b)) - max(u0, min(a, b)) > 0.3 and abs(va - vb) < 0.02 and va < front:
                    lines.append((va, f))
        if not lines or u1 - u0 < 1.5:
            return False
        back = min(v for v, _ in lines)
        if not 1.0 <= front - back <= MAX_PORCH:
            return False
        solid = self.house if tower is None else self.house.union(tower.plan)
        space = polygons(self.frame.rect(u0, back, u1, front).difference(solid.buffer(0.0005, join_style="mitre")), 0.2)
        region = max(space, key=lambda p: p.area)
        ways = {f.facade_id for _, f in lines}
        openings = self.u.openings()
        heads = [self.u.opening_span(o)[1] for _, f in lines for o in f.opening_ids]
        soffit = max(top - 0.55, *(h + 0.12 for h in heads)) if heads else top - 0.55
        if soffit > top - 0.28:
            return False
        s = self.s
        ids = [c.column_id for c in columns]
        own = {"floor": floor.floor_id, "sources": ids}
        why = f"Covers the entrance on the {len(columns)} column{'s' if len(columns) > 1 else ''} drawn in front of it."

        def put(kind, key, name, material, blocks, reason=why, cuts=()):
            self._put("PORCH", kind, f"{kind}-P-{key}", name, material, blocks, reason, cuts, **own)

        # floor and steps
        risers = math.ceil(base / RISER - 1e-9) if base > 0.05 else 0
        run = (risers - 1) * TREAD if risers else 0.0
        lobby = tower.flight + 0.18 if tower else 0.0  # floor kept in front of the way into the tower
        a0, a1 = (u0 + lobby, u1) if tower is None or tower.right else (u0, u1 - lobby)
        inside = front - back - run >= 1.4 and a1 - a0 >= 1.4
        near, far = (front - run, front) if inside else (front, front + run)
        flight = self.frame.rect(a0, near, a1, far) if run else Polygon()
        if base > 0.02:
            put(C.PORCH_FLOOR, "FLOOR", "Portico floor", s.step, self._shape(region.difference(flight), 0, base))
        if run:
            blocks = [self._box(a0, near, a1, far - i * TREAD, 0, (i + 1) * base / risers) for i in range(risers - 1)]
            put(C.STEPS, "STEPS", f"Entrance steps, {risers} risers", s.step, blocks,
                f"{risers} risers climb {base:.2f} m to the entrance.")  # fmt: skip

        # roof: a slab with a dark edge and a timber ceiling
        lap, over = 0.12, 0.35
        plan = region.union(self.frame.rect(u0, front - 0.02, u1, front + lap))
        if tower is None or not tower.right:
            plan = plan.union(self.frame.rect(u0 - over, back, u0 + 0.01, front + lap))
        if tower is None or tower.right:
            plan = plan.union(self.frame.rect(u1 - 0.01, back, u1 + over, front + lap))
        if tower:
            plan = plan.union(self.frame.rect(tower.lap, front - 0.02, tower.edge, front + lap))
        plan = max(polygons(plan.difference(solid.buffer(0.0005, join_style="mitre"))), key=lambda p: p.area)
        whole = unary_union([solid, plan]).buffer(0.002, join_style="mitre").buffer(-0.002, join_style="mitre")

        def inset(d0: float, d1: float) -> BaseGeometry:
            """A strip along the free edges of the roof, between two distances from them."""
            outer = whole if d0 == 0 else whole.buffer(-d0, join_style="mitre")
            return plan.intersection(outer.difference(whole.buffer(-d1, join_style="mitre"))).buffer(0)

        core = plan.intersection(whole.buffer(-0.06, join_style="mitre"))
        put(C.PORCH_ROOF, "ROOF", "Portico roof", s.concrete, self._shape(core, soffit + 0.03, top))
        put(C.CLADDING, "FASCIA", "Dark stone fascia", s.dark, self._shape(inset(0, 0.06), soffit, top),
            "A deep dark edge draws the roof as one line.")  # fmt: skip
        put(C.CLADDING, "SOFFIT", "Timber ceiling", s.accent, self._shape(core, soffit, soffit + 0.03),
            "Warm timber over the entrance.")  # fmt: skip

        # edge of the terrace
        height = 0.75 if tower else 0.40
        edge0, edge1 = min(u0, tower.lap if tower else u0), max(u1, tower.lap if tower else u1)
        width = edge1 - edge0
        slot = (edge0 + 0.22 * width, edge0 + 0.68 * width, top + 0.17, top + 0.58) if tower and width >= 2.5 else None
        if slot and not tower.right:
            slot = (edge1 - 0.68 * width, edge1 - 0.22 * width, *slot[2:])
        cut = [self._box(slot[0], front - 0.3, slot[1], front + 0.3, slot[2], slot[3])] if slot else []
        put(C.PARAPET, "EDGE", "Terrace wall" if tower else "Portico edge", s.concrete,
            self._shape(inset(0.06, 0.18), top, top + height - 0.08), cuts=cut)  # fmt: skip
        put(C.COPING, "EDGE", "Terrace wall top", s.concrete, self._shape(inset(0, 0.20), top + height - 0.08, top + height))
        if slot:
            self._glazing(
                "PORCH", "GLAZING-P-STRIP", "Glazed strip in the terrace wall",
                lambda a, b, n, f, lo, hi: self._box(a, front - 0.03 + 0.05 * n, b, front - 0.03 + 0.05 * f, lo, hi),
                slot, 5, 2, "Lightens the terrace wall above the entrance.", **own,
            )  # fmt: skip
        if tower:
            rail = top + GUARD
            put(C.RAILING, "GLASS", "Glass guard", GLASS, self._shape(inset(0.114, 0.126), top + height, rail - 0.04),
                "A clear guard keeps the terrace safe and the view open.")  # fmt: skip
            posts = self._shape(inset(0.10, 0.14), rail - 0.04, rail)
            walk = whole.buffer(-0.145, join_style="mitre").boundary.intersection(plan)
            for line in getattr(walk, "geoms", [walk]):
                if line.length < 0.3:
                    continue
                n = max(1, math.ceil(line.length / 1.1))
                for i in range(n + 1):
                    u, v = self.frame.uv(line.interpolate(min(line.length - 0.03, max(0.03, i * line.length / n))).coords[0])
                    posts.append(self._box(u - 0.02, v - 0.02, u + 0.02, v + 0.02, top + height, rail - 0.02))
            put(C.RAILING, "POSTS", "Guard rail and posts", METAL, posts,
                "Holds the glass guard.")  # fmt: skip
            # a slatted screen and a stone pier in front of the way into the tower
            p0, p1 = (u0 + 0.05, u0 + lobby - 0.34) if tower.right else (u1 - lobby + 0.34, u1 - 0.05)
            slats, n = [], max(3, round((p1 - p0) / 0.085))
            for i in range(n):
                x = p0 + (i + 0.5) * (p1 - p0) / n
                slats.append(self._box(x - 0.0225, front - 0.10, x + 0.0225, front - 0.04, base, soffit))
            slats += [self._box(p0, front - 0.115, p1, front - 0.10, z, z + 0.04) for z in (base + 0.1, (base + soffit) / 2, soffit - 0.14)]
            put(C.SCREEN, "SCREEN", "Timber slat screen", s.slat, slats, "Screens the way into the stair from the road.")
            q0, q1 = (u0 + lobby - 0.30, u0 + lobby) if tower.right else (u1 - lobby, u1 - lobby + 0.30)
            put(C.PIER, "PIER", "Dark stone pier", s.dark, [self._box(q0, front - 0.42, q1, front - 0.03, base, soffit)],
                "Ends the screen beside the steps.")  # fmt: skip

        # lights in the ceiling
        spots = []
        for v, n in ((front - 0.45, max(2, round((a1 - a0) / 1.1))), (max(v for v, _ in lines) - 0.0 + 0.45, 0)):
            spots += [(a0 + (i + 0.5) * (a1 - a0) / n, v) for i in range(n)]
        for v, f in lines:
            for oid in f.opening_ids:
                spots.append((self.frame.uv(openings[oid].center)[0], v + 0.55))
        lamps = [self._box(u - 0.05, v - 0.05, u + 0.05, v + 0.05, soffit - 0.012, soffit) for u, v in spots]
        put(C.LIGHT, "DOWN", "Downlights", LAMP, lamps, "Light the entrance in the evening.")

        for c in columns:
            self.c.column_finishes[c.column_id] = s.dark.material_id
        names = [t.text.title() for t in floor.labels if OPEN_AREA_RX.search(t.text.upper()) and "PASSAGE" not in t.text.upper()]
        place = names[0] if names else "covered area"
        count = f"{len(columns)} free-standing column{'s' if len(columns) > 1 else ''}"
        use = "It is also a terrace with a guard." if tower else ""
        self.c.assumptions.append(
            Assumption(
                assumption_id=f"A-PORCH-{floor.floor_id}", critical=True, element_ids=ids,
                statement=f"The plan shows {count} ({place}) but no roof over them. A flat roof {u1 - u0:.2f} m wide and "
                f"up to {front - back:.2f} m deep is proposed. {use + ' ' if use else ''}It needs structural review.",
            )
        )  # fmt: skip
        self.porch = Porch(floor.floor_id, plan.union(flight), region, (a0, a1), front, ways)
        return True

    # -- setting ---------------------------------------------------------
    def build_setting(self) -> None:  # noqa: PLR0915
        """Boundary wall, gate, paving, planting beds and road. For presentation; the plan shows none of it."""
        body = [self.house, *(p for p, *_ in self._solid)]
        for k in self.c.components:
            f = next(f for f in self.u.facades if f.facade_id == k.facade_id)
            body.append(strip_on_path(f.path, k.u_start, k.u_end, k.offset, k.offset + k.projection))
        built = unary_union([b.buffer(0) for b in body])
        built = unary_union([Polygon(p.exterior) for p in polygons(built)])  # courtyards stay as they are
        h0, r0, h1, front = self.frame.bounds(built)
        left = h0 if self.tower and self.tower.right else h0 - 1.0
        right = h1 if self.tower and not self.tower.right else h1 + 1.2
        rear, fence = r0 - 1.0, front + FRONT_YARD
        entry = self.u.openings().get(self.u.reasoning.main_entrance_id or "")
        middle = (h0 + h1) / 2
        aim = sum(self.porch.u) / 2 if self.porch else self.frame.uv(entry.center)[0] if entry else middle
        pier, thick, tall = 0.70, 0.40, 1.50
        opening = min(3.7, right - left - 2 * pier - 0.4)
        if opening < 2.0:
            return
        centre = min(right - pier - opening / 2 - 0.1, max(left + pier + opening / 2 + 0.1, 0.65 * aim + 0.35 * middle))
        g0, g1 = centre - opening / 2, centre + opening / 2
        s, m = self.s, SETTING

        def put(kind, key, name, material, blocks, why="Shows the house as it would stand on its street.", cuts=()):
            self._put("SETTING", kind, f"{kind}-S-{key}", name, material, blocks, why, cuts)

        def clear(geom: BaseGeometry, z0, z1) -> list[Block]:
            return self._shape(geom.difference(built.buffer(0.002, join_style="mitre")), z0, z1)

        rect = self.frame.rect
        # piers: both ends of the plot and both sides of the gate
        starts = [g0 - pier, g1]
        if g0 - pier - left > 1.4:
            starts.append(left)
        if right - g1 - pier > 1.4:
            starts.append(right - pier)
        starts.sort()
        put(C.PIER, "PIERS", "Gate and boundary piers", m["stone"], [self._box(a, fence, a + pier, fence + thick, -0.10, tall) for a in starts])
        put(C.COPING, "CAPS", "Pier caps", s.dark or m["kerb"],
            [self._box(a - 0.03, fence - 0.03, a + pier + 0.03, fence + thick + 0.03, tall, tall + 0.06) for a in starts])  # fmt: skip
        put(C.LIGHT, "WALL", "Wall light", METAL,
            [self._box(a + pier / 2 - 0.09, fence + thick, a + pier / 2 + 0.09, fence + thick + 0.09, 1.02, 1.16) for a in starts])  # fmt: skip
        glow = [
            self._box(a + pier / 2 - 0.07, fence + thick + 0.02, a + pier / 2 + 0.07, fence + thick + 0.07, z, z + 0.01)
            for a in starts for z in (1.01, 1.16)
        ]  # fmt: skip
        put(C.LIGHT, "WALL-GLOW", "Wall light glow", LAMP, glow)
        # low stone wall with a slatted fence between the piers, and plain walls round the plot
        stretches = [(left, g0 - pier), (g1 + pier, right)]
        spans = []
        for a, b in stretches:
            taken = [x for x in starts if a - 0.01 <= x < b - 0.01]
            for x in taken:
                a, b = (x + pier, b) if x - a < 0.01 else (a, x)
            if b - a > 0.15:
                spans.append((a, b))
        put(C.BOUNDARY_WALL, "FRONT", "Front boundary wall", m["stone"],
            [self._box(a, fence + 0.08, b, fence + 0.32, 0, 0.55) for a, b in spans])  # fmt: skip
        put(C.BOUNDARY_WALL, "FENCE", "Slatted fence", METAL,
            [k for a, b in spans if b - a > 0.4 for k in self._slats(a + 0.03, b - 0.03, fence + 0.17, 0.62, 1.38)])  # fmt: skip
        ends = rect(left, front, left + 0.15, fence + 0.05) if left > h0 - 0.5 else rect(left, rear, left + 0.15, fence + 0.05)
        others = rect(right - 0.15, front, right, fence + 0.05) if right < h1 + 0.5 else rect(right - 0.15, rear, right, fence + 0.05)
        walls = unary_union([ends, others, rect(left, rear, right, rear + 0.15)])
        put(C.BOUNDARY_WALL, "PLOT", "Plot wall", m["plaster"], clear(walls, -0.10, 1.5))
        # gate: a closed and a folded leaf on each side, so the way in stands open
        leaf, fold = 0.30 * opening, 0.24 * opening
        for key, hinge, d in (("LEFT", g0, 1), ("RIGHT", g1, -1)):
            line = fence + 0.20
            flat = self._slats(hinge + d * 0.03, hinge + d * leaf, line, 0.06, 1.42)
            t = math.radians(78)
            put(C.GATE, key, f"{key.title()} gate leaf", METAL, flat)
            put(C.GATE, f"{key}-FOLD", f"{key.title()} gate leaf, folded in", METAL,
                self._slats(hinge + d * (leaf + 0.05), None, line - 0.03, 0.06, 1.42, d * math.cos(t), -math.sin(t), fold))  # fmt: skip
        # ground
        kerb = fence + thick + 1.15
        drive = rect(g0 - pier, front - 6.0, right, fence + thick)
        plot = rect(left, rear, right, fence + thick)
        sides = plot.difference(rect(left, front, g0 - pier, fence + thick))
        standing = unary_union([walls, *(rect(a, fence, a + pier, fence + thick) for a in starts),
                                *(rect(a, fence + 0.08, b, fence + 0.32) for a, b in spans)])  # fmt: skip
        put(C.PAVING, "YARD", "Paved forecourt", m["pavers"], clear(unary_union([drive.intersection(plot), sides]).difference(standing), -0.08, 0.0))
        put(C.LAWN, "YARD", "Front garden", m["grass"], clear(rect(left, front - 6.0, g0 - pier, fence + thick).intersection(plot).difference(standing).difference(sides), -0.08, 0.0))
        half = max(16.0, (h1 - h0) / 2 + 9)
        r = 0.55
        verges, kerbs = [], []
        for a, b in ((middle - half, g0 - 0.25), (g1 + 0.25, middle + half)):
            block = rect(a, fence + thick, b, kerb)
            soft = block.buffer(-r).buffer(r).union(rect(a, fence + thick, b, fence + thick + 0.3))
            inner = soft.buffer(-0.14).union(rect(a, fence + thick, b, fence + thick + 0.3).buffer(-0.14).union(rect(a + 0.14, fence + thick, b - 0.14, fence + thick + 0.3)))
            verges.append(inner)
            kerbs.append(soft.difference(inner))
        put(C.LAWN, "VERGE", "Planted verge", m["grass"], [k for g in verges for k in self._shape(g, -0.12, 0.02)])
        put(C.KERB, "KERB", "Kerb", m["kerb"], [k for g in kerbs for k in self._shape(g, -0.16, 0.05)])
        mouth = rect(g0 - 0.9, fence + thick, g1 + 0.9, kerb).difference(unary_union([*verges, *kerbs]).buffer(0.001))
        put(C.PAVING, "MOUTH", "Paved drive", m["pavers"], self._shape(mouth, -0.12, -0.02))
        put(C.ROAD, "ROAD", "Road", m["asphalt"], [self._box(middle - half, kerb, middle + half, kerb + 6.5, -0.16, -0.07)])
        self.c.assumptions.append(
            Assumption(
                assumption_id="A-SETTING", critical=True,
                statement="The garden, boundary wall, gate, paving and road are not on the plan. They are shown only to "
                "present the house, and nobody has checked them against the plot.",
            )
        )  # fmt: skip

    def _slats(self, a, b, v, z0, z1, du=1.0, dv=0.0, length=None) -> list[Block]:
        """A panel of horizontal slats between two posts, along a line on the plan."""
        if length is None:
            length, du = abs(b - a), math.copysign(1.0, b - a)
        t = 0.02

        def bar(s0, s1, lo, hi, half) -> Block:
            corners = [(a + du * s - dv * k, v + dv * s + du * k) for s, k in ((s0, -half), (s1, -half), (s1, half), (s0, half))]
            shape = Polygon([self.frame.xy(*c) for c in corners])
            return Block(outline=from_shapely(shape), z_bottom=round(lo, 4), z_top=round(hi, 4))

        out = [bar(0, 0.05, z0, z1, t), bar(length - 0.05, length, z0, z1, t)]
        out += [bar(0, length, z, z + 0.05, t) for z in (z0, z1 - 0.05)]
        n = max(1, math.floor((z1 - z0 - 0.10) / 0.075))
        pitch = (z1 - z0 - 0.05) / n
        out += [bar(0.02, length - 0.02, z0 + i * pitch, z0 + i * pitch + 0.04, 0.0125) for i in range(1, n)]
        return out


__all__ = ["Extensions"]

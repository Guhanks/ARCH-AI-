"""Tell what single lines are from their shape, when layer names say nothing or mislead.

Many real drawings keep walls, dimension lines, the plot boundary and stairs on one
layer, or have a layer called WALLS that holds none. The rules below look only at
geometry in metres, so they need the scale. They never touch lines on a layer the
architect clearly set aside (furniture, text, title block).

What is recognised:

* dimension lines: a short 45 degree tick sits on them near their end
* dashed lines: a row of separate strokes whose ends touch nothing
* stairs: five or more equal parallel lines at tread distance
* columns: a rectangle with a diagonal
* doors: a quarter circle with a leaf from its centre
* windows: glass lines lying inside a wall, closed at both ends
* walls: the layers that hold most double lines at wall distance
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np
from shapely import STRtree
from shapely.geometry import LineString, MultiPoint, Point, Polygon

from drawing_engine.detection.layers import RoleMap, summarise_layers
from drawing_engine.detection.text_rules import mark
from drawing_engine.reconstruction.symbols import SegM
from drawing_engine.reconstruction.walls import (
    PRECISION,
    Precision,
    direction_groups,
    face_lines,
    merge_spans,
    pair_faces,
)
from shared.contracts.drawing import DrawingPrimitives, LayerInfo
from shared.enums import LayerRole

#: Roles whose lines may be something else than the layer name says.
OPEN_ROLES = {LayerRole.UNKNOWN, LayerRole.WALL}

TICK = (0.04, 0.45)
DASH_GAP = (0.02, 0.50)
TREAD = (0.18, 0.42)
COLUMN_DIAGONAL = (0.25, 1.70)
DOOR_RADIUS = (0.35, 1.60)
WALL_PAIR = (0.07, 0.40)
MIN_WALL_LENGTH = 8.0
MAX_LINES = 60_000

NOTES = {
    LayerRole.DIMENSION: "dimension line",
    LayerRole.SITE: "dashed line",
    LayerRole.STAIR: "stair line",
    LayerRole.COLUMN: "column line",
    LayerRole.DOOR: "door line",
    LayerRole.WINDOW: "window line",
}


@dataclass
class Elements:
    """Roles of single lines and arcs, by id, and columns found by shape (drawing units)."""

    roles: dict[str, LayerRole] = field(default_factory=dict)
    columns: list[list[tuple[float, float]]] = field(default_factory=list)

    def summary(self) -> str:
        """'34 dimension lines, 60 dashed lines' for the review screen."""
        found = Counter(self.roles.values())
        return ", ".join(f"{found[r]} {name}{'s' if found[r] != 1 else ''}" for r, name in NOTES.items() if found[r])


def read_roles(
    prims: DrawingPrimitives, confirmed: dict[str, LayerRole], metres_per_unit: float | None
) -> tuple[list[LayerInfo], RoleMap, Elements]:
    """Layer suggestions and the role of every element, from names first and shape second."""
    layers = summarise_layers(prims)
    # A scan has one layer of vectorised lines; its walls are found while tracing it.
    if not metres_per_unit or prims.source_kind == "RASTER" or len(prims.lines) > MAX_LINES:
        return layers, RoleMap.build(layers, confirmed), Elements()
    by_name = RoleMap.build(layers, confirmed)
    reader = _Reader(prims, by_name, metres_per_unit)
    found = reader.shapes()
    _suggest_wall_layers(layers, confirmed, reader)
    roles = RoleMap.build(layers, confirmed, found.roles)
    reader.glazing(roles, found)
    return layers, roles, found


@dataclass
class _Band:
    """The strip between two lines that could be a wall."""

    shape: Polygon
    length: float
    direction: int
    ids: list[str]


def _groups(shapes: list, reach: float) -> list[int]:
    """A group number for each shape; shapes closer than ``reach`` share one."""
    parent = list(range(len(shapes)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    tree = STRtree(shapes)
    for i, shape in enumerate(shapes):
        for j in tree.query(shape, predicate="dwithin", distance=reach):
            parent[find(int(j))] = find(i)
    return [find(i) for i in range(len(shapes))]


class _Reader:
    def __init__(self, prims: DrawingPrimitives, roles: RoleMap, mpu: float) -> None:
        self.prims, self.mpu = prims, mpu
        self.prec: Precision = PRECISION[prims.source_kind]
        self.layer = {ln.id: ln.layer for ln in prims.lines}
        self.role = {ln.id: roles.of(ln.layer, ln.block) for ln in prims.lines}
        self.segs = [
            SegM(np.array(ln.p0) * mpu, np.array(ln.p1) * mpu, ln.id, ln.insert_id)
            for ln in prims.lines
            if self.role[ln.id] in OPEN_ROLES
        ]
        self.arcs = [
            (a, roles.of(a.layer, a.block)) for a in prims.arcs
            if roles.of(a.layer, a.block) in (LayerRole.UNKNOWN, LayerRole.WINDOW)
        ]  # fmt: skip
        self.lines = [LineString([s.p0, s.p1]) for s in self.segs]
        self.tree = STRtree(self.lines) if self.lines else None
        self.found = Elements()
        self.pairs: list | None = None

    # -- shapes -------------------------------------------------------------
    def shapes(self) -> Elements:
        if self.tree is None:
            return self.found
        self._dimension_lines()
        self._stairs()
        self._columns()
        self._dashes()
        self._doors()
        return self.found

    def _mark(self, i: int, role: LayerRole) -> None:
        self.found.roles.setdefault(self.segs[i].id, role)

    def _near(self, geom, distance: float) -> list[int]:
        return [int(i) for i in self.tree.query(geom, predicate="dwithin", distance=distance)]

    def _dimension_lines(self) -> None:
        for i, tick in enumerate(self.segs):
            if not TICK[0] <= tick.length <= TICK[1]:
                continue
            mid = Point((tick.p0 + tick.p1) / 2)
            angle = _angle(tick)
            for j in self._near(mid, 0.015):
                line = self.segs[j]
                if j == i or line.length < tick.length * 0.7:
                    continue
                if abs(_apart(angle, _angle(line)) - 45) > 8:
                    continue
                if min(mid.distance(Point(line.p0)), mid.distance(Point(line.p1))) <= 0.35:
                    self._mark(j, LayerRole.DIMENSION)
                    self._mark(i, LayerRole.DIMENSION)
        # The part of a broken dimension line on the other side of its text has no tick of
        # its own when the drawing was cropped; it is then left alone, which is harmless.

    def _stairs(self) -> None:
        order: dict[tuple, list[int]] = defaultdict(list)
        for i, s in enumerate(self.segs):
            if 0.6 <= s.length <= 4 and s.id not in self.found.roles:
                order[(round(_angle(s)) % 180, round(s.length, 1))].append(i)
        for (angle, _), items in order.items():
            if len(items) < 5:
                continue
            a = math.radians(angle)
            u, n = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
            columns: dict[float, list[tuple[float, int]]] = defaultdict(list)
            for i in items:
                m = (self.segs[i].p0 + self.segs[i].p1) / 2
                columns[round(float(m @ u) / 0.1)].append((float(m @ n), i))
            for rows in columns.values():
                rows.sort()
                run = [rows[0]]
                for row in rows[1:]:
                    step = row[0] - run[-1][0]
                    if step < 0.02:
                        continue
                    first = run[1][0] - run[0][0] if len(run) > 1 else step
                    if TREAD[0] <= step <= TREAD[1] and abs(step - first) < 0.02:
                        run.append(row)
                        continue
                    self._flight(run)
                    run = [row]
                self._flight(run)

    def _flight(self, run: list[tuple[float, int]]) -> None:
        if len(run) < 5:
            return
        pts = [tuple(p) for _, i in run for p in (self.segs[i].p0, self.segs[i].p1)]
        area = MultiPoint(pts).convex_hull.buffer(-0.03)
        for _, i in run:
            self._mark(i, LayerRole.STAIR)
        for i in self._near(area, 0):
            if area.contains(Point((self.segs[i].p0 + self.segs[i].p1) / 2)):
                self._mark(i, LayerRole.STAIR)

    def _columns(self) -> None:
        main = self._main_direction()
        if main is None:
            return
        u, n = np.array([math.cos(main), math.sin(main)]), np.array([-math.sin(main), math.cos(main)])
        seen: list[Polygon] = []
        for i, d in enumerate(self.segs):
            if not COLUMN_DIAGONAL[0] <= d.length <= COLUMN_DIAGONAL[1] or d.id in self.found.roles:
                continue
            across = d.p1 - d.p0
            w, h = float(across @ u), float(across @ n)
            if min(abs(w), abs(h)) < 0.14:
                continue
            ring = [d.p0, d.p0 + u * w, d.p1, d.p0 + n * h]
            sides = [self._covering(a, b) for a, b in zip(ring, ring[1:] + ring[:1], strict=True)]
            if not all(sides):
                continue
            shape = Polygon(ring)
            self._mark(i, LayerRole.COLUMN)
            for hits, (a, b) in zip(sides, zip(ring, ring[1:] + ring[:1], strict=True), strict=True):
                for j in hits:  # a wall face that runs along the column stays a wall face
                    if self.segs[j].length <= math.dist(a, b) + 0.03:
                        self._mark(j, LayerRole.COLUMN)
            if not any(shape.intersection(s).area > 0.5 * shape.area for s in seen):
                seen.append(shape)
                self.found.columns.append([(float(p[0] / self.mpu), float(p[1] / self.mpu)) for p in ring])

    def _covering(self, a, b) -> list[int]:
        """Lines lying on a-b, if together they cover it."""
        side = LineString([a, b])
        length = side.length
        axis = (b - a) / length
        hits, spans = [], []
        for j in self._near(side, 0.012):
            s = self.segs[j]
            along = sorted((float((s.p0 - a) @ axis), float((s.p1 - a) @ axis)))
            off = max(abs(float((p - a) @ np.array([-axis[1], axis[0]]))) for p in (s.p0, s.p1))
            if off < 0.015 and along[1] > 0.01 and along[0] < length - 0.01:
                hits.append(j)
                spans.append((along[0], along[1]))
        covered = merge_spans(spans, 0.02)
        return hits if any(s <= 0.02 and e >= length - 0.02 for s, e in covered) else []

    def _main_direction(self) -> float | None:
        votes: dict[int, float] = defaultdict(float)
        for s in self.segs:
            if s.length > 0.5:
                votes[round(_angle(s) % 90 * 2) % 180] += s.length
        return math.radians(max(votes, key=votes.get) / 2) if votes else None

    def _dashes(self) -> None:
        index = {s.id: i for i, s in enumerate(self.segs)}
        long = [s for s in self.segs if s.length > 0.03 and s.id not in self.found.roles]
        for angle, group in direction_groups(long, self.prec):
            if len(group) < 4:
                continue
            a = math.radians(angle)
            axis = np.array([math.cos(a), math.sin(a)])
            normal = np.array([-axis[1], axis[0]])
            rows: dict[int, list] = defaultdict(list)
            for s in sorted(group, key=lambda s: float((s.p0 + s.p1) @ normal)):
                rho = float((s.p0 + s.p1) @ normal) / 2
                key = next((k for k in rows if abs(rows[k][0][0] - rho) < 0.012), len(rows)) if rows else 0
                rows[key].append((rho, *sorted((float(s.p0 @ axis), float(s.p1 @ axis))), index[s.id]))
            for row in rows.values():
                row.sort(key=lambda r: r[1])
                run, gaps = [row[0]], []
                for prev, item in zip(row, row[1:], strict=False):
                    gap = item[1] - prev[2]
                    loose = DASH_GAP[0] <= gap <= DASH_GAP[1] and self._free(prev, prev[2], axis, normal) and self._free(item, item[1], axis, normal)
                    if loose and (not gaps or max(gap, *gaps) < 1.6 * min(gap, *gaps)):
                        run.append(item)
                        gaps.append(gap)
                        continue
                    self._dashed(run, gaps)
                    run, gaps = [item], []
                self._dashed(run, gaps)

    def _free(self, item, s: float, axis, normal) -> bool:
        """Whether this end of a stroke touches no other line. Wall faces end at a jamb or corner."""
        end = Point(axis * s + normal * item[0])
        for j in self._near(end, 0.02):
            other = self.segs[j]
            if j != item[3] and abs(float((other.p1 - other.p0) @ normal)) > 0.2 * other.length:
                return False
        return True

    def _dashed(self, run: list, gaps: list[float]) -> None:
        if len(gaps) < 3:
            return
        for item in run:
            self._mark(item[3], LayerRole.SITE)
        # Short strokes that turn the corner of a dashed rectangle.
        for tip in (self.segs[run[0][3]], self.segs[run[-1][3]]):
            for end in (tip.p0, tip.p1):
                for j in self._near(Point(end), 0.02):
                    if self.segs[j].length <= DASH_GAP[1]:
                        self._mark(j, LayerRole.SITE)

    def _doors(self) -> None:
        """A swing and its leaf. Only for layers whose name does not already say what they hold."""
        if not self.arcs:
            return
        lines = {ln.id: ln for ln in self.prims.lines if self.role[ln.id] in (LayerRole.UNKNOWN, LayerRole.WINDOW)}
        ids = list(lines)
        shapes = [LineString([lines[i].p0, lines[i].p1]) for i in ids]
        tree = STRtree(shapes) if shapes else None
        for arc, _ in self.arcs:
            r = arc.radius * self.mpu
            sweep = (arc.end_angle - arc.start_angle) % 360
            if tree is None or not DOOR_RADIUS[0] <= r <= DOOR_RADIUS[1] or not 60 <= sweep <= 100:
                continue
            c = np.array(arc.center)
            for deg in (arc.start_angle, arc.end_angle):
                t = math.radians(deg)
                tip = c + arc.radius * np.array([math.cos(t), math.sin(t)])
                near = 0.12 / self.mpu
                leaf = [
                    ids[int(k)] for k in tree.query(LineString([c, tip]), predicate="dwithin", distance=near)
                    if shapes[int(k)].length > 0.8 * arc.radius
                    and shapes[int(k)].hausdorff_distance(LineString([c, tip])) < 2 * near
                ]  # fmt: skip
                if leaf:
                    self.found.roles.setdefault(arc.id, LayerRole.DOOR)
                    for i in leaf:
                        self.found.roles[i] = LayerRole.DOOR

    # -- walls and the windows in them --------------------------------------
    def wall_pairs(self) -> list[tuple]:
        """(axis, normal, rho, thickness, spans, ids) of every double line at wall distance."""
        if self.pairs is None:
            self.pairs = []
            left = [s for s in self.segs if s.length > 0.1 and s.id not in self.found.roles]
            for angle, group in direction_groups(left, self.prec):
                a = math.radians(angle)
                axis = np.array([math.cos(a), math.sin(a)])
                normal = np.array([-axis[1], axis[0]])
                for rho, t, spans, fa, fb in pair_faces(face_lines(group, axis, normal, self.prec)[0], self.prec):
                    if WALL_PAIR[0] <= t <= WALL_PAIR[1]:
                        self.pairs.append((axis, normal, rho, t, spans, fa.ids + fb.ids))
        return self.pairs

    def wall_length_by_layer(self) -> tuple[dict[str, float], dict[str, float], dict[str, int]]:
        """Metres of wall lines, metres of all open lines, and directions used, per layer."""
        paired: dict[str, float] = defaultdict(float)
        sides: dict[str, set] = defaultdict(set)
        length = {s.id: s.length for s in self.segs}
        for band in self._building_bands():
            weight = Counter()
            for i in band.ids:
                weight[self.layer[i]] += length[i]
            total = sum(weight.values())
            for layer, w in weight.items():
                paired[layer] += 2 * band.length * w / total
                sides[layer].add(band.direction)
        every: dict[str, float] = defaultdict(float)
        for s in self.segs:
            if s.id not in self.found.roles:
                every[self.layer[s.id]] += s.length
        return paired, every, {k: len(v) for k, v in sides.items()}

    def _building_bands(self) -> list[_Band]:
        """Double lines that form buildings. Sheet frames, tables and boundary walls are left out."""
        bands = []
        texts = [Point(np.array(t.position) * self.mpu) for t in self.prims.texts if not mark(t.text)]
        text_tree = STRtree(texts) if texts else None
        for axis, normal, rho, t, spans, ids in self.wall_pairs():
            for s0, s1 in spans:
                if s1 - s0 < max(0.4, 2 * t):
                    continue
                corners = [axis * s + normal * (rho + o) for s, o in ((s0, -t / 2), (s1, -t / 2), (s1, t / 2), (s0, t / 2))]
                shape = Polygon(corners)
                # Rows of a table are as far apart as wall faces, but they have words between them.
                words = len(text_tree.query(shape, predicate="contains")) if text_tree else 0
                if words and words >= (s1 - s0) / 3:
                    continue
                direction = round(math.degrees(math.atan2(axis[1], axis[0]))) % 180
                bands.append(_Band(shape, s1 - s0, direction, ids))
        if not bands:
            return []
        links = [b.shape for b in bands] + [Polygon(c) for c in self._columns_in_metres()]
        group = _groups(links, 0.12)
        doors = [Point(np.array(a.center) * self.mpu) for a, _ in self.arcs if a.id in self.found.roles]
        members: dict[int, list[int]] = defaultdict(list)
        for i in range(len(bands)):
            members[group[i]].append(i)
        size = {g: sum(bands[i].length for i in m) for g, m in members.items()}
        hinges = {g: sum(any(bands[i].shape.distance(d) < 0.3 for i in m) for d in doors) for g, m in members.items()}
        hull = {g: MultiPoint([p for i in m for p in bands[i].shape.exterior.coords]).convex_hull for g, m in members.items()}
        most = max(size[g] * (1 + hinges[g]) for g in members)
        good = [
            g for g in members
            if size[g] * (1 + hinges[g]) >= 0.2 * most
            and not any(o != g and size[o] >= MIN_WALL_LENGTH and hull[g].contains(hull[o]) for o in members)
        ]  # fmt: skip
        if any(hinges[g] for g in good):
            good = [g for g in good if hinges[g]]
        return [bands[i] for g in good for i in members[g]]

    def _columns_in_metres(self) -> list[np.ndarray]:
        return [np.array(c) * self.mpu for c in self.found.columns]

    def glazing(self, roles: RoleMap, found: Elements) -> None:
        """Lines between the two faces of a wall, closed by a line at each end, are glass."""
        wall_ids = {i for i, layer in self.layer.items() if roles.of(layer) is LayerRole.WALL}
        axes = [p for p in self.wall_pairs() if any(i in wall_ids for i in p[5])]
        glass = [
            s for s in self.segs
            if s.length >= 0.05 and s.id not in found.roles and roles.of(self.layer[s.id]) is LayerRole.UNKNOWN
        ]  # fmt: skip
        if not axes or not glass:
            return
        for axis, normal, rho, t, spans, _ in axes:
            lo, hi = min(s for s, _ in spans) - 0.3, max(e for _, e in spans) + 0.3
            inner, ends = [], []
            for s in glass:
                r0, r1 = float(s.p0 @ normal) - rho, float(s.p1 @ normal) - rho
                a0, a1 = sorted((float(s.p0 @ axis), float(s.p1 @ axis)))
                if a0 < lo or a1 > hi:
                    continue
                if abs(r0 - r1) < 0.01 and abs(r0) < t / 2 - 0.01 and 0.3 <= a1 - a0 <= 6:
                    inner.append((a0, a1, s.id))
                elif a1 - a0 < 0.02 and max(abs(r0), abs(r1)) <= t / 2 + 0.02 and abs(r0 - r1) > 0.7 * t:
                    ends.append((a0, s.id))
            for a0, a1, sid in inner:
                stops = [[i for a, i in ends if abs(a - edge) < 0.03] for edge in (a0, a1)]
                # One end may be closed by the wall itself, for example at a corner or column.
                if any(stops):
                    for i in (sid, *stops[0], *stops[1]):
                        found.roles.setdefault(i, LayerRole.WINDOW)


def _suggest_wall_layers(layers: list[LayerInfo], confirmed: dict[str, LayerRole], reader: _Reader) -> None:
    """Correct the wall suggestion when the drawing itself disagrees with the names."""
    paired, every, sides = reader.wall_length_by_layer()
    named = [x for x in layers if x.suggested_role is LayerRole.WALL]
    top = max(paired.values(), default=0.0)
    if any(paired.get(x.name, 0.0) >= 0.25 * top or confirmed.get(x.name) is LayerRole.WALL for x in named):
        return  # the name is right, or the user says it is
    if top < MIN_WALL_LENGTH or not any(paired[n] == top and sides[n] >= 2 for n in paired):
        return
    named = [x for x in named if x.name not in confirmed]
    # The main wall layer, and any other layer that holds little else than walls.
    best = [
        x for x in layers
        if x.name not in confirmed and x.suggested_role in OPEN_ROLES
        and (paired.get(x.name, 0.0) == top or paired.get(x.name, 0.0) >= max(2.0, 0.4 * every.get(x.name, 0.0)))
    ]  # fmt: skip
    for x in named:
        x.suggested_role, x.confidence = LayerRole.UNKNOWN, 0.0
        x.reason = "the name says walls, but it holds no pairs of wall lines"
    for x in best:
        x.suggested_role, x.confidence = LayerRole.WALL, 0.5
        x.reason = f"holds {paired[x.name] / 2:.0f} m of double lines at wall distance"


def guessed_wall_layers(layers: list[LayerInfo], confirmed: dict[str, LayerRole]) -> str:
    """Names of layers taken for walls by shape alone, which the user still has to confirm."""
    walls = [x for x in layers if x.suggested_role is LayerRole.WALL and x.name not in confirmed]
    if any(x.confidence >= 0.6 for x in walls) or LayerRole.WALL in confirmed.values():
        return ""
    return ", ".join(f"'{x.name}'" for x in walls)


def _angle(s: SegM) -> float:
    d = s.p1 - s.p0
    return math.degrees(math.atan2(d[1], d[0])) % 180


def _apart(a: float, b: float) -> float:
    return abs((a - b + 90) % 180 - 90)

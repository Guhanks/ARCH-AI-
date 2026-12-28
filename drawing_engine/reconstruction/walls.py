"""Rebuild walls from pairs of parallel face lines, and openings from their gaps.

Method, all in metres:

1. Merge collinear face lines that touch or overlap.
2. Pair parallel faces a wall thickness apart. Each stretch of a face is used
   once, and common thicknesses win, so a duct between two walls is not a wall.
3. Join wall pieces along the same axis. A gap is a junction when one face runs
   through it or another wall fills it; an opening when a door or window symbol
   sits in it, or when both ends are free jambs; otherwise it separates walls.
4. Extend ends to meet neighbouring centrelines.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Point, Polygon

from drawing_engine.reconstruction.symbols import ArcM, SegM, Symbol
from shared.constants import MAX_OPENING_WIDTH, MAX_WALL_THICKNESS, MIN_OPENING_WIDTH, MIN_WALL_THICKNESS
from shared.enums import OpeningType

Interval = tuple[float, float]


@dataclass(frozen=True)
class Precision:
    """How exact the source is, in metres."""

    offset: float = 0.003
    join: float = 0.006
    max_unmarked_gap: float = 3.0


PRECISION = {
    "DXF": Precision(),
    "PDF_VECTOR": Precision(offset=0.009, join=0.015),
    "RASTER": Precision(offset=0.03, join=0.08, max_unmarked_gap=1.5),
}


@dataclass
class FaceLine:
    rho: float
    spans: list[Interval]
    ids: list[str]


@dataclass
class OpeningM:
    kind: OpeningType
    s0: float
    s1: float
    confidence: float
    ids: list[str] = field(default_factory=list)
    note: str | None = None


@dataclass
class WallM:
    """A straight wall on an axis: points are ``axis * s + normal * rho``."""

    axis: np.ndarray
    normal: np.ndarray
    rho: float
    thickness: float
    s0: float
    s1: float
    ids: list[str] = field(default_factory=list)
    openings: list[OpeningM] = field(default_factory=list)
    confidence: float = 0.95
    note: str | None = None

    def at(self, s: float, offset: float = 0.0) -> tuple[float, float]:
        p = self.axis * s + self.normal * (self.rho + offset)
        return float(p[0]), float(p[1])

    def polygon(self, extend: float = 0.0, s0: float | None = None, s1: float | None = None) -> Polygon:
        a = (self.s0 if s0 is None else s0) - extend
        b = (self.s1 if s1 is None else s1) + extend
        h = self.thickness / 2
        return Polygon([self.at(a, -h), self.at(b, -h), self.at(b, h), self.at(a, h)])


@dataclass
class ArcWallM:
    center: np.ndarray
    radius: float
    thickness: float
    a0: float
    a1: float
    ids: list[str] = field(default_factory=list)
    openings: list[OpeningM] = field(default_factory=list)  # s0/s1 are degrees from a0
    confidence: float = 0.9


@dataclass
class WallResult:
    walls: list[WallM]
    arcs: list[ArcWallM]
    unhosted: list[Symbol]
    duplicates: int = 0


# -- interval helpers -------------------------------------------------------
def merge_spans(spans: list[Interval], gap: float) -> list[Interval]:
    out: list[list[float]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def intersect(a: list[Interval], b: list[Interval]) -> list[Interval]:
    out = []
    for x0, x1 in a:
        for y0, y1 in b:
            lo, hi = max(x0, y0), min(x1, y1)
            if hi - lo > 1e-6:
                out.append((lo, hi))
    return sorted(out)


def subtract(a: list[Interval], b: list[Interval]) -> list[Interval]:
    for y0, y1 in b:
        nxt = []
        for x0, x1 in a:
            if y1 <= x0 or y0 >= x1:
                nxt.append((x0, x1))
                continue
            if y0 > x0:
                nxt.append((x0, y0))
            if y1 < x1:
                nxt.append((y1, x1))
        a = nxt
    return [(x0, x1) for x0, x1 in a if x1 - x0 > 1e-6]


# -- direction groups -------------------------------------------------------
def _direction_groups(segs: list[SegM], prec: Precision) -> list[tuple[float, list[SegM]]]:
    """Cluster segments by direction. Short lines get more angular slack."""
    order = sorted(segs, key=lambda s: -s.length)
    groups: list[tuple[float, list[SegM]]] = []
    for s in order:
        d = s.p1 - s.p0
        ang = math.degrees(math.atan2(d[1], d[0])) % 180
        slack = min(2.5, max(0.1, math.degrees(math.atan2(prec.offset * 1.5, s.length))))
        best, best_diff = None, slack
        for g in groups:
            diff = abs((ang - g[0] + 90) % 180 - 90)
            if diff <= best_diff:
                best, best_diff = g, diff
        if best is None:
            groups.append((ang, [s]))
        else:
            best[1].append(s)
    return groups


def _face_lines(segs: list[SegM], axis, normal, prec: Precision) -> tuple[list[FaceLine], int]:
    rows = sorted(
        (
            float((s.p0 + s.p1) @ normal / 2),
            *sorted((float(s.p0 @ axis), float(s.p1 @ axis))),
            s.id,
        )
        for s in segs
    )
    lines: list[FaceLine] = []
    duplicates = 0
    bucket: list[tuple] = []

    def close() -> None:
        nonlocal duplicates
        if not bucket:
            return
        total = sum(r[2] - r[1] for r in bucket) or 1.0
        rho = sum(r[0] * (r[2] - r[1]) for r in bucket) / total
        seen = set()
        for r in bucket:
            key = (round(r[1], 3), round(r[2], 3))
            duplicates += key in seen
            seen.add(key)
        lines.append(
            FaceLine(rho, merge_spans([(r[1], r[2]) for r in bucket], prec.join), [r[3] for r in bucket])
        )

    for row in rows:
        if bucket and row[0] - bucket[-1][0] > prec.offset:
            close()
            bucket = []
        bucket.append(row)
    close()
    return lines, duplicates


def _pair_faces(lines: list[FaceLine], prec: Precision) -> list[tuple[float, float, list[Interval], FaceLine, FaceLine]]:
    """Pick (rho, thickness, spans, face, face) for each wall axis."""
    candidates = []
    weight: dict[int, float] = defaultdict(float)
    for i, a in enumerate(lines):
        for b in lines[i + 1 :]:
            t = b.rho - a.rho
            if t > MAX_WALL_THICKNESS:
                break
            if t < MIN_WALL_THICKNESS:
                continue
            spans = intersect(a.spans, b.spans)
            length = sum(e - s for s, e in spans)
            if length > 0.03:
                candidates.append((t, a, b))
                weight[round(t * 100)] += length
    left = {id(ln): list(ln.spans) for ln in lines}
    candidates.sort(key=lambda c: (-round(weight[round(c[0] * 100)], 2), c[0]))
    out = []
    for t, a, b in candidates:
        spans = [s for s in intersect(left[id(a)], left[id(b)]) if s[1] - s[0] > 0.03]
        # A pair shorter than it is thick is a jamb or a corner, not a wall.
        if not spans or max(e - s for s, e in spans) < 0.5 * t:
            continue
        out.append(((a.rho + b.rho) / 2, t, spans, a, b))
        left[id(a)] = subtract(left[id(a)], spans)
        left[id(b)] = subtract(left[id(b)], spans)
    return out


# -- main entry -------------------------------------------------------------
def build_walls(
    segs: list[SegM],
    arcs: list[ArcM],
    symbols: list[Symbol],
    obstacles: list[Polygon],
    prec: Precision,
) -> WallResult:
    """``obstacles`` are columns: a wall may stop at one and continue behind it."""
    axes = []
    duplicates = 0
    for angle, group in _direction_groups([s for s in segs if s.length > 0.01], prec):
        r = math.radians(angle)
        axis = np.array([math.cos(r), math.sin(r)])
        normal = np.array([-axis[1], axis[0]])
        lines, dup = _face_lines(group, axis, normal, prec)
        duplicates += dup
        for rho, t, spans, a, b in _pair_faces(lines, prec):
            axes.append(_Axis(axis, normal, rho, t, spans, a, b))

    arc_walls = _arc_walls(arcs, prec)
    hosts, unhosted = _assign_symbols(axes, arc_walls, symbols)
    pieces = [(ax, WallM(ax.axis, ax.normal, ax.rho, ax.t, s0, s1)) for ax in axes for s0, s1 in ax.spans]

    walls: list[WallM] = []
    for ax in axes:
        others = [w for other, w in pieces if other is not ax and abs(float(other.axis @ ax.axis)) < 0.996]
        walls += _join_axis(ax, hosts.get(id(ax), []), others, obstacles, prec)
    unhosted = _walls_from_windows(unhosted, walls)
    _extend_ends(walls)
    return WallResult(walls, arc_walls, unhosted, duplicates)


@dataclass
class _Axis:
    axis: np.ndarray
    normal: np.ndarray
    rho: float
    t: float
    spans: list[Interval]
    face_a: FaceLine
    face_b: FaceLine


def _covers(line: FaceLine, a: float, b: float, slack: float) -> bool:
    return any(s <= a + slack and e >= b - slack for s, e in line.spans)


def _assign_symbols(axes: list[_Axis], arc_walls: list[ArcWallM], symbols: list[Symbol]):
    hosts: dict[int, list[tuple[Symbol, float, float]]] = defaultdict(list)
    unhosted = []
    for sym in symbols:
        best = None
        for ax in axes:
            hit = sym.interval_on(ax.axis, ax.normal, ax.rho, ax.t)
            if hit is None:
                continue
            s0, s1, dist = hit
            # The symbol must touch this wall: overlap it, or start right at its end.
            reach = min(max(a - s1, s0 - b, 0.0) for a, b in ax.spans)
            if reach > 0.12:
                continue
            key = (round(dist, 2), reach, -(s1 - s0))
            if best is None or key < best[0]:
                best = (key, ax, s0, s1)
        if best:
            hosts[id(best[1])].append((sym, best[2], best[3]))
        elif not _host_on_arc(sym, arc_walls):
            unhosted.append(sym)
    return hosts, unhosted


def _host_on_arc(sym: Symbol, arc_walls: list[ArcWallM]) -> bool:
    pts = sym.points()
    for w in arc_walls:
        r = np.hypot(*(pts - w.center).T)
        near = np.abs(r - w.radius) <= w.thickness / 2 + 0.12
        if near.mean() < 0.5:
            continue
        ang = np.degrees(np.arctan2(*(pts[near] - w.center).T[::-1]))
        rel = (ang - w.a0) % 360
        if rel.max() > (w.a1 - w.a0) % 360 + 1:
            continue
        lo, hi = float(rel.min()), float(rel.max())
        for o in w.openings:  # the gap found earlier is this symbol's opening
            if min(o.s1, hi) - max(o.s0, lo) > 0.3 * (hi - lo):
                o.kind, o.confidence, o.ids, o.note = sym.kind, 0.9, sym.ids, None
                return True
        w.openings.append(OpeningM(sym.kind, lo, hi, 0.8, sym.ids))
        return True
    return False


def _join_axis(ax: _Axis, hits, others: list[WallM], obstacles: list[Polygon], prec: Precision) -> list[WallM]:
    spans = sorted(ax.spans)
    ids = ax.face_a.ids + ax.face_b.ids
    probe = WallM(ax.axis, ax.normal, ax.rho, ax.t, 0, 0)

    def blocked(s: float, reach: float) -> bool:
        p = Point(probe.at(s))
        return any(w.polygon(extend=reach).buffer(0.02).contains(p) for w in others) or any(
            o.buffer(0.03).contains(p) for o in obstacles
        )

    walls: list[WallM] = []
    current = WallM(ax.axis, ax.normal, ax.rho, ax.t, *spans[0], ids=ids)
    for a, b in spans[1:]:
        g0, g1 = current.s1, a
        width = g1 - g0
        inside = [(s, x0, x1) for s, x0, x1 in hits if min(x1, g1) - max(x0, g0) > 0.4 * min(width, x1 - x0)]
        if inside and MIN_OPENING_WIDTH <= width <= MAX_OPENING_WIDTH:
            current.openings += _openings_in_gap(inside, g0, g1)
            current.s1 = b
        elif (
            _covers(ax.face_a, g0, g1, prec.join)
            or _covers(ax.face_b, g0, g1, prec.join)
            or (width <= MAX_WALL_THICKNESS + 0.1 and blocked((g0 + g1) / 2, ax.t))
            or any(o.intersects(current.polygon(s0=g0, s1=g1)) and o.buffer(0.03).covers(Point(probe.at((g0 + g1) / 2))) for o in obstacles)
        ):
            current.s1 = b
        elif (
            MIN_OPENING_WIDTH <= width <= prec.max_unmarked_gap
            and not blocked(g0 + 0.03, ax.t + 0.02)
            and not blocked(g1 - 0.03, ax.t + 0.02)
        ):
            current.openings.append(
                OpeningM(OpeningType.OPENING, g0, g1, 0.5, [], "gap in the wall with no door or window symbol")
            )
            current.s1 = b
        else:
            walls.append(current)
            current = WallM(ax.axis, ax.normal, ax.rho, ax.t, a, b, ids=ids)
    walls.append(current)

    # Symbols drawn over continuous wall lines, or right at the end of a wall.
    for sym, x0, x1 in hits:
        if any(min(o.s1, x1) - max(o.s0, x0) > 0.3 * (x1 - x0) for w in walls for o in w.openings):
            continue
        w = min(walls, key=lambda w: max(w.s0 - x1, x0 - w.s1, 0.0))
        w.s0, w.s1 = min(w.s0, x0), max(w.s1, x1)
        w.openings.append(OpeningM(sym.kind, x0, x1, 0.8, sym.ids, "position taken from the symbol"))
    for w in walls:
        w.openings.sort(key=lambda o: o.s0)
    return walls


def _openings_in_gap(inside, g0: float, g1: float) -> list[OpeningM]:
    inside = sorted(inside, key=lambda h: h[1])
    kinds = {s.kind for s, _, _ in inside}
    separate = len(inside) > 1 and all(
        inside[i + 1][1] >= inside[i][2] - 0.05 for i in range(len(inside) - 1)
    )
    ids = [i for s, _, _ in inside for i in s.ids]
    if len(kinds) == 1 and not (separate and OpeningType.WINDOW in kinds):
        return [OpeningM(next(iter(kinds)), g0, g1, 0.95, ids)]  # jamb to jamb
    if not separate:
        kind = OpeningType.DOOR if OpeningType.DOOR in kinds else next(iter(kinds))
        return [OpeningM(kind, g0, g1, 0.7, ids, "several symbols share this opening")]
    out = []
    for i, (sym, x0, x1) in enumerate(inside):
        lo = g0 if i == 0 else x0
        hi = g1 if i == len(inside) - 1 else x1
        out.append(OpeningM(sym.kind, lo, hi, 0.85, sym.ids))
    return out


def _walls_from_windows(symbols: list[Symbol], walls: list[WallM]) -> list[Symbol]:
    """A window spanning wall to wall has no wall piece beside it; derive the wall."""
    left = []
    for sym in symbols:
        lines = [s for s in sym.segs if s.length > 0.3]
        if sym.kind is not OpeningType.WINDOW or not lines:
            left.append(sym)
            continue
        longest = max(lines, key=lambda s: s.length)
        axis = (longest.p1 - longest.p0) / longest.length
        normal = np.array([-axis[1], axis[0]])
        pts = sym.points()
        across, along = pts @ normal, pts @ axis
        t = float(np.ptp(across))
        if not MIN_WALL_THICKNESS <= t <= MAX_WALL_THICKNESS:
            left.append(sym)
            continue
        s0, s1 = float(along.min()), float(along.max())
        w = WallM(axis, normal, float((across.min() + across.max()) / 2), t, s0, s1, sym.ids, confidence=0.6,
                  note="wall derived from a window that fills the whole bay")
        w.openings.append(OpeningM(OpeningType.WINDOW, s0, s1, 0.8, sym.ids))
        walls.append(w)
    return left


def _extend_ends(walls: list[WallM]) -> None:
    """Move each end onto the centreline of the wall it runs into."""
    targets = [(w, w.s0, w.s1) for w in walls]
    moves = []
    for w in walls:
        for at_start in (True, False):
            s = w.s0 if at_start else w.s1
            best = None
            for o, o0, o1 in targets:
                cross = float(w.axis[0] * o.axis[1] - w.axis[1] * o.axis[0])
                if o is w or abs(cross) < 0.05:
                    continue
                # Where the two centrelines cross, as a distance along each wall.
                q = o.normal * o.rho
                s_hit = float((q - w.normal * w.rho) @ np.array([o.axis[1], -o.axis[0]])) / cross
                p = w.axis * s_hit + w.normal * w.rho
                o_hit = float(p @ o.axis)
                skew = abs(float(w.axis @ o.axis)) / abs(cross)
                reach_w = (o.thickness / 2) / abs(cross) + w.thickness / 2 * skew + 0.03
                reach_o = (w.thickness / 2) / abs(cross) + o.thickness / 2 * skew + 0.03
                if abs(s_hit - s) <= reach_w and o0 - reach_o <= o_hit <= o1 + reach_o:
                    if best is None or abs(s_hit - s) < abs(best - s):
                        best = s_hit
            if best is not None:
                moves.append((w, at_start, best))
    for w, at_start, s in moves:
        lo = min((o.s0 for o in w.openings), default=math.inf)
        hi = max((o.s1 for o in w.openings), default=-math.inf)
        if at_start and s < w.s1 - 0.05:
            w.s0 = min(s, lo)
        elif not at_start and s > w.s0 + 0.05:
            w.s1 = max(s, hi)


def _seam(arcs: list[ArcM]) -> float:
    """An angle no arc crosses, so spans measured from it never wrap around."""
    for a in arcs:
        base = (a.a0 - 0.5) % 360
        if all((b.a0 - base) % 360 + b.sweep <= 360 for b in arcs):
            return base
    return arcs[0].a0


def _arc_walls(arcs: list[ArcM], prec: Precision) -> list[ArcWallM]:
    """Pair concentric arcs. Several arcs on the same circle are pieces of one face."""
    tol = max(prec.offset * 4, 0.01)
    circles: list[tuple[np.ndarray, float, list[ArcM]]] = []
    for a in sorted(arcs, key=lambda a: -a.radius * a.sweep):
        for c, r, members in circles:
            if np.hypot(*(a.center - c)) <= tol and abs(a.radius - r) <= tol:
                members.append(a)
                break
        else:
            circles.append((a.center, a.radius, [a]))
    circles.sort(key=lambda c: c[1])
    used: set[int] = set()
    out = []
    for i, (c, r, inner) in enumerate(circles):
        if i in used:
            continue
        for j in range(i + 1, len(circles)):
            c2, r2, outer = circles[j]
            if j in used or not MIN_WALL_THICKNESS <= r2 - r <= MAX_WALL_THICKNESS:
                continue
            if np.hypot(*(c2 - c)) > tol:
                continue
            base = _seam(inner + outer)
            spans = lambda group, base=base: merge_spans(  # noqa: E731
                [((a.a0 - base) % 360, (a.a0 - base) % 360 + a.sweep) for a in group], 0.2
            )
            both = intersect(spans(inner), spans(outer))
            if not both:
                continue
            used |= {i, j}
            wall = ArcWallM(
                (c + c2) / 2, (r + r2) / 2, r2 - r, (base + both[0][0]) % 360, 0.0,
                [a.id for a in inner + outer],
            )
            end = both[0][1]
            for a0, a1 in both[1:]:
                gap = math.radians(a0 - end) * wall.radius
                if gap > prec.max_unmarked_gap:
                    break
                wall.openings.append(
                    OpeningM(OpeningType.OPENING, end - both[0][0], a0 - both[0][0], 0.5, [],
                             "gap in a curved wall")
                )
                end = a1
            wall.a1 = (base + end) % 360 if end - both[0][0] < 359.9 else wall.a0 + 360
            out.append(wall)
            break
    return out

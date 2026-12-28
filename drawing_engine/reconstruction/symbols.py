"""Group door and window linework into symbols and place them on walls."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from shapely import STRtree
from shapely.geometry import LineString

from shared.enums import OpeningType


@dataclass
class ArcM:
    center: np.ndarray
    radius: float
    a0: float
    a1: float
    id: str
    layer: str = ""

    @property
    def sweep(self) -> float:
        return (self.a1 - self.a0) % 360 or 360.0

    def at(self, deg: float) -> np.ndarray:
        r = math.radians(deg)
        return self.center + self.radius * np.array([math.cos(r), math.sin(r)])


@dataclass
class SegM:
    p0: np.ndarray
    p1: np.ndarray
    id: str
    insert_id: str | None = None

    @property
    def length(self) -> float:
        return float(np.hypot(*(self.p1 - self.p0)))


@dataclass
class Symbol:
    kind: OpeningType
    segs: list[SegM] = field(default_factory=list)
    arcs: list[ArcM] = field(default_factory=list)
    ids: list[str] = field(default_factory=list)
    block: str | None = None

    def points(self) -> np.ndarray:
        pts = [p for s in self.segs for p in (s.p0, s.p1)]
        for a in self.arcs:
            pts += [a.center, a.at(a.a0), a.at(a.a1)]
        return np.asarray(pts)

    def door_arcs(self) -> list[ArcM]:
        return [a for a in self.arcs if 0.35 <= a.radius <= 2.0 and 20 <= a.sweep <= 185]

    def interval_on(
        self, axis: np.ndarray, normal: np.ndarray, rho: float, thickness: float
    ) -> tuple[float, float, float] | None:
        """(s0, s1, distance) of this symbol on a wall axis, or None if it is not on it."""
        reach = thickness / 2 + 0.10
        spans: list[tuple[float, float]] = []
        gaps: list[float] = []
        for arc in self.door_arcs():
            c = arc.center
            dc = abs(float(c @ normal) - rho)
            if dc > reach:
                continue
            for deg in (arc.a0, arc.a1):
                e = arc.at(deg)
                along = (e - c) / arc.radius
                if abs(float(along @ axis)) > 0.98 and abs(float(e @ normal) - rho) <= reach + 0.05:
                    s = sorted((float(c @ axis), float(e @ axis)))
                    spans.append((s[0], s[1]))
                    gaps.append(dc)
        if spans:
            return min(s for s, _ in spans), max(e for _, e in spans), min(gaps)
        if self.door_arcs():
            return None  # a swing door that does not fit this wall
        pts = self.points()
        across = pts @ normal - rho
        if np.abs(across).max() > reach + 0.10:
            return None
        along = pts @ axis
        s0, s1 = float(along.min()), float(along.max())
        if s1 - s0 < 0.25:
            return None
        return s0, s1, float(abs(np.median(across)))


def group_symbols(
    kind: OpeningType, segs: list[SegM], arcs: list[ArcM], arc_inserts: list[str | None], reach: float = 0.06
) -> list[Symbol]:
    """One symbol per block insert; loose linework is grouped by touching geometry."""
    by_insert: dict[str, Symbol] = {}
    loose: list[tuple[object, LineString]] = []
    for s in segs:
        if s.insert_id:
            sym = by_insert.setdefault(s.insert_id, Symbol(kind))
            sym.segs.append(s)
            sym.ids.append(s.id)
        else:
            loose.append((s, LineString([s.p0, s.p1])))
    for a, ins in zip(arcs, arc_inserts, strict=True):
        if ins:
            sym = by_insert.setdefault(ins, Symbol(kind))
            sym.arcs.append(a)
            sym.ids.append(a.id)
        else:
            n = max(3, int(a.sweep / 10))
            pts = [a.at(a.a0 + a.sweep * i / n) for i in range(n + 1)]
            # The hinge belongs to the symbol even when the leaf line is missing.
            loose.append((a, LineString([a.center, *pts])))
    out = list(by_insert.values())
    if not loose:
        return out

    tree = STRtree([g for _, g in loose])
    parent = list(range(len(loose)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (_, g) in enumerate(loose):
        for j in tree.query(g, predicate="dwithin", distance=reach):
            a, b = find(i), find(int(j))
            if a != b:
                parent[b] = a
    groups: dict[int, Symbol] = {}
    for i, (item, _) in enumerate(loose):
        sym = groups.setdefault(find(i), Symbol(kind))
        sym.ids.append(item.id)
        (sym.arcs if isinstance(item, ArcM) else sym.segs).append(item)
    # Door frames drawn on the window layer are too small to be an opening of their own.
    return out + [g for g in groups.values() if g.arcs or float(np.ptp(g.points(), axis=0).max()) >= 0.2]

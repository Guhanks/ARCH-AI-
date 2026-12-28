"""Ground truth for the 15 benchmark building types (spec section 17), in metres.

Walls are given by centreline. ``shell`` rings are external walls; an item in a
ring may be an arc. Everything a test compares against comes from this file.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

T = 0.23  # external wall
P = 0.115  # partition


@dataclass
class Arc:
    """Curved edge of a shell, counter-clockwise from a0 to a1 degrees."""

    center: tuple[float, float]
    radius: float
    a0: float
    a1: float

    def points(self, n: int = 64):
        return [
            (
                self.center[0] + self.radius * math.cos(math.radians(self.a0 + (self.a1 - self.a0) * i / n)),
                self.center[1] + self.radius * math.sin(math.radians(self.a0 + (self.a1 - self.a0) * i / n)),
            )
            for i in range(n + 1)
        ]


@dataclass
class Op:
    kind: str  # D or W
    at: tuple[float, float]
    width: float
    tag: str | None = None


@dataclass
class Floor:
    index: int
    shells: list[list]  # rings of points and Arc items, counter-clockwise
    partitions: list[tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=list)
    openings: list[Op] = field(default_factory=list)
    labels: list[tuple[str, tuple[float, float]]] = field(default_factory=list)
    columns: list[tuple[float, float, float, float]] = field(default_factory=list)
    stairs: list[tuple[float, float, float, float]] = field(default_factory=list)
    courtyards: list[list[tuple[float, float]]] = field(default_factory=list)


@dataclass
class Building:
    name: str
    shape: str
    floors: list[Floor]
    north: float = 90.0  # plan angle of north
    schedule: list[str] = field(default_factory=list)


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


SCHEDULE = [
    "W1 1500 X 1200 SILL 900",
    "W2 1200 X 1200 SILL 900",
    "D1 1000 X 2100",
    "D2 900 X 2100",
]


def l_shape() -> Building:
    return Building(
        "l_shaped", "L_SHAPED",
        [Floor(
            0, [[(0, 0), (12, 0), (12, 5), (5, 5), (5, 11), (0, 11)]],
            [((5, 0), (5, 5)), ((0, 5), (5, 5)), ((8.5, 0), (8.5, 5))],
            [Op("D", (2.5, 0), 1.0, "D1"), Op("W", (6.75, 0), 1.5, "W1"), Op("W", (10.2, 0), 1.5, "W1"),
             Op("W", (12, 2.5), 1.2, "W2"), Op("W", (0, 2.5), 1.5, "W1"), Op("W", (0, 8), 1.5, "W1"),
             Op("W", (2.5, 11), 1.5, "W1"), Op("W", (5, 8.5), 1.2, "W2"), Op("D", (5, 1.2), 0.9, "D2"),
             Op("D", (3.8, 5), 0.9, "D2"), Op("D", (8.5, 4), 0.9, "D2")],
            [("LIVING", (2.5, 2.5)), ("BED ROOM 1", (6.7, 2.5)), ("KITCHEN", (10.2, 2.5)), ("MASTER BED ROOM", (2.5, 8))],
        )], 90.0, SCHEDULE)  # fmt: skip


def u_shape() -> Building:
    return Building(
        "u_shaped", "U_SHAPED",
        [Floor(
            0, [[(0, 0), (14, 0), (14, 10), (10, 10), (10, 4), (4, 4), (4, 10), (0, 10)]],
            [((4, 0), (4, 4)), ((10, 0), (10, 4)), ((0, 5), (4, 5)), ((10, 5), (14, 5))],
            [Op("D", (7, 0), 1.0, "D1"), Op("W", (2, 0), 1.5, "W1"), Op("W", (12, 0), 1.5, "W1"),
             Op("W", (0, 7.5), 1.5, "W1"), Op("W", (14, 7.5), 1.5, "W1"), Op("W", (4, 7.5), 1.2, "W2"),
             Op("W", (10, 7.5), 1.2, "W2"), Op("W", (6, 4), 1.2, "W2"), Op("D", (8.2, 4), 1.0, "D1"),
             Op("D", (4, 2), 0.9, "D2"), Op("D", (10, 2), 0.9, "D2"), Op("D", (2.5, 5), 0.9, "D2"),
             Op("D", (12.5, 5), 0.9, "D2")],
            [("HALL", (7, 2)), ("BED ROOM 1", (2, 2)), ("KITCHEN", (12, 2)), ("BED ROOM 2", (2, 7.5)), ("DINING", (12, 7.5))],
        )], 45.0, SCHEDULE)  # fmt: skip


def t_shape() -> Building:
    return Building(
        "t_shaped", "T_SHAPED",
        [Floor(
            0, [[(4, 0), (9, 0), (9, 6), (13, 6), (13, 11), (0, 11), (0, 6), (4, 6)]],
            [((4, 6), (9, 6)), ((4, 6), (4, 11)), ((9, 6), (9, 11))],
            [Op("D", (6.5, 0), 1.0, "D1"), Op("W", (4, 3), 1.5, "W1"), Op("W", (9, 3), 1.5, "W1"),
             Op("W", (0, 8.5), 1.2, "W2"), Op("W", (13, 8.5), 1.2, "W2"), Op("W", (6.5, 11), 1.5, "W1"),
             Op("W", (2, 11), 1.5, "W1"), Op("W", (11, 11), 1.5, "W1"), Op("D", (6.5, 6), 0.9, "D2"),
             Op("D", (4, 9), 0.9, "D2"), Op("D", (9, 9), 0.9, "D2")],
            [("LIVING", (6.5, 3)), ("DINING", (6.5, 8.5)), ("BED ROOM", (2, 8.5)), ("KITCHEN", (11, 8.5))],
        )], 180.0, SCHEDULE)  # fmt: skip


def irregular() -> Building:
    return Building(
        "irregular", "IRREGULAR",
        [Floor(
            0, [[(0, 0), (9, -1.5), (13, 4), (10, 9.5), (2, 8)]],
            [((4.5, -0.75), (6, 8.75))],
            [Op("D", (6.75, -1.125), 1.0, "D1"), Op("W", (2.25, -0.375), 1.5, "W1"), Op("W", (11, 1.25), 1.5, "W1"),
             Op("W", (11.5, 6.75), 1.5, "W1"), Op("W", (1, 4), 1.5, "W1"), Op("D", (5.25, 4.0), 0.9, "D2")],
            [("LIVING", (9, 4)), ("BED ROOM", (3, 4))],
        )], 90.0, SCHEDULE)  # fmt: skip


def curved() -> Building:
    return Building(
        "curved", "CURVED",
        [Floor(
            0, [[(0, 0), (10, 0), Arc((10, 4), 4, -90, 90), (10, 8), (0, 8)]],
            [((6, 0), (6, 8))],
            [Op("D", (3, 0), 1.0, "D1"), Op("W", (8, 0), 1.5, "W1"), Op("W", (14, 4), 2.0),
             Op("W", (0, 4), 1.5, "W1"), Op("W", (3, 8), 1.5, "W1"), Op("D", (6, 6.5), 0.9, "D2")],
            [("LIVING", (10, 4)), ("BED ROOM", (3, 4))],
        )], 90.0, SCHEDULE)  # fmt: skip


def connected_wings() -> Building:
    ring = [(0, 0), (6, 0), (6, 3), (10, 3), (10, 0), (16, 0), (16, 8), (10, 8), (10, 5), (6, 5), (6, 8), (0, 8)]
    return Building(
        "connected_wings", "RECTILINEAR",
        [Floor(
            0, [ring], [((6, 3), (6, 5)), ((10, 3), (10, 5)), ((0, 4), (6, 4)), ((10, 4), (10, 4.001))][:3],
            [Op("D", (3, 0), 1.0, "D1"), Op("W", (13, 0), 1.5, "W1"), Op("W", (0, 2), 1.5, "W1"),
             Op("W", (0, 6), 1.5, "W1"), Op("W", (16, 4), 1.5, "W1"), Op("W", (8, 3), 1.2, "W2"),
             Op("W", (8, 5), 1.2, "W2"), Op("D", (6, 4.4), 0.9, "D2"), Op("D", (10, 4), 0.9, "D2"),
             Op("D", (4, 4), 0.9, "D2"), Op("W", (13, 8), 1.5, "W1")],
            [("LIVING", (3, 2)), ("BED ROOM 1", (3, 6)), ("CORRIDOR", (8, 4)), ("HALL", (13, 4))],
        )], 90.0, SCHEDULE)  # fmt: skip


def _two_storey(name: str, shape: str, upper_shell, upper_openings, upper_labels, upper_parts=(), north=90.0):
    ground = Floor(
        0, [_rect(0, 0, 12, 9)], [((6, 0), (6, 9)), ((6, 4.5), (12, 4.5))],
        [Op("D", (3, 0), 1.0, "D1"), Op("W", (9, 0), 1.5, "W1"), Op("W", (0, 4.5), 1.5, "W1"),
         Op("W", (12, 2.2), 1.5, "W1"), Op("W", (12, 6.8), 1.5, "W1"), Op("W", (3, 9), 1.5, "W1"),
         Op("D", (6, 2), 0.9, "D2"), Op("D", (6, 7.5), 0.9, "D2")],
        [("LIVING", (3, 3)), ("BED ROOM 1", (9, 2)), ("KITCHEN", (9, 7))],
        stairs=[(1.0, 5.6, 4.0, 6.8)],
    )  # fmt: skip
    upper = Floor(1, [upper_shell], list(upper_parts), upper_openings, upper_labels, stairs=[(1.0, 5.6, 4.0, 6.8)])
    return Building(name, shape, [ground, upper], north, SCHEDULE)


def different_footprints() -> Building:
    return _two_storey(
        "different_footprints", "RECTANGULAR", _rect(0, 0, 6, 9),
        [Op("W", (3, 0), 1.5, "W1"), Op("W", (0, 4.5), 1.5, "W1"), Op("D", (6, 2), 0.9, "D2"), Op("W", (3, 9), 1.5, "W1")],
        [("MASTER BED ROOM", (3, 3))])  # fmt: skip


def split_level() -> Building:
    lower = Floor(
        0, [_rect(0, 0, 6, 8)], [],
        [Op("D", (3, 0), 1.0, "D1"), Op("W", (0, 4), 1.5, "W1"), Op("W", (3, 8), 1.5, "W1"), Op("D", (6, 6), 0.9, "D2")],
        [("LIVING", (3, 4))], columns=[(1, 1, 0.3, 0.3), (4.7, 1, 0.3, 0.3)])  # fmt: skip
    raised = Floor(
        1, [_rect(6, 0, 12, 8)], [((6, 4), (12, 4))],
        [Op("W", (9, 0), 1.5, "W1"), Op("W", (12, 2), 1.5, "W1"), Op("W", (12, 6), 1.5, "W1"), Op("D", (6, 6), 0.9, "D2"),
         Op("D", (8, 4), 0.9, "D2")],
        [("BED ROOM 1", (9, 2)), ("BED ROOM 2", (9, 6))])  # fmt: skip
    return Building("split_level", "RECTANGULAR", [lower, raised], 90.0, SCHEDULE)


def double_height() -> Building:
    return _two_storey(
        "double_height", "RECTANGULAR", _rect(0, 0, 12, 9),
        [Op("W", (9, 0), 1.5, "W1"), Op("W", (12, 4.5), 1.5, "W1"), Op("W", (3, 9), 1.5, "W1"), Op("W", (3, 0), 1.5, "W1"),
         Op("D", (6, 7.5), 0.9, "D2")],
        [("DOUBLE HEIGHT", (3, 2)), ("LOUNGE", (3, 7.5)), ("BED ROOM 2", (9, 4.5))],
        [((6, 0), (6, 9)), ((0, 5), (6, 5))])  # fmt: skip


def multiple_roof_levels() -> Building:
    return _two_storey(
        "multiple_roof_levels", "RECTANGULAR", [(0, 0), (12, 0), (12, 4.5), (6, 4.5), (6, 9), (0, 9)],
        [Op("W", (9, 0), 1.5, "W1"), Op("W", (3, 0), 1.5, "W1"), Op("W", (0, 4.5), 1.5, "W1"), Op("D", (9, 4.5), 0.9, "D2"),
         Op("W", (12, 2.2), 1.5, "W1")],
        [("BED ROOM 2", (3, 3)), ("BED ROOM 3", (9, 2))], [((6, 0), (6, 4.5))], 270.0)  # fmt: skip


def mixed_use() -> Building:
    ground = Floor(
        0, [_rect(0, 0, 15, 8)], [((5, 0), (5, 8)), ((10, 0), (10, 8))],
        [Op("W", (2.5, 0), 3.0), Op("W", (7.5, 0), 3.0), Op("D", (12.5, 0), 1.0, "D1"), Op("D", (5, 6), 0.9, "D2"),
         Op("D", (10, 6), 0.9, "D2"), Op("W", (15, 4), 1.5, "W1")],
        [("SHOP 1", (2.5, 4)), ("SHOP 2", (7.5, 4)), ("LOBBY", (12.5, 2))], stairs=[(11, 5, 14, 6.2)])  # fmt: skip
    upper = Floor(
        1, [_rect(0, 0, 15, 8)], [((5, 0), (5, 8)), ((10, 0), (10, 8))],
        [Op("W", (2.5, 0), 1.5, "W1"), Op("W", (7.5, 0), 1.5, "W1"), Op("W", (12.5, 0), 1.5, "W1"),
         Op("D", (5, 6), 0.9, "D2"), Op("D", (10, 6), 0.9, "D2"), Op("W", (0, 4), 1.5, "W1")],
        [("LIVING", (2.5, 4)), ("BED ROOM", (7.5, 4)), ("KITCHEN", (12.5, 2))], stairs=[(11, 5, 14, 6.2)])  # fmt: skip
    return Building("mixed_use", "RECTANGULAR", [ground, upper], 90.0, SCHEDULE)


def courtyard() -> Building:
    yard = [(5, 4), (9, 4), (9, 8), (5, 8)]
    return Building(
        "courtyard", "COURTYARD",
        [Floor(
            0, [_rect(0, 0, 14, 12)],
            [((5, 4), (9, 4)), ((9, 4), (9, 8)), ((9, 8), (5, 8)), ((5, 8), (5, 4)),
             ((0, 4), (5, 4)), ((9, 8), (14, 8))],
            [Op("D", (7, 0), 1.0, "D1"), Op("W", (2.5, 0), 1.5, "W1"), Op("W", (0, 8), 1.5, "W1"), Op("W", (7, 12), 1.5, "W1"),
             Op("W", (14, 4), 1.5, "W1"), Op("W", (7, 4), 1.2, "W2"), Op("D", (9, 6), 1.0, "D1"), Op("W", (7, 8), 1.2, "W2"),
             Op("W", (5, 6), 1.2, "W2"), Op("D", (2, 4), 0.9, "D2"), Op("D", (12, 8), 0.9, "D2")],
            [("LIVING", (11.5, 2)), ("BED ROOM", (2.5, 10)), ("COURTYARD", (7, 6))], courtyards=[yard],
        )], 90.0, SCHEDULE)  # fmt: skip


def cantilever() -> Building:
    return _two_storey(
        "cantilever", "RECTANGULAR", _rect(0, -1.2, 12, 9),
        [Op("W", (3, -1.2), 1.5, "W1"), Op("W", (9, -1.2), 1.5, "W1"), Op("W", (0, 4.5), 1.5, "W1"), Op("W", (12, 4.5), 1.5, "W1"),
         Op("D", (6, 7.5), 0.9, "D2")],
        [("MASTER BED ROOM", (3, 3)), ("BED ROOM 2", (9, 3))], [((6, -1.2), (6, 9))])  # fmt: skip


def narrow_urban() -> Building:
    return Building(
        "narrow_urban", "RECTANGULAR",
        [Floor(
            0, [_rect(0, 0, 4.5, 15)], [((0, 5), (4.5, 5)), ((0, 10), (4.5, 10))],
            [Op("D", (1.2, 0), 1.0, "D1"), Op("W", (3.2, 0), 1.2, "W2"), Op("D", (3.5, 5), 0.9, "D2"),
             Op("D", (3.5, 10), 0.9, "D2"), Op("W", (2.2, 15), 1.5, "W1")],
            [("LIVING", (2.2, 2.5)), ("KITCHEN", (2.2, 7.5)), ("BED ROOM", (2.2, 12.5))],
        )], 0.0, SCHEDULE)  # fmt: skip


def large_complex() -> Building:
    a = _rect(0, 0, 18, 10)
    b = _rect(24, -4, 40, 12)
    parts = [((6, 0), (6, 10)), ((12, 0), (12, 10)), ((24, 4), (40, 4)), ((32, -4), (32, 12))]
    ops = [Op("D", (3, 0), 1.0, "D1"), Op("W", (9, 0), 1.5, "W1"), Op("W", (15, 0), 1.5, "W1"), Op("W", (3, 10), 1.5, "W1"),
           Op("W", (15, 10), 1.5, "W1"), Op("D", (6, 5), 0.9, "D2"), Op("D", (12, 5), 0.9, "D2"), Op("D", (28, -4), 1.0, "D1"),
           Op("W", (36, -4), 1.5, "W1"), Op("W", (40, 0), 1.5, "W1"), Op("W", (40, 8), 1.5, "W1"), Op("W", (28, 12), 1.5, "W1"),
           Op("D", (28, 4), 0.9, "D2"), Op("D", (36, 4), 0.9, "D2"), Op("D", (32, 0), 0.9, "D2"), Op("D", (18, 5), 1.0, "D1")]  # fmt: skip
    labels = [("OFFICE 1", (3, 5)), ("OFFICE 2", (9, 5)), ("OFFICE 3", (15, 5)), ("MEETING", (28, 0)), ("STUDY", (36, 0)),
              ("LOUNGE", (28, 8)), ("STORE", (36, 8))]  # fmt: skip
    return Building("large_complex", "MULTI_BLOCK", [Floor(0, [a, b], parts, ops, labels)], 90.0, SCHEDULE)


ALL = [
    l_shape, u_shape, t_shape, irregular, curved, connected_wings, different_footprints, split_level,
    double_height, multiple_roof_levels, mixed_use, courtyard, cantilever, narrow_urban, large_complex,
]  # fmt: skip


def by_name(name: str) -> Building:
    return next(b for b in (f() for f in ALL) if b.name == name)

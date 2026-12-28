"""An invented house drawn the way small offices often plot from AutoCAD.

Everything that makes such sheets hard to read is here on purpose:

* walls, plot boundary, stairs, counters and dimension lines share layer ``0``
* the layer called ``WALLS`` holds columns and a rug, ``wall`` holds a logo
* doors are on the glazing layer, windows on the layer of the title block
* dimension lines are broken around their text and end in ticks; the sheet has no scale
* sizes are in feet and inches, and the joinery list keeps names and sizes in separate cells
"""

from __future__ import annotations

import math

import pymupdf
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from tests.benchmarks.draw import true_walls
from tests.benchmarks.shapes import Building, Floor, Op, T

FT, IN = 0.3048, 0.0254
METRES_PER_POINT = 0.0224
COLUMN = (0.23, 0.46)

HOUSE = Building(
    "office_style", "L_SHAPED",
    [Floor(
        0, [[(0, 0), (5, 0), (5, 1.5), (9, 1.5), (9, 8), (0, 8)]],
        [((0, 4.5), (4, 4.5)), ((4, 4.5), (4, 8)), ((5.6, 4.9), (5.6, 8)), ((5.6, 4.9), (9, 4.9)), ((4, 6), (5.6, 6))],
        [Op("D", (7.9, 1.5), 3.5 * FT, "ED"), Op("W", (6.2, 1.5), 2.5 * FT, "W4"), Op("W", (9, 3.2), 5 * FT, "W1"),
         Op("W", (9, 6.4), 4 * FT, "W3"), Op("W", (0, 6.2), 5 * FT, "W2"), Op("W", (0, 2), 4 * FT, "KW1"),
         Op("W", (4.8, 8), 2 * FT, "V2"), Op("D", (4, 5.25), 3 * FT, "D1"), Op("D", (5.6, 5.415), 3 * FT, "D1"),
         Op("D", (4.8, 6), 2.5 * FT, "D2")],
        [("MASTER BED", (2, 6.6)), ("KID'S BED", (7.3, 6.8)), ("TOILET", (4.8, 7.2)), ("LIVING", (6.9, 3.4)),
         ("KITCHEN", (2.2, 1.6)), ("DINING", (2.2, 3.4))],
    )], 0.0)  # fmt: skip

#: Lower-left corners of the columns and whether they lie down.
IN_WALLS = [(-0.115, 7.655, 0), (8.885, 7.655, 0), (-0.115, 4.1, 0), (8.885, 4.6, 0), (2.0, 7.885, 1), (-0.115, 0.4, 0)]
OUTSIDE = [(4.9, -1.6, 1), (8.885, -1.6, 0)]

JOINERY = [
    ("ED - ENTRANCE DOOR", "3' 6\" X 7' 0\""), ("D1 - FLUSH DOOR", "3' 0\" X 7' 0\""), ("D2 - FLUSH DOOR", "2' 6\" X 7' 0\""),
    ("O - OPEN", "2' 6\" X 7' 0\""), None,
    ("W1 - GLASS WINDOW", "5' 0\" X 5' 0\""), ("W2 - GLASS WINDOW", "5' 0\" X 4' 0\""), ("W3 - GLASS WINDOW", "4' 0\" X 4' 0\""),
    ("W4 - GLASS WINDOW", "2' 6\" X 5' 0\""), ("KW1 - GLASS WINDOW", "4' 0\" X 3' 0\""), None,
    ("V2 - VENTILATOR", "2' 0\" X 2' 0\""),
]  # fmt: skip


def feet(metres: float) -> str:
    eighths = round(metres / IN * 8)
    ft, rest = divmod(eighths, 96)
    inch, part = divmod(rest, 8)
    return f"{ft}'-{inch}" + (f" {part}/8" if part else "") + '"'


def columns(where) -> list[Polygon]:
    w, h = COLUMN
    return [box(x, y, x + (h if lying else w), y + (w if lying else h)) for x, y, lying in where]


class _Sheet:
    def __init__(self) -> None:
        self.doc = pymupdf.open()
        self.page = self.doc.new_page(width=842, height=842)
        self.layers = {n: self.doc.add_ocg(n) for n in ("0", "WALLS", "wall", "A-Glaz", "L3", "DIM", "INTERIOR", "FURNITURE")}

    def pt(self, p) -> pymupdf.Point:
        return pymupdf.Point(200 + p[0] / METRES_PER_POINT, 500 - p[1] / METRES_PER_POINT)

    def line(self, a, b, layer: str | None = "0") -> None:
        shape = self.page.new_shape()
        shape.draw_line(self.pt(a), self.pt(b))
        shape.finish(color=(0, 0, 0), width=0.5, oc=self.layers.get(layer, 0), closePath=False)
        shape.commit()

    def path(self, pts, layer: str | None = "0", close: bool = True) -> None:
        ring = [*pts, pts[0]] if close else list(pts)
        for a, b in zip(ring, ring[1:], strict=False):
            self.line(a, b, layer)

    def arc(self, c, r, a0, a1, layer: str) -> None:
        pts = [(c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a))) for a in _steps(a0, a1, 18)]
        shape = self.page.new_shape()
        shape.draw_polyline([self.pt(p) for p in pts])
        shape.finish(color=(0, 0, 0), width=0.5, oc=self.layers[layer], closePath=False)
        shape.commit()

    def text(self, s: str, centre, size: float = 9, upright: bool = False) -> None:
        width = pymupdf.get_text_length(s, fontsize=size)
        p = self.pt(centre)
        start = (p.x + size * 0.35, p.y + width / 2) if upright else (p.x - width / 2, p.y + size * 0.35)
        self.page.insert_text(pymupdf.Point(*start), s, fontsize=size, rotate=90 if upright else 0)


def _steps(a: float, b: float, n: int) -> list[float]:
    return [a + (b - a) * i / n for i in range(n + 1)]


def office_pdf(extra_size: tuple[str, str] | None = None) -> bytes:
    """``extra_size`` adds one more line to the window list."""
    s, floor = _Sheet(), HOUSE.floors[0]
    _walls(s, floor)
    _openings(s, floor)
    _columns(s)
    _dimensions(s)
    _outside(s)
    _furniture(s)
    _title_block(s, [*JOINERY[:10], extra_size, *JOINERY[10:]] if extra_size else JOINERY)
    for name, at in floor.labels:
        s.text(name, at, 9)
    s.text("12' 7\" X 10' 11\"", (2, 6.3), 9)
    return s.doc.tobytes()


def _walls(s: _Sheet, floor: Floor) -> None:
    walls = true_walls(floor)
    region = unary_union([ln.buffer(t / 2, cap_style="square", join_style="mitre") for ln, t in walls])
    for op in floor.openings:
        if op.kind == "D":
            ln, t = min(walls, key=lambda w: w[0].distance(Point(op.at)))
            at = ln.project(Point(op.at))
            cut = LineString([ln.interpolate(at - op.width / 2), ln.interpolate(at + op.width / 2)])
            region = region.difference(cut.buffer(t / 2 + 0.01, cap_style="flat"))
    posts = unary_union(columns(IN_WALLS))
    outline = region.difference(posts).boundary.difference(posts.buffer(0.001))
    # A garden wall carries the front wall on to the plot boundary.
    outline = unary_union([outline, LineString([(-1, T / 2), (-T / 2, T / 2)]), LineString([(-1, -T / 2), (-T / 2, -T / 2)])])
    for part in getattr(outline, "geoms", [outline]):
        pts = list(part.simplify(1e-6).coords)
        for a, b in zip(pts, pts[1:], strict=False):
            # The outer face at the back was drawn without a layer.
            s.line(a, b, None if min(a[1], b[1]) > 8.1 or max(a[1], b[1]) > 7.88 and a[1] == b[1] else "0")


def _openings(s: _Sheet, floor: Floor) -> None:
    walls = true_walls(floor)
    for i, op in enumerate(floor.openings):
        ln, t = min(walls, key=lambda w: w[0].distance(Point(op.at)))
        at = ln.project(Point(op.at))
        a, b = (ln.interpolate(at + k * op.width / 2) for k in (-1, 1))
        ux, uy = (b.x - a.x) / op.width, (b.y - a.y) / op.width
        nx, ny = -uy, ux

        def q(u, v, a=a, ux=ux, uy=uy, nx=nx, ny=ny):
            return a.x + ux * u + nx * v, a.y + uy * u + ny * v

        w = op.width
        if op.kind == "W":
            for v in (-t / 6, t / 6):
                s.line(q(0, v), q(w, v), "L3")
            for u in (0, w):
                s.line(q(u, -t / 2), q(u, t / 2), "L3")
        else:
            side = 1 if i % 2 else -1
            hinge = q(0.02, side * t / 2)
            r = w - 0.04
            s.path([q(0.02, side * t / 2), q(0.05, side * t / 2), q(0.05, side * (t / 2 + r)), q(0.02, side * (t / 2 + r))], "A-Glaz")
            ang = math.degrees(math.atan2(uy, ux))
            s.arc(hinge, r, ang if side > 0 else ang - 90, ang + 90 if side > 0 else ang, "A-Glaz")
            for u in (0, w - 0.03):  # frames
                s.path([q(u, side * (t / 2 - 0.06)), q(u + 0.03, side * (t / 2 - 0.06)), q(u + 0.03, side * t / 2), q(u, side * t / 2)], "A-Glaz")
        s.text(op.tag, q(w / 2, -0.35 if op.kind == "W" else 0.3), 8)


def _columns(s: _Sheet) -> None:
    for c in columns([*IN_WALLS, *OUTSIDE]):
        x0, y0, x1, y1 = c.bounds
        s.path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "WALLS")
        s.line((x0, y1), (x1, y0), "WALLS")


def _dimension(s: _Sheet, a, b, gap: float = 0.55) -> None:
    length = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    s.line(a, (mid[0] - ux * gap, mid[1] - uy * gap))
    s.line((mid[0] + ux * gap, mid[1] + uy * gap), b)
    for p in (a, b):
        s.line((p[0] - 0.06, p[1] - 0.06), (p[0] + 0.06, p[1] + 0.06))
        s.line((p[0] - uy * 0.08, p[1] - ux * 0.08), (p[0] + uy * 0.25, p[1] + ux * 0.25))
    s.text(feet(length), mid, 9, upright=abs(uy) > 0.5)


def _dimensions(s: _Sheet) -> None:
    h = T / 2
    _dimension(s, (-h, 9.6), (9 + h, 9.6))
    _dimension(s, (-h, 10.0), (4, 10.0))
    _dimension(s, (4, 10.0), (9 + h, 10.0))
    _dimension(s, (-1.5, -h), (-1.5, 8 + h))
    _dimension(s, (-1.3, 4.5), (-1.3, 8 + h))
    _dimension(s, (10.6, 1.5 - h), (10.6, 8 + h))
    _dimension(s, (10.6, -1.6), (10.6, 1.5 - h))
    # Inner dimensions: slim filled ticks, their numbers are not real text.
    for x, y in ((0.115, 7.0), (3.95, 7.0), (5.65, 7.2), (8.885, 7.2)):
        s.path([(x - 0.05, y - 0.06), (x - 0.03, y - 0.06), (x + 0.05, y + 0.06), (x + 0.03, y + 0.06)], "DIM")


def _dashes(s: _Sheet, a, b, pattern) -> None:
    length, at, i = math.dist(a, b), 0.0, 0
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    while at < length:
        end = min(length, at + pattern[i % len(pattern)])
        if i % 2 == 0:
            s.line((a[0] + ux * at, a[1] + uy * at), (a[0] + ux * end, a[1] + uy * end))
        at, i = end, i + 1


def _outside(s: _Sheet) -> None:
    plot = [(-1, -2.05), (10.1, -2.05), (10.1, 8.9), (-1, 8.9)]
    for a, b in zip(plot, plot[1:] + plot[:1], strict=True):
        _dashes(s, a, b, (0.96, 0.18, 0.2, 0.18, 0.2, 0.18))
    s.path([(-1, -1.9), (4.0, -1.9), (4.0, -2.05), (-1, -2.05)], close=False)  # low wall beside the stair
    for i in range(10):
        s.line((0.4 + 0.25 * i, -T / 2), (0.4 + 0.25 * i, -1.9))
    s.line((0.4, -1.0), (2.9, -1.0))
    for y in (-0.55, -1.45):
        s.path([(2.2, y), (0.6, y), (0.95, y + 0.2)], close=False)
        s.line((0.6, y), (0.95, y - 0.2))
    s.text("UP", (0.2, -1.45), 9)
    s.text("PORTICO", (7, -0.6), 11)
    s.text("PASSAGE - 3' 0\" WIDE", (9.6, 5), 9, upright=True)
    for x0, x1, y0, y1 in ((9.115, 9.41, 2.3, 4.1), (-0.41, -0.115, 5.3, 7.1)):  # shades above windows
        out, wall = (x1, x0) if x0 > 5 else (x0, x1)
        _dashes(s, (out, y0), (out, y1), (0.12, 0.05))
        for y in (y0, y1):
            _dashes(s, (wall, y), (out, y), (0.12, 0.05))


def _furniture(s: _Sheet) -> None:
    h, p = T / 2, 0.115 / 2
    s.line((h, 8 - h - 0.457), (4 - p, 8 - h - 0.457))  # wardrobe
    s.path([(h + 0.457, 3.9), (h + 0.457, h + 0.6), (4.88, h + 0.6)], close=False)  # kitchen counter
    for d in (0, 0.03):
        s.path([(3.2 + d, h + 0.08 + d), (3.8 - d, h + 0.08 + d), (3.8 - d, h + 0.55 - d), (3.2 + d, h + 0.55 - d)])
    s.path([(5.6 - p, 4.9 - p - 0.305), (8.885, 4.9 - p - 0.305)], close=False)  # television unit
    s.path([(7.6, 4.62), (8.12, 4.62), (8.12, 4.785), (7.6, 4.785)])
    s.path([(4.2, 7.0), (4.45, 7.0), (4.45, 7.2), (4.2, 7.2)])  # cistern
    for d in (0, 0.04):
        s.path([(6 + d, 2 + d), (8 - d, 2 + d), (8 - d, 4 - d), (6 + d, 4 - d)], "WALLS")  # rug
    s.path([(0.4, 5.0), (2.4, 5.0), (2.4, 6.8), (0.4, 6.8)], "INTERIOR")
    s.path([(0.5, 5.1), (0.5, 5.4), (2.3, 5.4), (2.3, 5.1)], "INTERIOR")


def _title_block(s: _Sheet, rows) -> None:
    for d in (0, 0.18):
        s.path([(-3.5 + d, -7.4 + d), (13 - d, -7.4 + d), (13 - d, 10.8 - d), (-3.5 + d, 10.8 - d)], "L3")
    s.text("GROUND FLOOR PLAN - Rev-2", (4.5, -2.9), 14)
    s.line((1.5, -3.15), (7.5, -3.15))
    x, y = -3.0, -3.8
    for row in rows:
        if row is None:
            x, y = x + 4.6, -3.8
            continue
        for yy in (y + 0.14, y - 0.14):
            s.line((x, yy), (x + 4.4, yy), "L3")
        s.text(row[0], (x + 1.3, y), 6)
        s.text(row[1], (x + 3.5, y), 6)
        y -= 0.28
    s.text("DRAWING DETAILS", (10.8, -4.0), 7)
    s.text("GROUND FLOOR PLAN", (10.8, -4.4), 6)
    s.text("NTS", (10.8, -4.8), 6)
    cx, cy = 11.6, -6.2
    for a in range(0, 360, 90):
        t = math.radians(a)
        tip = (cx + 0.4 * math.cos(t), cy + 0.4 * math.sin(t))
        for turn in (-45, 45):
            k = math.radians(a + turn)
            s.line((cx + 0.1 * math.cos(k), cy + 0.1 * math.sin(k)), tip, "L3")
        s.line((cx, cy), tip, "L3")
        s.text("NWSE"[a // 90], (cx + 0.62 * math.cos(t), cy + 0.62 * math.sin(t)), 8)
    s.path([(7.0, -6.6), (7.2, -6.0), (7.5, -6.6), (7.7, -6.0), (7.9, -6.6)], "wall", close=False)  # logo

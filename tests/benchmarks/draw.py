"""Draw a benchmark building as DXF or layered vector PDF, the way AutoCAD would."""

from __future__ import annotations

import io
import math
from dataclasses import dataclass, field

import ezdxf
import pymupdf
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from tests.benchmarks.shapes import Arc, Building, Floor, P, T

BASE = (125_000.0, 78_000.0)  # drawings rarely start at the origin
LAYERS = {"wall": "A-WALL", "door": "A-DOOR", "win": "A-GLAZ", "text": "A-ANNO-TEXT", "dim": "A-DIMS",
          "col": "S-COLS", "stair": "A-STRS", "furn": "A-FURN", "north": "0"}  # fmt: skip


@dataclass
class Ops:
    """Drawing operations in millimetres."""

    lines: list[tuple[str, tuple, tuple]] = field(default_factory=list)
    arcs: list[tuple[str, tuple, float, float, float]] = field(default_factory=list)
    texts: list[tuple[str, str, tuple, float, float]] = field(default_factory=list)
    dims: list[tuple[tuple, tuple, float, str | None]] = field(default_factory=list)
    doors: list[tuple[tuple, float, float, bool]] = field(default_factory=list)
    north: tuple[tuple, float] | None = None


def ring_points(ring) -> list[tuple[float, float]]:
    out = []
    for item in ring:
        out += item.points() if isinstance(item, Arc) else [item]
    dedup = []
    for p in out:
        if not dedup or math.dist(p, dedup[-1]) > 1e-9:
            dedup.append(p)
    return dedup


def true_walls(floor: Floor) -> list[tuple[LineString, float]]:
    """Every wall centreline with its thickness."""
    out = []
    for ring in floor.shells:
        items = list(ring)
        n = len(items)
        for i, item in enumerate(items):
            if isinstance(item, Arc):
                out.append((LineString(item.points()), T))
                continue
            nxt = items[(i + 1) % n]
            end = nxt.points()[0] if isinstance(nxt, Arc) else nxt
            if math.dist(item, end) > 1e-6:
                out.append((LineString([item, end]), T))
    yard = {frozenset(e) for c in floor.courtyards for e in zip(c, c[1:] + c[:1], strict=True)}
    for a, b in floor.partitions:
        out.append((LineString([a, b]), T if frozenset((a, b)) in yard else P))
    return out


def true_footprint(floor: Floor) -> Polygon:
    outer = unary_union([Polygon(ring_points(r)).buffer(T / 2, join_style="mitre") for r in floor.shells])
    for c in floor.courtyards:
        outer = outer.difference(Polygon(c).buffer(-T / 2, join_style="mitre"))
    return outer


def draw(building: Building, bad_dimension: bool = False, north: bool = True, titles: bool = True) -> Ops:
    ops = Ops()
    x = 0.0
    for floor in building.floors:
        fp = true_footprint(floor)
        minx, miny, maxx, maxy = unary_union([true_footprint(f) for f in building.floors]).bounds
        off = (BASE[0] + (x - minx) * 1000, BASE[1] - miny * 1000)
        x += (maxx - minx) + 8

        def m(p, off=off):
            return (p[0] * 1000 + off[0], p[1] * 1000 + off[1])

        _walls(ops, floor, m)
        _openings(ops, floor, m)
        for text, at in floor.labels:
            ops.texts.append((LAYERS["text"], text, m(at), 200, 0))
        for cx, cy, w, h in floor.columns:
            _loop(ops, LAYERS["col"], [m(p) for p in ((cx, cy), (cx + w, cy), (cx + w, cy + h), (cx, cy + h))])
        for sx0, sy0, sx1, sy1 in floor.stairs:
            for i in range(11):
                sx = sx0 + (sx1 - sx0) * i / 10
                ops.lines.append((LAYERS["stair"], m((sx, sy0)), m((sx, sy1))))
            ops.lines.append((LAYERS["stair"], m((sx0, sy0)), m((sx1, sy0))))
            ops.lines.append((LAYERS["stair"], m((sx0, sy1)), m((sx1, sy1))))
        # A bed drawn on a furniture layer: must be ignored.
        lx, ly = floor.labels[-1][1]
        _loop(ops, LAYERS["furn"], [m(p) for p in ((lx, ly + 0.3), (lx + 1.2, ly + 0.3), (lx + 1.2, ly + 1.1), (lx, ly + 1.1))])

        fx0, fy0, fx1, fy1 = fp.bounds
        ops.dims.append((m((fx0, fy0)), m((fx1, fy0)), -900, "9999" if bad_dimension else None))
        ops.dims.append((m((fx0, fy0)), m((fx0, fy1)), -900, None))
        ops.dims.append((m((fx0, fy0)), m((fx1, fy0)), -1500, None))
        if titles:
            names = {-1: "BASEMENT", 0: "GROUND", 1: "FIRST", 2: "SECOND"}
            ops.texts.append(
                (LAYERS["text"], f"{names[floor.index]} FLOOR PLAN", m(((fx0 + fx1) / 2 - 1.5, miny - 3)), 350, 0)
            )
    if north:
        ops.north = ((BASE[0] - 5000, BASE[1] + 9000), building.north)
    for i, row in enumerate(building.schedule):
        ops.texts.append((LAYERS["text"], row, (BASE[0], BASE[1] - 7000 - i * 400), 200, 0))
    return ops


def _loop(ops: Ops, layer: str, pts) -> None:
    for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
        ops.lines.append((layer, a, b))


def _walls(ops: Ops, floor: Floor, m) -> None:
    walls = true_walls(floor)
    # Rings are buffered as rings so every corner is mitred, partitions as strips.
    solids = [Polygon(ring_points(r)).exterior.buffer(T / 2, join_style="mitre") for r in floor.shells]
    solids += [Polygon(c).exterior.buffer(T / 2, join_style="mitre") for c in floor.courtyards]
    solids += [ln.buffer(t / 2, cap_style="flat") for ln, t in walls]
    region = unary_union(solids)
    cuts = []
    for op in floor.openings:
        ln, t = min(walls, key=lambda w: w[0].distance(Point(op.at)))
        s = ln.project(Point(op.at))
        a, b = ln.interpolate(s - op.width / 2), ln.interpolate(s + op.width / 2)
        cuts.append(LineString([a, b]).buffer(t / 2 + 0.02, cap_style="flat"))
        if len(ln.coords) > 2:  # curved wall: cut along the curve
            from shapely.ops import substring

            cuts[-1] = substring(ln, s - op.width / 2, s + op.width / 2).buffer(t / 2 + 0.02, cap_style="flat")
    region = region.difference(unary_union(cuts)) if cuts else region
    arcs = [i for r in floor.shells for i in r if isinstance(i, Arc)]
    for poly in getattr(region, "geoms", [region]):
        poly = orient(poly)
        for ring in (poly.exterior, *poly.interiors):
            _emit_ring(ops, list(ring.simplify(1e-6).coords), arcs, m)


def _emit_ring(ops: Ops, pts, arcs: list[Arc], m) -> None:
    """Lines for straight edges, true ARC entities for runs lying on a curved wall."""
    run: list[tuple[Arc, float, tuple, tuple]] = []
    # Start at a long straight edge so that no curve is cut in two.
    start = max(range(len(pts) - 1), key=lambda i: math.dist(pts[i], pts[i + 1]))
    pts = pts[start:-1] + pts[: start + 1]

    def flush() -> None:
        if not run:
            return
        arc, r = run[0][0], run[0][1]
        angles = [math.degrees(math.atan2(p[1] - arc.center[1], p[0] - arc.center[0])) for p in (run[0][2], run[-1][3])]
        mid = run[len(run) // 2][2]
        am = math.degrees(math.atan2(mid[1] - arc.center[1], mid[0] - arc.center[0]))
        a0, a1 = angles
        if (am - a0) % 360 > (a1 - a0) % 360:
            a0, a1 = a1, a0
        ops.arcs.append((LAYERS["wall"], m(arc.center), r * 1000, a0 % 360, a1 % 360))
        run.clear()

    for a, b in zip(pts, pts[1:], strict=False):
        hit = None
        for arc in arcs:
            for r in (arc.radius - T / 2, arc.radius + T / 2):
                if all(abs(math.dist(p, arc.center) - r) < 2e-3 for p in (a, b)) and math.dist(a, b) < 0.35:
                    hit = (arc, r)
        if hit:
            if run and (run[0][0] is not hit[0] or run[0][1] != hit[1]):
                flush()
            run.append((*hit, a, b))
        else:
            flush()
            ops.lines.append((LAYERS["wall"], m(a), m(b)))
    flush()


def _openings(ops: Ops, floor: Floor, m) -> None:
    walls = true_walls(floor)
    for i, op in enumerate(floor.openings):
        ln, t = min(walls, key=lambda w: w[0].distance(Point(op.at)))
        s = ln.project(Point(op.at))
        a, b = ln.interpolate(s - op.width / 2), ln.interpolate(s + op.width / 2)
        ang = math.atan2(b.y - a.y, b.x - a.x)
        n = (-math.sin(ang), math.cos(ang))
        if op.kind == "D":
            hinge = (a.x + n[0] * t / 2, a.y + n[1] * t / 2)
            mirrored = i % 2 == 1
            if mirrored:
                hinge = (a.x - n[0] * t / 2, a.y - n[1] * t / 2)
            ops.doors.append((m(hinge), math.degrees(ang), op.width * 1000, mirrored))
        else:
            if len(ln.coords) > 2:
                arc = next(x for r in floor.shells for x in r if isinstance(x, Arc))
                half = math.degrees(op.width / 2 / arc.radius)
                mid = math.degrees(math.atan2(op.at[1] - arc.center[1], op.at[0] - arc.center[0]))
                for k in (-0.03, 0.03):
                    ops.arcs.append((LAYERS["win"], m(arc.center), (arc.radius + k) * 1000, (mid - half) % 360, (mid + half) % 360))
            else:
                for k in (-t / 2, 0, t / 2):
                    ops.lines.append(
                        (LAYERS["win"], m((a.x + n[0] * k, a.y + n[1] * k)), m((b.x + n[0] * k, b.y + n[1] * k)))
                    )
        if op.tag:
            c = ln.interpolate(s)
            ops.texts.append((LAYERS["text"], op.tag, m((c.x + n[0] * 0.45, c.y + n[1] * 0.45)), 120, 0))


def to_dxf(ops: Ops, insunits: int = 4) -> bytes:
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = insunits
    for name in set(LAYERS.values()) - {"0"}:
        doc.layers.add(name)
    msp = doc.modelspace()
    for layer, a, b in ops.lines:
        msp.add_line(a, b, dxfattribs={"layer": layer})
    for layer, c, r, a0, a1 in ops.arcs:
        msp.add_arc(c, r, a0, a1, dxfattribs={"layer": layer})
    for layer, text, pos, h, rot in ops.texts:
        msp.add_text(text, height=h, rotation=rot, dxfattribs={"layer": layer}).set_placement(pos)
    for hinge, ang, width, mirrored in ops.doors:
        name = f"DOOR_{width:.0f}"
        if name not in doc.blocks:
            blk = doc.blocks.new(name)  # drawn on layer 0 so it takes the insert's layer
            blk.add_line((0, 0), (0, width))
            blk.add_line((0, width), (40, width))
            blk.add_arc((0, 0), width, 0, 90)
        msp.add_blockref(
            name, hinge, dxfattribs={"layer": LAYERS["door"], "rotation": ang, "yscale": -1 if mirrored else 1}
        )
    if ops.north:
        blk = doc.blocks.new("NORTH_ARROW")
        blk.add_circle((0, 0), 600)
        blk.add_line((0, -600), (0, 600))
        blk.add_line((0, 600), (-150, 250))
        blk.add_line((0, 600), (150, 250))
        blk.add_text("N", height=300).set_placement((-100, 750))
        msp.add_blockref("NORTH_ARROW", ops.north[0], dxfattribs={"rotation": ops.north[1] - 90})
    for a, b, off, text in ops.dims:
        vertical = abs(a[0] - b[0]) < 1
        base = (a[0] + off, a[1]) if vertical else (a[0], a[1] + off)
        msp.add_linear_dim(
            base=base, p1=a, p2=b, angle=90 if vertical else 0, text=text or "<>",
            dxfattribs={"layer": LAYERS["dim"]}, override={"dimtxt": 180, "dimdec": 0, "dimscale": 1, "dimlfac": 1},
        ).render()  # fmt: skip
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def to_pdf(ops: Ops, ratio: float = 100, layers: bool = True, scale_note: bool = True) -> bytes:
    """Plot at 1:ratio with one optional-content group per layer and Bezier arcs."""
    k = 72 / 25.4 / ratio
    pts = [p for _, a, b in ops.lines for p in (a, b)] + [t[2] for t in ops.texts]
    x0, y0 = min(p[0] for p in pts) - 7000, min(p[1] for p in pts) - 3000
    x1, y1 = max(p[0] for p in pts) + 5000, max(p[1] for p in pts) + 3000
    h = (y1 - y0) * k
    doc = pymupdf.open()
    page = doc.new_page(width=(x1 - x0) * k, height=h)
    oc = {name: doc.add_ocg(name) for name in LAYERS.values()} if layers else {}
    width = {"A-WALL": 0.7, "A-GLAZ": 0.35, "A-DOOR": 0.25, "S-COLS": 0.6}

    def q(p):
        return pymupdf.Point((p[0] - x0) * k, h - (p[1] - y0) * k)

    def finish(shape, layer):
        shape.finish(color=(0, 0, 0), width=width.get(layer, 0.18), oc=oc.get(layer, 0), closePath=False)

    def arc(shape, c, r, a0, a1):
        sweep = (a1 - a0) % 360 or 360
        n = max(1, math.ceil(sweep / 45))
        st = math.radians(sweep / n)
        f = 4 / 3 * math.tan(st / 4)
        for i in range(n):
            s, e = math.radians(a0) + st * i, math.radians(a0) + st * (i + 1)
            p0 = (c[0] + r * math.cos(s), c[1] + r * math.sin(s))
            p3 = (c[0] + r * math.cos(e), c[1] + r * math.sin(e))
            p1 = (p0[0] - f * r * math.sin(s), p0[1] + f * r * math.cos(s))
            p2 = (p3[0] + f * r * math.sin(e), p3[1] - f * r * math.cos(e))
            shape.draw_bezier(q(p0), q(p1), q(p2), q(p3))

    def text(s, pos, size, layer):
        page.insert_text(q(pos), s, fontsize=size * k, oc=oc.get(layer, 0))

    for layer, a, b in ops.lines:
        shape = page.new_shape()
        shape.draw_line(q(a), q(b))
        finish(shape, layer)
        shape.commit()
    for layer, c, r, a0, a1 in ops.arcs:
        shape = page.new_shape()
        arc(shape, c, r, a0, a1)
        finish(shape, layer)
        shape.commit()
    for hinge, ang, w, mirrored in ops.doors:
        t = math.radians(ang)
        side = -1 if mirrored else 1
        up = (-math.sin(t) * side, math.cos(t) * side)
        shape = page.new_shape()
        shape.draw_line(q(hinge), q((hinge[0] + up[0] * w, hinge[1] + up[1] * w)))
        a0, a1 = (ang, ang + 90) if not mirrored else (ang - 90, ang)
        arc(shape, hinge, w, a0, a1)
        finish(shape, "A-DOOR")
        shape.commit()
    for layer, s, pos, size, _ in ops.texts:
        text(s, pos, size, layer)
    for a, b, off, label in ops.dims:
        vertical = abs(a[0] - b[0]) < 1
        d = (off, 0) if vertical else (0, off)
        p, r = (a[0] + d[0], a[1] + d[1]), (b[0] + d[0], b[1] + d[1])
        shape = page.new_shape()
        shape.draw_line(q(p), q(r))
        finish(shape, "A-DIMS")
        shape.commit()
        value = label or f"{math.dist(a, b):.0f}"
        mid = ((p[0] + r[0]) / 2, (p[1] + r[1]) / 2)
        if vertical:
            page.insert_text(q((mid[0] - 60, mid[1] - 300)), value, fontsize=180 * k, rotate=90, oc=oc.get("A-DIMS", 0))
        else:
            text(value, (mid[0] - 300, mid[1] + 60), 180, "A-DIMS")
    if ops.north:
        c, ang = ops.north
        shape = page.new_shape()
        shape.draw_circle(q(c), 600 * k)
        t = math.radians(ang)
        shape.draw_line(q((c[0] - 600 * math.cos(t), c[1] - 600 * math.sin(t))), q((c[0] + 600 * math.cos(t), c[1] + 600 * math.sin(t))))
        finish(shape, "0")
        shape.commit()
        text("N", (c[0] + 900 * math.cos(t) - 100, c[1] + 900 * math.sin(t) - 100), 300, "0")
    if scale_note:
        text(f"SCALE 1:{ratio:.0f}", (x0 + 1500, y0 + 1000), 250, "A-ANNO-TEXT")
    return doc.tobytes()

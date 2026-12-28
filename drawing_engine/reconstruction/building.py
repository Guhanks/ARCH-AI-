"""Reconstruct every floor of a drawing into the UABM."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import polygonize, unary_union

from drawing_engine.detection.elements import Elements, guessed_wall_layers, read_roles
from drawing_engine.detection.layers import RoleMap
from drawing_engine.detection.text_rules import (
    classify_title,
    clean,
    legend_mark,
    mark,
    mark_kind,
    parse_length,
    parse_schedule_row,
    parse_size,
)
from drawing_engine.detection.views import in_view
from drawing_engine.reconstruction.spaces import Label, derive_spaces
from drawing_engine.reconstruction.symbols import ArcM, SegM, group_symbols
from drawing_engine.reconstruction.walls import PRECISION, ArcWallM, WallM, WallResult, build_walls
from shared.constants import SOURCE_TOLERANCE_FACTOR
from shared.contracts.building import (
    UABM,
    Column,
    FloorLevel,
    FloorPlan,
    Opening,
    PlanLabel,
    ProjectMetadata,
    Stair,
    VerticalInformation,
    VoidSpace,
    Wall,
)
from shared.contracts.common import Issue, Provenance, Quantity
from shared.contracts.drawing import DrawingAnalysis, DrawingPrimitives, DrawingView
from shared.enums import DrawingType, LayerRole, OpeningType, OriginType, ScaleStatus, Severity
from shared.geometry_types import ArcGeometry, Transform2D
from shared.plan_geometry import from_shapely, polygons, project, to_shapely, wall_line

FLOOR_NAMES = {-1: "Basement", 0: "Ground floor", 1: "First floor", 2: "Second floor", 3: "Third floor"}


class ReconstructionBlocked(ValueError):
    """Required information is missing; ``issues`` says what to ask the user."""

    def __init__(self, issues: list[Issue]) -> None:
        super().__init__("; ".join(i.message for i in issues))
        self.issues = issues


def floor_id(index: int) -> str:
    return "GROUND" if index == 0 else (f"BASEMENT-{-index}" if index < 0 else f"FLOOR-{index}")


@dataclass
class Sheet:
    """One confirmed drawing: its linework, the reviewed analysis and the user's choices."""

    analysis: DrawingAnalysis
    prims: DrawingPrimitives
    roles: dict[str, LayerRole] = field(default_factory=dict)
    align: dict[str, tuple[float, float]] = field(default_factory=dict)


def reconstruct(
    project_id: str,
    project_name: str,
    analysis: DrawingAnalysis,
    prims: DrawingPrimitives,
    roles: dict[str, LayerRole],
    align: dict[str, tuple[float, float]] | None = None,
) -> UABM:
    """Build the UABM from a single drawing file."""
    return reconstruct_sheets(project_id, project_name, [Sheet(analysis, prims, roles, align or {})])


def reconstruct_sheets(project_id: str, project_name: str, sheets: list[Sheet]) -> UABM:
    """Build the UABM for all floor-plan views on all sheets.

    Every analysis must already carry the confirmed scale and view assignments.
    Sheets without a floor plan still contribute their door and window schedules.
    """
    read = [read_roles(s.prims, s.roles, s.analysis.scale.metres_per_unit) for s in sheets]
    maps = [roles for _, roles, _ in read]
    by_floor: dict[int, tuple[int, list[DrawingView]]] = {}
    issues: list[Issue] = []
    any_plan = any(v.drawing_type is DrawingType.FLOOR_PLAN for s in sheets for v in s.analysis.views)
    for i, (sheet, role_map) in enumerate(zip(sheets, maps, strict=True)):
        plans = [v for v in sheet.analysis.views if v.drawing_type is DrawingType.FLOOR_PLAN]
        if not plans and any_plan:
            continue
        _require(sheet.analysis, plans, role_map, guessed_wall_layers(read[i][0], sheet.roles))
        issues += _outside_views(sheet.analysis, sheet.prims, role_map, 0.6 / sheet.analysis.scale.metres_per_unit)
        for v in plans:
            owner, views = by_floor.setdefault(v.floor_index, (i, []))
            if owner != i:
                name = FLOOR_NAMES.get(v.floor_index, f"Floor {v.floor_index}")
                raise ReconstructionBlocked(
                    [Issue(code="DUPLICATE_FLOOR", severity=Severity.ERROR, needs_user=True,
                           message=f"{name} is on two drawings. Correct the floor numbers or remove one drawing.")]
                )  # fmt: skip
            views.append(v)

    schedule, found = _schedule([s.prims for s in sheets])
    issues += found
    floors: list[FloorPlan] = []
    base_corners = base_strong = None
    for index in sorted(by_floor, key=lambda i: (abs(i), i)):
        owner, views = by_floor[index]
        sheet, role_map = sheets[owner], maps[owner]
        prims, align, drawing_id = sheet.prims, sheet.align, sheet.analysis.drawing_id
        scale = sheet.analysis.scale.metres_per_unit
        bounds = _union_bounds(views)
        view = views[0].model_copy(update={"bounds": bounds})
        chosen = align.get(views[0].view_id)
        tf = Transform2D(scale=scale, origin=chosen or bounds[:2], source_unit=prims.unit_name or "unit")
        shapes = read[owner][2]
        floor, found = _floor(index, view, prims, role_map, shapes, tf, drawing_id, schedule)
        corners, strong = _anchor_points(floor)
        if base_corners is None:
            base_corners, base_strong = corners, strong
        elif not chosen:
            shift, support = _best_shift(base_corners, corners)
            if support >= 3:
                # Rebuild from source with the new origin; never transform twice.
                t = floor.transform
                moved = Transform2D(
                    scale=scale,
                    origin=(t.origin[0] - shift[0] / scale, t.origin[1] - shift[1] / scale),
                    source_unit=t.source_unit,
                )
                floor, found = _floor(index, view, prims, role_map, shapes, moved, drawing_id, schedule)
                # Matching outlines alone prove little: two equal rectangles always match.
                # A stair or column in the same place is real evidence.
                fixed = _matches(base_strong, [(x + shift[0], y + shift[1]) for x, y in strong]) >= 3
                how = (
                    "matching stairs or columns." if fixed
                    else f"{support} matching corners only. Confirm it, or pick a reference point on both plans."
                )  # fmt: skip
                found.append(
                    Issue(
                        code="FLOOR_ALIGNMENT_DERIVED" if fixed else "FLOOR_ALIGNMENT_UNCONFIRMED",
                        severity=Severity.INFO if fixed else Severity.WARNING,
                        message=f"{floor.name} was lined up with the floor below using {how}",
                        element_ids=[floor.floor_id],
                        needs_user=not fixed,
                    )
                )
            else:
                found.append(
                    Issue(
                        code="FLOOR_ALIGNMENT_UNKNOWN",
                        severity=Severity.ERROR,
                        message=f"{floor.name} could not be lined up with the floor below. "
                        "Pick the same reference point on both plans.",
                        element_ids=[floor.floor_id],
                        needs_user=True,
                    )
                )
        floors.append(floor)
        issues += found

    floors.sort(key=lambda f: f.level_index)
    kind = max((s.prims.source_kind for s in sheets), key=lambda k: SOURCE_TOLERANCE_FACTOR[k])
    units = {s.prims.unit_name for s in sheets if s.prims.unit_name}
    uabm = UABM(
        metadata=ProjectMetadata(
            project_id=project_id,
            name=project_name,
            source_units=", ".join(sorted(units)) or None,
            source_kind=kind,
            source_file_ids=[s.analysis.drawing_id for s in sheets],
        ),
        scale_status=ScaleStatus.CONFIRMED,
        floors=floors,
        vertical=VerticalInformation(levels=[FloorLevel(floor_id=f.floor_id) for f in floors]),
        issues=issues,
    )
    if kind == "RASTER":
        uabm.issues.append(
            Issue(
                code="SCAN_NOT_REVIEWED",
                severity=Severity.ERROR,
                message="The plan came from a scan. Check every wall and opening, then confirm the review.",
                needs_user=True,
            )
        )
    uabm.building.storeys = len(floors)
    return uabm


def _require(analysis: DrawingAnalysis, plans: list[DrawingView], roles: RoleMap, guessed: str) -> None:
    missing = []
    if analysis.scale.metres_per_unit is None or analysis.scale.status is not ScaleStatus.CONFIRMED:
        missing.append(("SCALE_UNCONFIRMED", "Confirm the drawing scale before reconstruction."))
    if guessed:
        missing.append(("WALL_LAYER_UNKNOWN", f"Confirm that the walls are on {guessed}, or choose another layer."))
    elif not roles.has(LayerRole.WALL):
        missing.append(("WALL_LAYER_UNKNOWN", "Choose which layer contains the walls."))
    if not plans:
        missing.append(("NO_FLOOR_PLAN", "Mark at least one part of the drawing as a floor plan."))
    if any(v.floor_index is None for v in plans):
        missing.append(("FLOOR_UNKNOWN", "Say which floor each plan shows."))
    if missing:
        raise ReconstructionBlocked(
            [Issue(code=c, severity=Severity.ERROR, message=m, needs_user=True) for c, m in missing]
        )


def _outside_views(analysis, prims, roles: RoleMap, margin: float) -> list[Issue]:
    """Wall lines that belong to no detected plan are reported, never dropped silently."""
    lost = [
        ln.id
        for ln in prims.lines
        if roles.element(ln) is LayerRole.WALL
        and not any(
            in_view(v, ((ln.p0[0] + ln.p1[0]) / 2, (ln.p0[1] + ln.p1[1]) / 2), margin) for v in analysis.views
        )
    ]
    if not lost:
        return []
    return [
        Issue(
            code="WALLS_OUTSIDE_PLANS",
            severity=Severity.WARNING,
            message=f"{len(lost)} wall line(s) lie outside every detected plan and were not used.",
            element_ids=lost[:50],
            needs_user=True,
        )
    ]


def _union_bounds(views: list[DrawingView]):
    bs = [v.bounds for v in views]
    return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)


# -- one floor --------------------------------------------------------------
def _floor(
    index: int,
    view: DrawingView,
    prims: DrawingPrimitives,
    roles: RoleMap,
    shapes: Elements,
    tf: Transform2D,
    drawing_id: str,
    schedule: dict[str, tuple[float, float, float | None]],
) -> tuple[FloorPlan, list[Issue]]:
    margin = 0.6 / tf.scale
    prec = PRECISION[prims.source_kind]
    segs: dict[LayerRole, list[SegM]] = defaultdict(list)
    arcs: dict[LayerRole, list[ArcM]] = defaultdict(list)
    arc_inserts: dict[LayerRole, list[str | None]] = defaultdict(list)
    for ln in prims.lines:
        mid = ((ln.p0[0] + ln.p1[0]) / 2, (ln.p0[1] + ln.p1[1]) / 2)
        if in_view(view, mid, margin):
            segs[roles.element(ln)].append(
                SegM(np.array(tf.apply(ln.p0)), np.array(tf.apply(ln.p1)), ln.id, ln.insert_id)
            )
    for a in prims.arcs:
        if in_view(view, a.center, margin):
            role = roles.element(a)
            arcs[role].append(
                ArcM(np.array(tf.apply(a.center)), a.radius * tf.scale, a.start_angle, a.end_angle, a.id)
            )
            arc_inserts[role].append(a.insert_id)

    symbols = group_symbols(OpeningType.DOOR, segs[LayerRole.DOOR], arcs[LayerRole.DOOR], arc_inserts[LayerRole.DOOR])
    symbols += group_symbols(
        OpeningType.WINDOW, segs[LayerRole.WINDOW], arcs[LayerRole.WINDOW], arc_inserts[LayerRole.WINDOW]
    )
    columns = _columns(prims, roles, segs[LayerRole.COLUMN], arcs[LayerRole.COLUMN], shapes, view, margin, tf)
    result = build_walls(segs[LayerRole.WALL], arcs[LayerRole.WALL], symbols, columns, prec)

    tag = "G" if index == 0 else (f"B{-index}" if index < 0 else str(index))
    fid = floor_id(index)
    floor = FloorPlan(
        floor_id=fid,
        name=FLOOR_NAMES.get(index, f"Floor {index}"),
        level_index=index,
        source_drawing_id=drawing_id,
        source_view_id=view.view_id,
        transform=tf,
    )
    _add_walls(floor, result, tag, drawing_id)
    floor.columns = [
        Column(
            column_id=f"C-{tag}-{i:02d}", floor_id=fid, boundary=from_shapely(p),
            provenance=Provenance(origin_type=OriginType.CONFIRMED, source_drawing_id=drawing_id, confidence=0.9),
        )
        for i, p in enumerate(columns, 1)
    ]  # fmt: skip
    floor.stairs = _stairs(segs[LayerRole.STAIR], fid, tag, drawing_id)
    floor.voids = _drawn_voids(segs[LayerRole.VOID], fid, tag, drawing_id)

    texts = [
        Label(t.text, tf.apply(t.position), t.id)
        for t in prims.texts
        if in_view(view, t.position, margin * 3) and roles.of(t.layer, t.block) is not LayerRole.IGNORE
    ]
    issues = _tag_openings(floor, texts, schedule)
    labels = [
        t for t in texts
        if not classify_title(t.text) and not mark(t.text) and not parse_length(t.text) and not legend_mark(t.text)
        and any(c.isalpha() for c in t.text)
    ]  # fmt: skip
    floor.labels = [PlanLabel(text=t.text, position=_r(t.position), source_id=t.source_id) for t in labels]
    if _split_garden_walls(floor, tag):
        derive_spaces(floor)
    issues += derive_spaces(floor)
    issues += _detection_issues(result, floor)
    issues += _room_sizes(floor, texts)
    return floor, issues


def _split_garden_walls(floor: FloorPlan, tag: str) -> bool:
    """Cut a wall where it leaves the building and runs on to the plot boundary.

    The part inside stays a building wall. The rest encloses nothing, so it becomes a wall of its own.
    """
    probe = floor.model_copy(deep=True)
    derive_spaces(probe)
    if not probe.footprint:
        return False
    inside = unary_union([to_shapely(p) for p in probe.footprint]).buffer(0.01)
    cut = False
    for wall in list(floor.walls):
        if wall.arc is not None:
            continue
        a, b = np.array(wall.start_point), np.array(wall.end_point)
        length = float(np.hypot(*(b - a)))
        kept = LineString([a, b]).intersection(inside)
        if kept.geom_type != "LineString" or kept.is_empty or length - kept.length < 0.35:
            continue
        axis = (b - a) / length
        s0, s1 = sorted(float((np.array(q) - a) @ axis) for q in (kept.coords[0], kept.coords[-1]))
        others = [w for w in floor.walls if w is not wall and w.arc is None]
        for at_start, face in ((True, s0), (False, s1)):
            if (face if at_start else length - face) < 0.35:
                continue
            tail = (0.0, face) if at_start else (face, length)
            if any(tail[0] < opening_offset(wall, o) < tail[1] for o in floor.openings if o.wall_id == wall.wall_id):
                continue
            way = 1 if at_start else -1
            # The building part ends on the centreline of the wall it meets, like every other corner.
            meets = [
                s for w in others
                if (s := _crossing(a, axis, w)) is not None and -0.02 <= way * (s - face) <= w.thickness + 0.05
            ]  # fmt: skip
            corner = min(meets, key=lambda s: abs(s - face), default=face)
            floor.walls.append(
                Wall(
                    wall_id=f"W-{tag}-{len(floor.walls) + 1:03d}", floor_id=floor.floor_id, thickness=wall.thickness,
                    start_point=_r(a + axis * tail[0]), end_point=_r(a + axis * tail[1]),
                    provenance=wall.provenance.model_copy(update={"note": "runs from the building to the boundary"}),
                )
            )  # fmt: skip
            if at_start:
                wall.start_point = _r(a + axis * corner)
            else:
                wall.end_point = _r(a + axis * corner)
            cut = True
    return cut


def _crossing(a: np.ndarray, axis: np.ndarray, wall: Wall) -> float | None:
    """Distance from ``a`` along ``axis`` at which another wall's centreline is crossed."""
    p, q = np.array(wall.start_point), np.array(wall.end_point)
    d = q - p
    cross = float(axis[0] * d[1] - axis[1] * d[0])
    if abs(cross) < 0.05 * float(np.hypot(*d)):
        return None
    r = p - a
    along = float(r[0] * axis[1] - r[1] * axis[0]) / cross
    if not -0.2 <= along * float(np.hypot(*d)) <= float(np.hypot(*d)) + 0.2:
        return None
    return float(r[0] * d[1] - r[1] * d[0]) / cross


def _room_sizes(floor: FloorPlan, texts: list[Label]) -> list[Issue]:
    """Compare rooms with the size written in them. It is an independent check of scale and walls."""
    wrong = []
    for room in floor.rooms:
        shape = to_shapely(room.boundary)
        written = [s for t in texts if (s := parse_size(t.text)) and shape.contains(Point(t.position))]
        box = shape.minimum_rotated_rectangle
        # In an L-shaped or open-plan space the text describes only a part of it.
        if len(written) != 1 or shape.area < 0.93 * box.area:
            continue
        x, y = box.exterior.coords.xy
        got = sorted(math.hypot(x[i + 1] - x[i], y[i + 1] - y[i]) for i in (0, 1))
        want = sorted(written[0])
        if any(abs(g - w) > max(0.1, 0.05 * w) for g, w in zip(got, want, strict=True)):
            wrong.append((room, want, got))
    return [
        Issue(
            code="ROOM_SIZE_DIFFERS",
            severity=Severity.WARNING,
            message=f"{room.label or room.room_id} is written as {want[0]:.2f} x {want[1]:.2f} m "
            f"but measures {got[0]:.2f} x {got[1]:.2f} m.",
            element_ids=[room.room_id],
            needs_user=True,
        )
        for room, want, got in wrong
    ]


def _add_walls(floor: FloorPlan, result: WallResult, tag: str, drawing_id: str) -> None:
    items: list[WallM | ArcWallM] = [*result.walls, *result.arcs]

    def key(w):
        if isinstance(w, WallM):
            x, y = w.at((w.s0 + w.s1) / 2)
        else:
            x, y = w.center
        return round(-y, 2), round(x, 2)

    count = Counter()
    for i, w in enumerate(sorted(items, key=key), 1):
        wid = f"W-{tag}-{i:03d}"
        prov = Provenance(
            origin_type=OriginType.CONFIRMED,
            source_drawing_id=drawing_id,
            source_element_ids=w.ids[:40],
            confidence=w.confidence,
            note=getattr(w, "note", None),
        )
        if isinstance(w, WallM):
            wall = Wall(
                wall_id=wid, floor_id=floor.floor_id, start_point=_r(w.at(w.s0)), end_point=_r(w.at(w.s1)),
                thickness=round(w.thickness, 4), provenance=prov,
            )  # fmt: skip
        else:
            arc = ArcGeometry(
                center=_r(w.center), radius=float(w.radius), start_angle=w.a0, end_angle=w.a1
            )
            pts = arc.points()
            wall = Wall(
                wall_id=wid, floor_id=floor.floor_id, start_point=_r(pts[0]), end_point=_r(pts[-1]), arc=arc,
                thickness=round(w.thickness, 4), provenance=prov,
            )  # fmt: skip
        floor.walls.append(wall)
        for o in sorted(w.openings, key=lambda o: o.s0):
            if isinstance(w, WallM):
                centre, width = w.at((o.s0 + o.s1) / 2), o.s1 - o.s0
            else:
                mid = math.radians(w.a0 + (o.s0 + o.s1) / 2)
                centre = (w.center[0] + w.radius * math.cos(mid), w.center[1] + w.radius * math.sin(mid))
                width = math.radians(o.s1 - o.s0) * w.radius
            count[o.kind] += 1
            floor.openings.append(
                Opening(
                    opening_id=f"{o.kind.value[0]}-{tag}-{count[o.kind]:03d}",
                    wall_id=wid,
                    opening_type=o.kind,
                    center=_r(centre),
                    width=round(float(width), 4),
                    provenance=Provenance(
                        origin_type=OriginType.CONFIRMED,
                        source_drawing_id=drawing_id,
                        source_element_ids=o.ids[:40],
                        confidence=o.confidence,
                        note=o.note,
                    ),
                )
            )


def _r(p) -> tuple[float, float]:
    return round(float(p[0]), 5), round(float(p[1]), 5)


def _columns(prims, roles, segs, arcs, found: Elements, view, margin, tf) -> list[Polygon]:
    shapes = [
        Polygon([tf.apply(p) for p in h.boundary]).buffer(0)
        for h in prims.hatches
        if roles.of(h.layer) is LayerRole.COLUMN and in_view(view, h.boundary[0], margin)
    ]
    shapes += [Polygon([tf.apply(p) for p in c]) for c in found.columns if in_view(view, c[0], margin)]
    if segs:
        merged = unary_union([LineString([s.p0, s.p1]) for s in segs])
        shapes += list(polygonize(merged))
    shapes += [Point(a.center).buffer(a.radius, quad_segs=16) for a in arcs if a.sweep > 359]
    merged = polygons(unary_union([s.buffer(0.001) for s in shapes])) if shapes else []
    return [p.buffer(-0.001).simplify(0.002) for p in merged if 0.01 <= p.area <= 6]


def _stairs(segs: list[SegM], fid: str, tag: str, drawing_id: str) -> list[Stair]:
    if not segs:
        return []
    blob = unary_union([LineString([s.p0, s.p1]).buffer(0.2) for s in segs])
    out = []
    for i, area in enumerate(polygons(blob), 1):
        inside = [s for s in segs if area.contains(Point((s.p0 + s.p1) / 2))]
        hull = MultiPoint([tuple(p) for s in inside for p in (s.p0, s.p1)]).convex_hull
        if not isinstance(hull, Polygon) or hull.area < 1:
            continue
        lengths = Counter(round(s.length, 1) for s in inside)
        out.append(
            Stair(
                stair_id=f"S-{tag}-{i:02d}", floor_id=fid, boundary=from_shapely(hull),
                tread_count=lengths.most_common(1)[0][1] if lengths else None,
                provenance=Provenance(origin_type=OriginType.CONFIRMED, source_drawing_id=drawing_id, confidence=0.7),
            )
        )  # fmt: skip
    return out


def _drawn_voids(segs: list[SegM], fid: str, tag: str, drawing_id: str) -> list[VoidSpace]:
    shapes = polygonize(unary_union([LineString([s.p0, s.p1]) for s in segs])) if segs else []
    return [
        VoidSpace(
            void_id=f"V-{tag}-D{i}", floor_id=fid, boundary=from_shapely(p),
            provenance=Provenance(origin_type=OriginType.CONFIRMED, source_drawing_id=drawing_id,
                                  source_element_ids=[s.id for s in segs][:20]),
        )
        for i, p in enumerate(shapes, 1) if p.area > 0.4
    ]  # fmt: skip


def _detection_issues(result: WallResult, floor: FloorPlan) -> list[Issue]:
    issues = []
    if result.unhosted:
        issues.append(
            Issue(
                code="SYMBOL_WITHOUT_WALL",
                severity=Severity.WARNING,
                message=f"{floor.name}: {len(result.unhosted)} door or window symbol(s) could not be placed on a wall.",
                element_ids=[i for s in result.unhosted for i in s.ids[:1]],
                needs_user=True,
            )
        )
    unsure = [o.opening_id for o in floor.openings if (o.provenance.confidence or 0) < 0.6]
    if unsure:
        issues.append(
            Issue(
                code="UNMARKED_OPENING",
                severity=Severity.WARNING,
                message=f"{floor.name}: {len(unsure)} wall gap(s) have no door or window symbol. "
                "Check whether they are real openings.",
                element_ids=unsure,
                needs_user=True,
            )
        )
    if result.objects:
        issues.append(
            Issue(
                code="SMALL_SHAPES_IGNORED",
                severity=Severity.INFO,
                message=f"{floor.name}: {result.objects} small shape(s) standing free in a room were taken for "
                "furniture or fittings, not walls.",
            )
        )
    if result.duplicates:
        issues.append(
            Issue(
                code="DUPLICATE_LINES",
                severity=Severity.INFO,
                message=f"{floor.name}: {result.duplicates} duplicate wall line(s) were ignored.",
            )
        )
    return issues


# -- schedule and tags ------------------------------------------------------
def _schedule(drawings: list[DrawingPrimitives]):
    """Read door/window sizes from text rows. Conflicting rows are reported, not merged."""
    rows: dict[str, tuple[float, float, float | None]] = {}
    issues = []
    texts = []
    for prims in drawings:
        lines: dict[int, list] = defaultdict(list)
        for t in prims.texts:
            lines[round(t.position[1] / max(t.height * 0.8, 1e-9))].append(t)
        texts += [clean(t.text) for t in prims.texts]
        for row in lines.values():
            if not any(legend_mark(t.text) for t in row):
                texts.append(" ".join(clean(t.text) for t in sorted(row, key=lambda t: t.position[0])))
        texts += _table_rows(prims)
    clash: dict[str, set[tuple[float, float]]] = defaultdict(set)
    for text in texts:
        found = parse_schedule_row(text)
        if not found:
            continue
        tag, w, h, sill = found
        if tag in rows and (abs(rows[tag][0] - w) > 0.005 or abs(rows[tag][1] - h) > 0.005):
            clash[tag] |= {rows[tag][:2], (w, h)}
        elif tag not in rows or rows[tag][2] is None:
            rows[tag] = (w, h, sill)
    for tag in sorted(clash):
        rows.pop(tag, None)
        issues.append(
            Issue(
                code="INCONSISTENT_SCHEDULE",
                severity=Severity.ERROR,
                message=f"The schedule lists more than one size for {tag}: "
                + ", ".join(f"{w * 1000:.0f} x {h * 1000:.0f} mm" for w, h in sorted(clash[tag]))
                + ". Confirm the correct size.",
                needs_user=True,
            )
        )
    return rows, issues


def _table_rows(prims: DrawingPrimitives) -> list[str]:
    """Rows of a list whose name and size stand in separate cells, as one text each.

    Several lists often stand side by side, so a size belongs to the nearest name on its left.
    """
    heads = [(t, tag) for t in prims.texts if (tag := legend_mark(t.text)) and not parse_size(t.text)]
    out = []
    for size in prims.texts:
        if not parse_size(size.text) or not re.match(r"^\s*\d", size.text):
            continue
        row = [
            (size.position[0] - t.position[0], tag) for t, tag in heads
            if abs(t.position[1] - size.position[1]) < 0.7 * max(t.height, size.height) and t.position[0] < size.position[0]
        ]  # fmt: skip
        if row:
            out.append(f"{min(row)[1]} {clean(size.text)}")
    return out


def _tag_openings(floor: FloorPlan, texts: list[Label], schedule) -> list[Issue]:
    issues = []
    walls = {w.wall_id: w for w in floor.walls}
    marks = [(mark(t.text), t.position) for t in texts if mark(t.text)]
    for tag, pos in marks:
        kind = mark_kind(tag)
        kinds = {"D": (OpeningType.DOOR,), "W": (OpeningType.WINDOW,), "V": (OpeningType.WINDOW, OpeningType.VENTILATOR)}[kind]
        near = [o for o in floor.openings if o.opening_type in kinds and o.tag is None]
        best = min(near, key=lambda o: math.dist(o.center, pos), default=None)
        if best is None or math.dist(best.center, pos) > max(1.2, best.width):
            continue
        best.tag = tag
        if kind == "V":
            best.opening_type = OpeningType.VENTILATOR
        if tag not in schedule:
            continue
        width, height, sill = schedule[tag]
        if abs(width - best.width) > 0.05:
            issues.append(
                Issue(
                    code="INCONSISTENT_SCHEDULE",
                    severity=Severity.ERROR,
                    message=f"{tag} is {width * 1000:.0f} mm wide in the schedule but "
                    f"{best.width * 1000:.0f} mm on the plan.",
                    element_ids=[best.opening_id],
                    needs_user=True,
                )
            )
            continue
        if sill is None:
            best.scheduled_height = round(height, 4)
        else:
            best.sill_height = Quantity.confirmed(sill, f"schedule {tag}")
            best.head_height = Quantity.confirmed(round(sill + height, 4), f"schedule {tag}")
        assert best.wall_id in walls
    return issues


# -- floor alignment --------------------------------------------------------
def _anchor_points(floor: FloorPlan) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """All corners, and the subset belonging to stairs and columns."""
    strong = [p for s in floor.stairs for p in s.boundary.exterior]
    strong += [p for c in floor.columns for p in c.boundary.exterior]
    outline = [p for poly in floor.footprint for ring in (poly.exterior, *poly.holes) for p in ring]
    return outline + strong, strong


def _matches(base, other, tol: float = 0.02) -> int:
    if len(base) == 0 or len(other) == 0:
        return 0
    d = np.hypot(*(np.asarray(other)[:, None] - np.asarray(base)[None]).transpose(2, 0, 1))
    return int((d.min(axis=1) <= tol).sum())


def _best_shift(base, other, tol: float = 0.02) -> tuple[tuple[float, float], int]:
    """Translation that lines up the most corners. Ambiguous ties count as no match."""
    if not base or not other:
        return (0.0, 0.0), 0
    b, o = np.asarray(base), np.asarray(other)
    diff = (b[:, None, :] - o[None, :, :]).reshape(-1, 2)
    keys = np.round(diff / tol).astype(int)
    votes = Counter(map(tuple, keys))
    scored = []
    for k, _ in votes.most_common(12):
        near = diff[np.abs(keys - k).max(axis=1) <= 1]
        shift = np.median(near, axis=0)
        moved = o + shift
        hits = _matches(b, moved, tol)
        scored.append((hits, tuple(float(v) for v in shift)))
    scored.sort(key=lambda s: -s[0])
    best = scored[0]
    rivals = [s for s in scored[1:] if s[0] == best[0] and math.dist(s[1], best[1]) > 0.1]
    if rivals:
        return best[1], 0
    return best[1], best[0]


def opening_offset(wall: Wall, opening: Opening) -> float:
    return project(wall.centreline(), opening.center)


def host_length(wall: Wall) -> float:
    return wall_line(wall).length

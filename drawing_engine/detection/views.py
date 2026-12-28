"""Split one drawing into separate plans, sections and elevations.

Architects often place every sheet side by side in one modelspace. Linework is
grouped by proximity, then groups sharing a title are merged, so a floor made of
detached blocks stays one view.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import ndimage

from drawing_engine.detection.layers import RoleMap
from drawing_engine.detection.text_rules import classify_title, clean
from shared.contracts.drawing import DrawingPrimitives, DrawingView
from shared.enums import DrawingType, LayerRole

BUILDING_ROLES = {
    LayerRole.WALL,
    LayerRole.DOOR,
    LayerRole.WINDOW,
    LayerRole.COLUMN,
    LayerRole.STAIR,
}
EXCLUDED_WHEN_UNKNOWN = {
    LayerRole.IGNORE,
    LayerRole.TEXT,
    LayerRole.DIMENSION,
    LayerRole.GRID,
    LayerRole.SITE,
    LayerRole.ROAD,
    LayerRole.NORTH,
}
GAP_METRES = 2.0

Box = tuple[float, float, float, float]


def _merge(a: Box, b: Box) -> Box:
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def _distance(box: Box, p: tuple[float, float]) -> float:
    dx = max(box[0] - p[0], 0, p[0] - box[2])
    dy = max(box[1] - p[1], 0, p[1] - box[3])
    return math.hypot(dx, dy)


def find_views(
    prims: DrawingPrimitives, roles: RoleMap, metres_per_unit: float | None
) -> list[DrawingView]:
    segments = []
    use_roles = roles.has(LayerRole.WALL)
    for line in prims.lines:
        role = roles.of(line.layer, line.block)
        if (role in BUILDING_ROLES) if use_roles else (role not in EXCLUDED_WHEN_UNKNOWN):
            segments.append((*line.p0, *line.p1))
    if not segments:
        return []
    boxes = _cluster(np.asarray(segments, dtype=float), metres_per_unit)
    if not boxes:
        return []

    titles = []
    for text in prims.texts:
        found = classify_title(text.text)
        if found and roles.of(text.layer, text.block) is not LayerRole.IGNORE:
            titles.append((text, *found))

    # A scan has no reliable scale, so gaps cannot be judged in metres. Its linework
    # is one plan unless the sheet clearly names several.
    scan = prims.source_kind == "RASTER"
    if scan and len(titles) <= 1:
        whole = boxes[0]
        for box in boxes[1:]:
            whole = _merge(whole, box)
        boxes = [whole]

    # Attach each cluster to its nearest title, if one is reasonably close.
    grouped: dict[str, tuple[Box, tuple | None]] = {}
    for i, box in enumerate(boxes):
        size = max(box[2] - box[0], box[3] - box[1])
        best = min(titles, key=lambda t: _distance(box, t[0].position), default=None)
        if best and (scan or _distance(box, best[0].position) <= 0.6 * size):
            key = best[0].id
        else:
            key, best = f"cluster-{i}", None
        if key in grouped:
            grouped[key] = (_merge(grouped[key][0], box), best)
        else:
            grouped[key] = (box, best)

    # Schedules contain no walls, so they never form a cluster but still matter.
    used = {key for key in grouped}
    views = []
    largest = max((b[2] - b[0]) * (b[3] - b[1]) for b, _ in grouped.values())
    for box, title in sorted(grouped.values(), key=lambda g: (-round(g[0][3], 3), g[0][0])):
        area = (box[2] - box[0]) * (box[3] - box[1])
        if title is None and area < 0.02 * largest:
            continue
        kind, floor = (title[1], title[2]) if title else (DrawingType.UNKNOWN, None)
        views.append(
            DrawingView(
                view_id=f"VIEW-{len(views) + 1:02d}",
                bounds=box,
                drawing_type=kind,
                title=clean(title[0].text) if title else None,
                floor_index=floor,
                confidence=0.9 if title and (floor is not None or kind != DrawingType.FLOOR_PLAN) else 0.4 if title else 0.2,
            )
        )
    for text, kind, _ in titles:
        if kind is DrawingType.SCHEDULE and text.id not in used:
            x, y = text.position
            pad = text.height * 40
            views.append(
                DrawingView(
                    view_id=f"VIEW-{len(views) + 1:02d}",
                    bounds=(x - pad, y - pad, x + pad, y + pad),
                    drawing_type=kind,
                    title=clean(text.text),
                    confidence=0.8,
                )
            )
    return views


def _cluster(seg: np.ndarray, metres_per_unit: float | None) -> list[Box]:
    lo = np.minimum(seg[:, :2], seg[:, 2:]).min(axis=0)
    hi = np.maximum(seg[:, :2], seg[:, 2:]).max(axis=0)
    diagonal = float(np.hypot(*(hi - lo))) or 1.0
    gap = GAP_METRES / metres_per_unit if metres_per_unit else diagonal * 0.025
    cell = max(gap / 2, diagonal / 3000)
    shape = np.ceil((hi - lo) / cell).astype(int) + 1
    grid = np.zeros(shape, dtype=bool)
    length = np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1])
    for (x0, y0, x1, y1), d in zip(seg, length, strict=True):
        n = max(2, int(d / cell * 2) + 1)
        t = np.linspace(0, 1, n)
        ix = ((x0 + (x1 - x0) * t - lo[0]) / cell).astype(int)
        iy = ((y0 + (y1 - y0) * t - lo[1]) / cell).astype(int)
        grid[ix, iy] = True
    labels, count = ndimage.label(grid, structure=np.ones((3, 3)))
    mid = ((seg[:, :2] + seg[:, 2:]) / 2 - lo) / cell
    # A midpoint cell is always marked because the samples are half a cell apart.
    ids = labels[np.clip(mid[:, 0].astype(int), 0, shape[0] - 1), np.clip(mid[:, 1].astype(int), 0, shape[1] - 1)]
    out = []
    for k in range(1, count + 1):
        part = seg[ids == k]
        if len(part) < 4:
            continue
        xs, ys = part[:, [0, 2]], part[:, [1, 3]]
        out.append((float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())))
    return out


def in_view(view: DrawingView, p: tuple[float, float], margin: float) -> bool:
    b = view.bounds
    return b[0] - margin <= p[0] <= b[2] + margin and b[1] - margin <= p[1] <= b[3] + margin

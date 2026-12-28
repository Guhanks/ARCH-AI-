"""First pass over a drawing: layers, views, scale and north. Creates no geometry."""

from __future__ import annotations

from drawing_engine.detection.elements import guessed_wall_layers, read_roles
from drawing_engine.detection.north import find_north
from drawing_engine.detection.views import find_views
from drawing_engine.reconstruction.scale import detect_scale
from shared.contracts.common import Issue
from shared.contracts.drawing import DrawingAnalysis, DrawingPrimitives
from shared.enums import DrawingType, LayerRole, ScaleStatus, Severity


def analyse(
    drawing_id: str,
    prims: DrawingPrimitives,
    confirmed_roles: dict[str, LayerRole] | None = None,
    metres_per_unit: float | None = None,
) -> DrawingAnalysis:
    """``metres_per_unit`` is a scale the user has already stated; it replaces the detected one
    wherever sizes matter, but never the record of what was detected."""
    scale, issues = detect_scale(prims)
    metres = metres_per_unit or scale.metres_per_unit or prims.metres_per_unit
    layers, roles, elements = read_roles(prims, confirmed_roles or {}, metres)
    views = find_views(prims, roles, metres)
    north = find_north(prims, roles)

    if prims.source_kind == "RASTER":
        issues.append(
            _ask("SCAN_NEEDS_REVIEW", "This is a scan. Doors, curves and small details may be missing, so every "
                 "wall and opening must be checked against the original.", Severity.WARNING)
        )
    guessed = guessed_wall_layers(layers, confirmed_roles or {})
    if guessed:
        issues.append(
            _ask("WALL_LAYER_UNKNOWN", "The layer names do not say where the walls are. Judging by the lines, they are on "
                 f"{guessed}. Confirm this, or choose another layer.")
        )  # fmt: skip
    elif not roles.has(LayerRole.WALL):
        issues.append(
            _ask("WALL_LAYER_UNKNOWN", "No layer was recognised as walls. Choose the wall layer.")
        )
    if elements.summary():
        issues.append(
            Issue(code="LINES_SORTED_BY_SHAPE", severity=Severity.INFO,
                  message=f"Some lines were recognised by their shape, whatever their layer: {elements.summary()}.")
        )  # fmt: skip
    if scale.status is ScaleStatus.UNKNOWN:
        issues.append(
            _ask("SCALE_UNKNOWN", "The scale could not be established. Enter it or measure a known length.")
        )
    elif scale.status is ScaleStatus.DERIVED:
        issues.append(
            _ask("SCALE_UNCONFIRMED", f"The scale comes from one source only ({scale.source}). Please confirm it.",
                 Severity.WARNING)
        )
    plans = [v for v in views if v.drawing_type is DrawingType.FLOOR_PLAN]
    unknown = [v for v in views if v.drawing_type is DrawingType.UNKNOWN]
    if not views:
        issues.append(_ask("NO_PLAN_FOUND", "No building linework was found in this drawing."))
    elif unknown or not plans or any(v.floor_index is None for v in plans):
        issues.append(
            _ask("VIEW_UNCONFIRMED", "Confirm what each part of the drawing shows and which floor it is.",
                 Severity.WARNING)
        )
    indices = [v.floor_index for v in plans if v.floor_index is not None]
    if len(indices) != len(set(indices)):
        issues.append(_ask("DUPLICATE_FLOOR", "Two plans have the same floor. Correct the floor numbers."))
    if indices and sorted(set(indices)) != list(range(min(indices), max(indices) + 1)):
        issues.append(
            _ask("MISSING_FLOOR_PLAN", "A floor plan is missing between the floors supplied.")
        )
    if not north:
        issues.append(
            _ask("NORTH_UNKNOWN", "No north arrow was found. Set north, or mark it as unknown.",
                 Severity.WARNING)
        )
    elif _disagree([c.angle for c in north]):
        issues.append(_ask("NORTH_CONFLICT", "The north arrows in this drawing disagree. Set north yourself."))

    return DrawingAnalysis(
        drawing_id=drawing_id,
        source_kind=prims.source_kind,
        layers=layers,
        views=views,
        scale=scale,
        north_candidates=north,
        counts={
            "lines": len(prims.lines),
            "arcs": len(prims.arcs),
            "texts": len(prims.texts),
            "dimensions": len(prims.dimensions),
            "blocks": len(prims.inserts),
            **{f"skipped: {k}": v for k, v in prims.skipped.items()},
        },
        issues=issues,
    )


def _disagree(angles: list[float]) -> bool:
    return any(abs((a - angles[0] + 180) % 360 - 180) > 5 for a in angles)


def _ask(code: str, message: str, severity: Severity = Severity.ERROR) -> Issue:
    return Issue(code=code, severity=severity, message=message, needs_user=True)

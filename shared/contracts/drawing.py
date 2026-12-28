"""Contracts for source drawings: primitives, views, layer roles and scale.

Primitives stay in source units. Conversion to metres happens once, through a
``Transform2D``, during reconstruction.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from shared.contracts.common import Contract, Evidence, Issue
from shared.enums import DrawingType, LayerRole, ScaleStatus
from shared.geometry_types import Point2

SourceKind = Literal["DXF", "PDF_VECTOR", "RASTER"]


class LinePrimitive(Contract):
    id: str
    p0: Point2
    p1: Point2
    layer: str
    block: str | None = None
    insert_id: str | None = None


class ArcPrimitive(Contract):
    """Counter-clockwise from start_angle to end_angle, degrees. 360 sweep = circle."""

    id: str
    center: Point2
    radius: float
    start_angle: float
    end_angle: float
    layer: str
    block: str | None = None
    insert_id: str | None = None

    @property
    def sweep(self) -> float:
        return (self.end_angle - self.start_angle) % 360 or 360.0


class TextPrimitive(Contract):
    id: str
    text: str
    position: Point2
    height: float
    rotation: float = 0.0
    layer: str
    block: str | None = None
    insert_id: str | None = None


class HatchPrimitive(Contract):
    id: str
    boundary: list[Point2]
    pattern: str
    layer: str


class DimensionPrimitive(Contract):
    """A dimension: what was measured in source units and what the label says."""

    id: str
    p0: Point2
    p1: Point2
    measured: float
    label: str | None = None
    layer: str


class InsertPrimitive(Contract):
    id: str
    name: str
    position: Point2
    rotation: float
    scale: Point2
    layer: str


class DrawingPrimitives(Contract):
    source_kind: SourceKind
    unit_name: str | None = Field(None, description="Unit declared by the file, if any")
    metres_per_unit: float | None = Field(None, description="Only when the file declares units")
    lines: list[LinePrimitive] = Field(default_factory=list)
    arcs: list[ArcPrimitive] = Field(default_factory=list)
    texts: list[TextPrimitive] = Field(default_factory=list)
    hatches: list[HatchPrimitive] = Field(default_factory=list)
    dimensions: list[DimensionPrimitive] = Field(default_factory=list)
    inserts: list[InsertPrimitive] = Field(default_factory=list)
    skipped: dict[str, int] = Field(
        default_factory=dict, description="Entity types that were not converted, with counts"
    )


class LayerInfo(Contract):
    name: str
    line_count: int = 0
    arc_count: int = 0
    text_count: int = 0
    suggested_role: LayerRole = LayerRole.UNKNOWN
    confidence: float = 0.0
    reason: str = ""


class DrawingView(Contract):
    """One plan, section or elevation found inside a drawing file."""

    view_id: str
    bounds: tuple[float, float, float, float]
    drawing_type: DrawingType = DrawingType.UNKNOWN
    title: str | None = None
    floor_index: int | None = Field(None, description="0 = ground floor; None when unknown")
    confidence: float = 0.0


class ScaleEvidence(Contract):
    method: str
    metres_per_unit: float
    detail: str


class ScaleRecord(Contract):
    status: ScaleStatus = ScaleStatus.UNKNOWN
    metres_per_unit: float | None = None
    source: str | None = None
    evidence: list[ScaleEvidence] = Field(default_factory=list)
    suggestions: list[ScaleEvidence] = Field(default_factory=list)


class DrawingAnalysis(Contract):
    drawing_id: str
    source_kind: SourceKind
    layers: list[LayerInfo]
    views: list[DrawingView]
    scale: ScaleRecord
    north_candidates: list[NorthCandidate] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    issues: list[Issue] = Field(default_factory=list)


class NorthCandidate(Contract):
    """A north arrow found in the drawing. ``angle`` is in plan degrees from +X."""

    angle: float
    confidence: float
    evidence: Evidence


DrawingAnalysis.model_rebuild()


class ViewAssignment(Contract):
    """User decision about what a view shows."""

    view_id: str
    drawing_type: DrawingType
    floor_index: int | None = None
    floor_name: str | None = None
    align_from: Point2 | None = Field(None, description="Reference point in this view, source units")


class DrawingConfirmation(Contract):
    """Everything the user confirmed before reconstruction. All of it is optional."""

    layer_roles: dict[str, LayerRole] = Field(default_factory=dict)
    views: list[ViewAssignment] = Field(default_factory=list)
    metres_per_unit: float | None = Field(None, gt=0)
    calibration: Calibration | None = None


class Calibration(Contract):
    """Two points on the drawing and the real distance between them."""

    p0: Point2
    p1: Point2
    distance_m: float = Field(gt=0)


DrawingConfirmation.model_rebuild()

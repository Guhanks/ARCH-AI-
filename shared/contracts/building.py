"""Unified Architectural Building Model (UABM).

The single representation every engine reads. Confirmed source geometry lives
here and nowhere else; exterior proposals live in ``concept.py`` and refer to
these objects by ID.
"""

from __future__ import annotations

from pydantic import Field

from shared.contracts.common import CONTRACT_VERSION, Contract, Issue, Provenance, Quantity
from shared.contracts.orientation import OrientationRecord
from shared.enums import (
    BuildingShape,
    Complexity,
    FacadeSide,
    OpeningType,
    ScaleStatus,
    WallType,
)
from shared.geometry_types import ArcGeometry, Point2, Polygon2, Transform2D


class ProjectMetadata(Contract):
    project_id: str
    name: str
    revision: int = 1
    units: str = "metre"
    source_units: str | None = None
    source_kind: str = "DXF"
    source_file_ids: list[str] = Field(default_factory=list)


class SiteInformation(Contract):
    plot_boundary: list[Point2] | None = None
    road_boundary: list[Point2] | None = None
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)
    constraints: list[str] = Field(default_factory=list)


class Opening(Contract):
    opening_id: str
    wall_id: str
    opening_type: OpeningType
    center: Point2 = Field(description="On the wall centreline, metres")
    width: float = Field(gt=0)
    sill_height: Quantity = Field(default_factory=Quantity, description="Above floor level")
    head_height: Quantity = Field(default_factory=Quantity, description="Above floor level")
    tag: str | None = Field(None, description="Schedule mark such as W1 or D2")
    scheduled_height: float | None = Field(
        None, description="Height in the door and window schedule, when it gives no sill"
    )
    same_as: str | None = Field(
        None, description="Doorway between split levels drawn on both plans: the copy on the higher floor"
    )
    provenance: Provenance


class Wall(Contract):
    wall_id: str
    floor_id: str
    wall_type: WallType = WallType.UNKNOWN
    start_point: Point2
    end_point: Point2
    arc: ArcGeometry | None = Field(None, description="Set for curved walls")
    thickness: float = Field(gt=0)
    height: Quantity = Field(default_factory=Quantity)
    orientation: float | None = Field(None, description="Outward compass bearing, when known")
    provenance: Provenance

    def centreline(self) -> list[Point2]:
        if self.arc is None:
            return [self.start_point, self.end_point]
        pts = self.arc.points()
        first, last = pts[0], pts[-1]
        d_first = (first[0] - self.start_point[0]) ** 2 + (first[1] - self.start_point[1]) ** 2
        d_last = (last[0] - self.start_point[0]) ** 2 + (last[1] - self.start_point[1]) ** 2
        return pts if d_first <= d_last else pts[::-1]


class Room(Contract):
    room_id: str
    floor_id: str
    label: str | None = None
    room_type: str | None = None
    label_position: Point2 | None = None
    boundary: Polygon2
    area: float
    provenance: Provenance


class Column(Contract):
    column_id: str
    floor_id: str
    boundary: Polygon2
    provenance: Provenance


class Stair(Contract):
    stair_id: str
    floor_id: str
    boundary: Polygon2
    tread_count: int | None = None
    provenance: Provenance


class VoidSpace(Contract):
    """Courtyard, atrium, shaft or double-height void."""

    void_id: str
    floor_id: str
    label: str | None = None
    open_to_sky: bool = True
    label_position: Point2 | None = None
    boundary: Polygon2
    provenance: Provenance


class PlanLabel(Contract):
    """Text found on the plan, kept so that rooms can be named again after an edit."""

    text: str
    position: Point2
    source_id: str | None = None


class FloorPlan(Contract):
    floor_id: str
    name: str
    level_index: int
    source_drawing_id: str | None = None
    source_view_id: str | None = None
    transform: Transform2D | None = None
    walls: list[Wall] = Field(default_factory=list)
    openings: list[Opening] = Field(default_factory=list)
    rooms: list[Room] = Field(default_factory=list)
    columns: list[Column] = Field(default_factory=list)
    stairs: list[Stair] = Field(default_factory=list)
    voids: list[VoidSpace] = Field(default_factory=list)
    labels: list[PlanLabel] = Field(default_factory=list)
    footprint: list[Polygon2] = Field(
        default_factory=list, description="Outer faces of external walls; holes are voids"
    )


class FloorLevel(Contract):
    floor_id: str
    elevation: Quantity = Field(default_factory=Quantity, description="Finished floor level")
    floor_to_floor: Quantity = Field(default_factory=Quantity)


class VerticalInformation(Contract):
    levels: list[FloorLevel] = Field(default_factory=list)
    slab_thickness: Quantity = Field(default_factory=Quantity)
    plinth_height: Quantity = Field(default_factory=Quantity)
    parapet_height: Quantity = Field(default_factory=Quantity)

    def level(self, floor_id: str) -> FloorLevel | None:
        return next((lv for lv in self.levels if lv.floor_id == floor_id), None)


class FacadeSegment(Contract):
    """One continuous outer face of one floor, running with the building on its left."""

    facade_id: str
    floor_id: str
    path: list[Point2]
    length: float
    outward_angle: float = Field(description="Plan angle of the outward normal at mid-length")
    compass: str | None = None
    side: FacadeSide | None = None
    is_courtyard: bool = False
    is_curved: bool = False
    wall_ids: list[str] = Field(default_factory=list)
    opening_ids: list[str] = Field(default_factory=list)


class BuildingInfo(Contract):
    building_type: str | None = None
    shape: BuildingShape | None = None
    complexity: Complexity | None = None
    wing_count: int | None = None
    has_courtyard: bool = False
    has_curves: bool = False
    differing_floor_footprints: bool = False
    storeys: int = 0
    features: list[str] = Field(default_factory=list)


class RoomAdjacency(Contract):
    room_a: str
    room_b: str
    via_opening_ids: list[str] = Field(default_factory=list)


class SpatialReasoning(Contract):
    adjacencies: list[RoomAdjacency] = Field(default_factory=list)
    room_external_walls: dict[str, list[str]] = Field(default_factory=dict)
    entrance_opening_ids: list[str] = Field(default_factory=list)
    main_entrance_id: str | None = None
    notes: list[str] = Field(default_factory=list)


class UABM(Contract):
    schema_version: str = CONTRACT_VERSION
    metadata: ProjectMetadata
    scale_status: ScaleStatus = ScaleStatus.UNKNOWN
    site: SiteInformation = Field(default_factory=SiteInformation)
    building: BuildingInfo = Field(default_factory=BuildingInfo)
    floors: list[FloorPlan] = Field(default_factory=list)
    vertical: VerticalInformation = Field(default_factory=VerticalInformation)
    orientation: OrientationRecord = Field(default_factory=OrientationRecord)
    facades: list[FacadeSegment] = Field(default_factory=list)
    reasoning: SpatialReasoning = Field(default_factory=SpatialReasoning)
    issues: list[Issue] = Field(default_factory=list)

    # -- lookups ---------------------------------------------------------
    def floor(self, floor_id: str) -> FloorPlan:
        return next(f for f in self.floors if f.floor_id == floor_id)

    def ordered_floors(self) -> list[FloorPlan]:
        return sorted(self.floors, key=lambda f: f.level_index)

    def walls(self) -> dict[str, Wall]:
        return {w.wall_id: w for f in self.floors for w in f.walls}

    def openings(self) -> dict[str, Opening]:
        return {o.opening_id: o for f in self.floors for o in f.openings}

    def opening_span(self, opening_id: str) -> tuple[float, float] | None:
        """(sill, head) above the building datum, or None while heights are unknown."""
        o = self.openings()[opening_id]
        if o.same_as:
            return self.opening_span(o.same_as)
        floor = next(f for f in self.floors if any(x.opening_id == opening_id for x in f.openings))
        level = self.vertical.level(floor.floor_id)
        if not (level and level.elevation.usable and o.sill_height.usable and o.head_height.usable):
            return None
        return level.elevation.value + o.sill_height.value, level.elevation.value + o.head_height.value

    def facade(self, facade_id: str) -> FacadeSegment | None:
        return next((f for f in self.facades if f.facade_id == facade_id), None)

"""Rendering, revision and export contracts."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from shared.contracts.common import Contract
from shared.contracts.concept import ElementGroup, MaterialSpec, TextureKind
from shared.enums import ComponentType, DesignStyle, FacadeSide, RenderQuality, RoofType

ViewName = Literal[
    "street", "front", "rear", "left", "right", "perspective_front", "perspective_rear", "aerial"
]
ALL_VIEWS: tuple[ViewName, ...] = (
    "street",
    "front",
    "rear",
    "left",
    "right",
    "perspective_front",
    "perspective_rear",
    "aerial",
)


LightName = Literal["DAY", "OVERCAST", "GOLDEN_HOUR", "EVENING"]


class RenderRequest(Contract):
    model_id: str
    views: list[ViewName] = Field(default_factory=lambda: list(ALL_VIEWS))
    quality: RenderQuality = RenderQuality.DRAFT
    lighting: LightName = "DAY"
    surroundings: bool = Field(True, description="Plants and a photographed sky in the perspective views")


class RenderTask(Contract):
    """Sent to the Blender worker. Contains only storage keys and settings."""

    render_job_id: str
    model_id: str
    glb_key: str
    glb_sha256: str
    materials: list[MaterialSpec]
    views: list[ViewName]
    quality: RenderQuality
    lighting: str
    surroundings: bool = True
    front_direction: float | None = None
    north_angle: float | None = None
    latitude: float | None = None
    output_prefix: str
    save_blend: bool = True


class RenderedView(Contract):
    view: ViewName
    key: str
    width: int
    height: int
    seconds: float


ExportFormat = Literal["GLB", "DAE", "IFC", "SKP", "BLEND"]


class ExportFile(Contract):
    path: str
    format: str
    sha256: str
    size: int
    verified: bool = False
    verification: str = ""


class ExportManifest(Contract):
    export_id: str
    project_id: str
    model_id: str
    building_version: int
    concept_id: str
    files: list[ExportFile]
    notes: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)


RevisionOperation = Literal[
    "SET_FACADE_MATERIAL",
    "SET_MATERIAL_COLOR",
    "SET_PARAPET_HEIGHT",
    "SET_ROOF_TYPE",
    "REMOVE_COMPONENTS",
    "ADD_ELEMENTS",
    "ADD_SUNSHADES",
    "SET_PROJECTION",
    "SET_STYLE",
]


class RevisionChange(Contract):
    """One structured edit. A sentence from the user is parsed into a list of these."""

    operation: RevisionOperation
    facade_side: FacadeSide | None = None
    facade_id: str | None = None
    compass: str | None = None
    floor_id: str | None = None
    component_type: ComponentType | None = None
    element_group: ElementGroup | None = Field(None, description="The stair tower, the portico or the setting")
    component_ids: list[str] = Field(default_factory=list)
    material_id: str | None = None
    color: str | None = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    texture: TextureKind | None = None
    value: float | None = None
    roof_type: RoofType | None = None
    style: DesignStyle | None = None


class RevisionPlan(Contract):
    request: str
    changes: list[RevisionChange] = Field(default_factory=list)
    not_understood: list[str] = Field(default_factory=list)
    refused: list[str] = Field(
        default_factory=list, description="Requests that would alter confirmed geometry"
    )
    generator: str = "RULE_BASED"


class RevisionImpact(Contract):
    selected: list[str] = Field(default_factory=list, description="Components the request was meant to touch")
    changed: list[str] = Field(default_factory=list)
    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    unchanged_count: int = 0
    unexpected: list[str] = Field(
        default_factory=list, description="Components that changed without being targeted"
    )

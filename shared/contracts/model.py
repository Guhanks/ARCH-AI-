"""Editable 3D model: a manifest of separately identifiable components."""

from __future__ import annotations

from pydantic import Field

from shared.contracts.common import Contract
from shared.contracts.concept import MaterialSpec
from shared.enums import ComponentType, OriginType


class ComponentRecord(Contract):
    component_id: str
    component_type: ComponentType
    name: str
    floor_id: str | None = None
    facade_id: str | None = None
    host_id: str | None = Field(None, description="Component this one belongs to or cuts")
    source_id: str | None = Field(None, description="UABM object or concept component")
    origin_type: OriginType
    material_id: str
    geometry_hash: str
    triangle_count: int
    volume: float


class ModelManifest(Contract):
    model_id: str
    project_id: str
    building_version: int
    concept_id: str
    version: int = 1
    components: list[ComponentRecord]
    materials: list[MaterialSpec]
    bounds_min: tuple[float, float, float] = Field(description="Size of the building, without what stands around it")
    bounds_max: tuple[float, float, float]
    north_angle: float | None = None
    front_direction: float | None = None
    glb_sha256: str | None = None
    files: dict[str, str] = Field(default_factory=dict, description="format -> storage key")

    def component(self, component_id: str) -> ComponentRecord | None:
        return next((c for c in self.components if c.component_id == component_id), None)

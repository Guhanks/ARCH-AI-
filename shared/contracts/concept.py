"""Exterior concept: a structured design proposal, never an image prompt.

Facade additions are placed in facade coordinates: ``u`` runs along the facade
path in metres, ``z`` is height above the building datum, and ``projection`` is
the distance outward from the wall face. That keeps a proposal checkable and
gives an AI designer parameters to choose rather than raw geometry to invent.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from shared.contracts.common import Assumption, Contract, Issue
from shared.enums import (
    FACADE_ADDITIONS,
    ComponentType,
    DesignStyle,
    GeneratorKind,
    OpeningType,
    OriginType,
    RoofType,
)
from shared.geometry_types import Point2, Polygon2

TextureKind = Literal["NONE", "PLASTER", "BRICK", "STONE", "WOOD", "CONCRETE", "TILE", "METAL"]


class GeneratorInfo(Contract):
    kind: GeneratorKind = GeneratorKind.RULE_BASED
    model: str | None = None
    prompt_version: str | None = None


class MaterialSpec(Contract):
    material_id: str
    name: str
    base_color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    texture: TextureKind = "NONE"
    roughness: float = Field(0.8, ge=0, le=1)
    metallic: float = Field(0.0, ge=0, le=1)
    transmission: float = Field(0.0, ge=0, le=1)


class MassingElement(Contract):
    massing_id: str
    floor_id: str
    footprint: list[Polygon2]
    base_elevation: float
    top_elevation: float
    origin_type: OriginType = OriginType.DERIVED


class OpeningMapping(Contract):
    """How one source opening appears in the design."""

    source_opening_id: str
    wall_id: str
    opening_type: OpeningType
    center: Point2
    width: float
    sill_elevation: float
    head_elevation: float
    frame_material_id: str
    treatment: str = "standard"
    exception_approved_by: str | None = Field(
        None, description="Set only when the user authorised changing this opening"
    )


class FacadeComponent(Contract):
    component_id: str
    component_type: ComponentType
    facade_id: str
    host_opening_id: str | None = None
    u_start: float
    u_end: float
    z_bottom: float
    z_top: float
    offset: float = Field(0.0, ge=0, description="Gap between wall face and component")
    projection: float = Field(gt=0, le=3.0)
    material_id: str
    slat_spacing: float | None = Field(None, gt=0, description="SCREEN only")
    origin_type: OriginType = OriginType.PROPOSED
    rationale: str = ""

    @model_validator(mode="after")
    def _check(self) -> FacadeComponent:
        if self.component_type not in FACADE_ADDITIONS:
            raise ValueError(f"{self.component_type} cannot be added by a concept")
        if self.u_end <= self.u_start or self.z_top <= self.z_bottom:
            raise ValueError("component has no size")
        return self


class FacadeTreatment(Contract):
    facade_id: str
    wall_ids: list[str]
    material_id: str
    note: str = ""


class RoofSpec(Contract):
    roof_id: str
    floor_id: str = Field(description="Floor this roof covers")
    roof_type: RoofType = RoofType.FLAT
    outline: list[Polygon2] = Field(description="Holes are voids left open to the sky")
    base_elevation: float
    thickness: float = Field(gt=0)
    parapet_height: float = Field(0.0, ge=0)
    parapet_thickness: float = Field(0.15, gt=0)
    overhang: float = Field(0.0, ge=0, le=1.5)
    pitch_degrees: float | None = Field(None, gt=0, lt=60)
    ridge_along_x: bool | None = None
    material_id: str
    parapet_material_id: str | None = None
    origin_type: OriginType = OriginType.PROPOSED


class ExteriorConcept(Contract):
    concept_id: str
    project_id: str
    building_version: int
    status: Literal["PROPOSED", "NEEDS_INFORMATION"] = "PROPOSED"
    name: str
    style: DesignStyle
    design_intent: str
    generator: GeneratorInfo = Field(default_factory=GeneratorInfo)
    north_angle: float | None = Field(None, description="North this design was made for")
    front_direction: float | None = None
    massing: list[MassingElement] = Field(default_factory=list)
    opening_mappings: list[OpeningMapping] = Field(default_factory=list)
    facade_treatments: list[FacadeTreatment] = Field(default_factory=list)
    floor_finishes: dict[str, str] = Field(
        default_factory=dict, description="floor_id -> material of slab edges and columns"
    )
    components: list[FacadeComponent] = Field(default_factory=list)
    roofs: list[RoofSpec] = Field(default_factory=list)
    slab_thickness: float | None = None
    plinth_height: float | None = None
    materials: list[MaterialSpec] = Field(default_factory=list)
    assumptions: list[Assumption] = Field(default_factory=list)
    unresolved_questions: list[Issue] = Field(default_factory=list)
    rationale: list[str] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)

    def material(self, material_id: str) -> MaterialSpec | None:
        return next((m for m in self.materials if m.material_id == material_id), None)


class DesignPreferences(Contract):
    styles: list[DesignStyle] = Field(default_factory=lambda: [DesignStyle.CONTEMPORARY])
    roof_type: RoofType | None = None
    primary_color: str | None = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    accent_color: str | None = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    parapet_height: float | None = Field(None, ge=0, le=2.0)
    sunshades: bool = True
    notes: str = Field("", max_length=2000)

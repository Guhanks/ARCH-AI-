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
    FREE_STANDING,
    ComponentType,
    DesignStyle,
    GeneratorKind,
    OpeningType,
    OriginType,
    RoofType,
)
from shared.geometry_types import Point2, Polygon2

TextureKind = Literal[
    "NONE", "PLASTER", "BRICK", "STONE", "WOOD", "CONCRETE", "TILE", "METAL",
    "TRAVERTINE", "SLATE", "VENEER", "PAVERS", "ASPHALT", "GRASS",
]  # fmt: skip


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
    emission: float = Field(0.0, ge=0, le=50, description="Glow of a lamp; 0 for everything else")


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
    panes: tuple[int, int] | None = Field(None, description="Columns and rows of glass; None leaves it to the builder")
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
    projection: float = Field(gt=0, le=4)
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


class Block(Contract):
    """One solid in building coordinates: a flat shape with a height, or the hull of a few points."""

    outline: Polygon2 | None = None
    z_bottom: float | None = None
    z_top: float | None = None
    points: list[tuple[float, float, float]] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Block:
        if self.outline is None:
            if len(self.points) < 4:
                raise ValueError("a block needs an outline or at least four points")
        elif self.z_bottom is None or self.z_top is None or self.z_top <= self.z_bottom:
            raise ValueError("a block needs a height")
        return self

    @property
    def span(self) -> tuple[float, float]:
        if self.outline is not None:
            return self.z_bottom, self.z_top
        return min(p[2] for p in self.points), max(p[2] for p in self.points)


ElementGroup = Literal["STAIR_TOWER", "PORCH", "SETTING"]


class ProposedElement(Contract):
    """A part that stands in front of or beside the house instead of on one of its walls.

    It always starts from something the plan shows, named in ``source_ids``, and always hangs on an
    assumption the user has to approve. The house itself is never changed by one.
    """

    element_id: str
    component_type: ComponentType
    group: ElementGroup
    name: str
    blocks: list[Block] = Field(min_length=1)
    cuts: list[Block] = Field(default_factory=list, description="Taken out of the blocks")
    material_id: str
    floor_id: str | None = Field(None, description="None for the setting, which is no part of the building")
    source_ids: list[str] = Field(default_factory=list)
    assumption_id: str
    origin_type: OriginType = OriginType.PROPOSED
    rationale: str = ""

    @model_validator(mode="after")
    def _check(self) -> ProposedElement:
        allowed = FREE_STANDING | FACADE_ADDITIONS | {ComponentType.PARAPET, ComponentType.COPING}
        if self.component_type not in allowed:
            raise ValueError(f"{self.component_type} cannot be added by a concept")
        if (self.group == "SETTING") != (self.floor_id is None):
            raise ValueError("only the setting belongs to no floor")
        return self

    @property
    def span(self) -> tuple[float, float]:
        spans = [b.span for b in self.blocks]
        return min(s[0] for s in spans), max(s[1] for s in spans)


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
    open_to: list[Polygon2] = Field(
        default_factory=list, description="Areas beside this roof that people can walk onto, so no parapet stands between"
    )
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
    column_finishes: dict[str, str] = Field(
        default_factory=dict, description="column_id -> material, where a column differs from its floor"
    )
    elements: list[ProposedElement] = Field(default_factory=list, description="Stair tower, portico and setting")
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
    stair_tower: bool = Field(True, description="Enclose a stair drawn in front of the house, up to the roof")
    setting: bool = Field(True, description="Show a boundary wall, gate, paving and road around the house")
    notes: str = Field("", max_length=2000)

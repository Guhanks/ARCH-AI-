"""Input and output of agent 14."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ai_engine.agents.base import AgentInput
from ai_engine.llm.registry import Assistant
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.export import RevisionChange, RevisionPlan


class Input(AgentInput):
    uabm: UABM
    concept: ExteriorConcept
    new_concept_id: str
    text: str = ""
    changes: list[RevisionChange] = []
    assistant: Assistant | None = None


class Output(AgentInput):
    plan: RevisionPlan
    summary: list[str]
    concept: ExteriorConcept


class ChangeDraft(BaseModel):
    """One edit as a model may phrase it. Unused fields are left out."""

    operation: Literal["SET_FACADE_MATERIAL", "SET_MATERIAL_COLOR", "SET_PARAPET_HEIGHT", "SET_ROOF_TYPE",
                       "REMOVE_COMPONENTS", "ADD_ELEMENTS", "ADD_SUNSHADES", "SET_PROJECTION", "SET_STYLE"]  # fmt: skip
    facade_side: Literal["FRONT", "REAR", "LEFT", "RIGHT", "COURTYARD"] | None = None
    floor_id: str | None = None
    component_type: Literal["SUNSHADE", "CLADDING", "BAND", "FIN", "SCREEN", "CANOPY", "PORTAL", "BALCONY",
                            "RAILING", "STEPS", "LIGHT", "GATE", "BOUNDARY_WALL", "LAWN"] | None = None  # fmt: skip
    element_group: Literal["STAIR_TOWER", "PORCH", "SETTING"] | None = Field(
        None, description="A whole stair tower, portico or the surroundings; GATE, BOUNDARY_WALL and LAWN belong to SETTING")
    material_id: str | None = None
    color: str | None = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    texture: Literal["PLASTER", "BRICK", "STONE", "WOOD", "CONCRETE", "TILE", "METAL", "TRAVERTINE", "SLATE"] | None = None
    value: float | None = Field(None, description="Metres")
    roof_type: Literal["FLAT", "GABLE", "HIP"] | None = None
    style: Literal["CONTEMPORARY", "MINIMALIST", "TROPICAL", "TRADITIONAL"] | None = None


class PlanDraft(BaseModel):
    changes: list[ChangeDraft] = Field(max_length=12)
    not_understood: list[str] = Field(max_length=6)

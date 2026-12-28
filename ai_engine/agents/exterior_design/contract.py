"""Input and output of agent 07."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ai_engine.agents.base import AgentInput
from ai_engine.llm.registry import Assistant
from shared.contracts.building import UABM
from shared.contracts.concept import DesignPreferences, ExteriorConcept
from shared.enums import DesignStyle


class Input(AgentInput):
    uabm: UABM
    building_version: int
    concept_id: str
    style: DesignStyle
    preferences: DesignPreferences
    assistant: Assistant | None = None


Output = ExteriorConcept


class Finish(BaseModel):
    name: str = Field(max_length=60)
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$", description="Hex colour such as #ECEAE4")
    texture: Literal["NONE", "PLASTER", "BRICK", "STONE", "WOOD", "CONCRETE", "TILE", "METAL", "TRAVERTINE", "SLATE"]


class DesignBrief(BaseModel):
    """Everything a model may decide. There is no place in it for coordinates or approvals."""

    name: str = Field(max_length=60)
    intent: str = Field(max_length=400)
    main_wall: Finish
    second_wall: Finish
    accent: Finish
    trim: Finish
    window_frames: Finish
    doors: Finish
    roof: Finish
    roof_type: Literal["FLAT", "GABLE", "HIP"]
    parapet_height: float = Field(ge=0.0, le=1.5)
    sunshade_depth: float = Field(ge=0.2, le=0.9)
    floor_band_projection: float = Field(ge=0.0, le=0.1)
    entrance: Literal["PORTAL", "CANOPY", "PLAIN"]
    feature_bay: bool
    vertical_fins: bool
    timber_screen: bool
    base_course_height: float = Field(ge=0.0, le=1.0)
    rationale: list[str] = Field(max_length=6)

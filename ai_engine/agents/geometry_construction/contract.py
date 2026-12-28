"""Input and output of agent 09."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.model import ModelManifest


class Input(AgentInput):
    uabm: UABM
    concept: ExteriorConcept
    model_id: str


class Output(AgentInput):
    manifest: ModelManifest
    glb: bytes

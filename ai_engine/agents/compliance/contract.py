"""Input and output of agent 11."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.model import ModelManifest
from shared.contracts.validation import ModelValidationReport


class Input(AgentInput):
    glb: bytes
    uabm: UABM
    concept: ExteriorConcept
    manifest: ModelManifest


Output = ModelValidationReport

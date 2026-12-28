"""Input and output of agent 08."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.validation import GateReport


class Input(AgentInput):
    uabm: UABM
    concept: ExteriorConcept
    building_version: int


Output = GateReport

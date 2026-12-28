"""Input and output of agent 05."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.building import UABM, SpatialReasoning


class Input(AgentInput):
    uabm: UABM


Output = SpatialReasoning

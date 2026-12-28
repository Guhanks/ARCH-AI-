"""Input and output of agent 04."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.building import UABM, BuildingInfo


class Input(AgentInput):
    uabm: UABM


Output = BuildingInfo

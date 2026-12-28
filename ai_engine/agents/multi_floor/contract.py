"""Input and output of agent 06."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.building import UABM
from shared.contracts.common import Issue


class Input(AgentInput):
    uabm: UABM


Output = list[Issue]

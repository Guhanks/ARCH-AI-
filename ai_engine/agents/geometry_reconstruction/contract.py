"""Input and output of agent 03."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from drawing_engine.reconstruction.building import Sheet
from shared.contracts.building import UABM


class Input(AgentInput):
    project_id: str
    project_name: str
    sheets: list[Sheet]


Output = UABM

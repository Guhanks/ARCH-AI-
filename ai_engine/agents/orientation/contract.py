"""Input and output of agent 02."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.building import UABM
from shared.contracts.drawing import NorthCandidate
from shared.contracts.orientation import OrientationRecord


class Input(AgentInput):
    uabm: UABM
    candidates: list[NorthCandidate] = []


Output = OrientationRecord

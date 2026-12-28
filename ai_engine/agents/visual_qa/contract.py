"""Input and output of agent 13."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.validation import VisualReport


class Input(AgentInput):
    glb: bytes
    views: list[dict]
    images: dict[str, bytes]
    masks: dict[str, bytes]


Output = VisualReport

"""Input and output of agent 01."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from ai_engine.llm.registry import Assistant
from shared.contracts.drawing import DrawingAnalysis, DrawingPrimitives
from shared.enums import LayerRole


class Input(AgentInput):
    drawing_id: str
    primitives: DrawingPrimitives
    confirmed_roles: dict[str, LayerRole] = {}
    metres_per_unit: float | None = None  # a scale the user has stated
    assistant: Assistant | None = None


Output = DrawingAnalysis

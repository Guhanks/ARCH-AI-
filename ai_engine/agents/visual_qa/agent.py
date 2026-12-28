"""Compares every render with the model outline and looks for blank, clipped or broken images."""

from __future__ import annotations

from ai_engine.agents.base import Agent
from ai_engine.agents.visual_qa.contract import Input, Output
from shared.contracts.common import AgentResult
from validation_engine.visual import check


class VisualQaAgent(Agent[Input, Output]):
    number, name, title = 13, "visual_qa", "Visual Quality Assurance"

    def work(self, data: Input) -> AgentResult[Output]:
        return self.result(check(data.glb, data.views, data.images, data.masks))

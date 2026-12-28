"""Lists spans and projections an engineer should look at. It never says anything is safe."""

from __future__ import annotations

from ai_engine.agents.base import Agent
from ai_engine.agents.structural_plausibility.contract import Input, Output
from shared.contracts.common import AgentResult
from validation_engine.structural import review


class StructuralPlausibilityAgent(Agent[Input, Output]):
    number, name, title = 10, "structural_plausibility", "Structural and Geometric Plausibility"

    def work(self, data: Input) -> AgentResult[Output]:
        return self.result(review(data.uabm, data.concept))

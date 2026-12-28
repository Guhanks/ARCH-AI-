"""Works out which rooms connect, which walls face outside and where the entrances are."""

from __future__ import annotations

from ai_engine.agents.architectural_reasoning.contract import Input, Output
from ai_engine.agents.base import Agent
from architecture_engine.reasoning import reason
from shared.contracts.common import AgentResult


class ArchitecturalReasoningAgent(Agent[Input, Output]):
    number, name, title = 5, "architectural_reasoning", "Architectural Reasoning"

    def work(self, data: Input) -> AgentResult[Output]:
        data.uabm.reasoning = reason(data.uabm)
        return self.result(data.uabm.reasoning)

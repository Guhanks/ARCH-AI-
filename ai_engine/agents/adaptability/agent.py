"""Independent check of a proposal against the reviewed building. No model takes part."""

from __future__ import annotations

from adaptability_engine import check_concept
from ai_engine.agents.adaptability.contract import Input, Output
from ai_engine.agents.base import Agent
from shared.contracts.common import AgentResult


class AdaptabilityAgent(Agent[Input, Output]):
    number, name, title = 8, "adaptability", "Architectural Adaptability"

    def work(self, data: Input) -> AgentResult[Output]:
        report = check_concept(data.uabm, data.concept, data.building_version)
        return self.result(report, input_refs={"concept_id": data.concept.concept_id})

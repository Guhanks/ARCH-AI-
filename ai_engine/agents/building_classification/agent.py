"""Classifies outline, wings, courtyards and complexity from the geometry itself."""

from __future__ import annotations

from ai_engine.agents.base import Agent
from ai_engine.agents.building_classification.contract import Input, Output
from architecture_engine.classification import classify
from shared.contracts.common import AgentResult


class BuildingClassificationAgent(Agent[Input, Output]):
    number, name, title = 4, "building_classification", "Building Classification"

    def work(self, data: Input) -> AgentResult[Output]:
        data.uabm.building = classify(data.uabm)
        return self.result(data.uabm.building)

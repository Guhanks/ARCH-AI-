"""Compares floors: missing plans, overhangs, split levels and inconsistent heights."""

from __future__ import annotations

from ai_engine.agents.base import Agent
from ai_engine.agents.multi_floor.contract import Input, Output
from architecture_engine.interpret import OWN_ISSUES
from architecture_engine.multifloor import coordinate
from shared.contracts.common import AgentResult


class MultiFloorAgent(Agent[Input, Output]):
    number, name, title = 6, "multi_floor", "Multi-Floor Coordination"

    def work(self, data: Input) -> AgentResult[Output]:
        found = coordinate(data.uabm)
        data.uabm.issues = [i for i in data.uabm.issues if i.code not in OWN_ISSUES] + found
        return self.result(found, issues=found)

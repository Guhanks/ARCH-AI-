"""Establishes north and front from evidence, and labels facades with them."""

from __future__ import annotations

from ai_engine.agents.base import Agent
from ai_engine.agents.orientation.contract import Input, Output
from architecture_engine.facade import build_facades
from architecture_engine.orientation import apply_to_facades, from_candidates
from shared.contracts.common import AgentResult, Issue
from shared.enums import OrientationStatus, Severity


class OrientationAgent(Agent[Input, Output]):
    number, name, title = 2, "orientation", "Orientation and Site Understanding"

    def work(self, data: Input) -> AgentResult[Output]:
        """Updates the building in place: orientation, facades and wall bearings."""
        record = from_candidates(data.candidates)
        data.uabm.orientation = record
        data.uabm.facades = build_facades(data.uabm)
        apply_to_facades(data.uabm)
        issues = []
        if record.status is OrientationStatus.CONFLICTED:
            issues.append(Issue(code="NORTH_CONFLICT", severity=Severity.ERROR, needs_user=True,
                                message="The north arrows disagree. Set north yourself."))  # fmt: skip
        elif not record.north_known:
            issues.append(Issue(code="NORTH_UNKNOWN", severity=Severity.WARNING, needs_user=True,
                                message="Set north, or say that it is not known."))  # fmt: skip
        return self.result(record, issues=issues, evidence=record.evidence_refs, confidence=record.confidence)

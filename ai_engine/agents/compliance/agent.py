"""Measures the finished file itself and compares it with the drawing. No model takes part."""

from __future__ import annotations

from ai_engine.agents.base import Agent, stop
from ai_engine.agents.compliance.contract import Input, Output
from shared.contracts.common import AgentResult
from validation_engine.geometry.probe import UnreadableModel
from validation_engine.validate import validate_model


class ComplianceAgent(Agent[Input, Output]):
    number, name, title = 11, "compliance", "Compliance and Geometry Validation"

    def work(self, data: Input) -> AgentResult[Output]:
        try:
            report = validate_model(data.glb, data.uabm, data.concept, data.manifest)
        except UnreadableModel as exc:
            raise stop("MODEL_UNREADABLE", f"The model file could not be measured: {exc}") from exc
        return self.result(report, input_refs={"model_id": data.manifest.model_id})

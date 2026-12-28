"""Builds one closed solid per component and writes the model file."""

from __future__ import annotations

from ai_engine.agents.base import Agent, stop
from ai_engine.agents.geometry_construction.contract import Input, Output
from geometry_engine.interchange.glb import write_glb
from geometry_engine.kernel import CannotBuild, build_model
from shared.contracts.common import AgentResult, Issue
from shared.enums import Severity


class GeometryConstructionAgent(Agent[Input, Output]):
    number, name, title = 9, "geometry_construction", "3D Geometry Construction"

    def work(self, data: Input) -> AgentResult[Output]:
        try:
            built = build_model(data.uabm, data.concept, data.model_id)
        except CannotBuild as exc:
            raise stop("CANNOT_BUILD", str(exc)) from exc
        notes = [Issue(code="PART_OMITTED", severity=Severity.WARNING, message=w) for w in built.warnings]
        return self.result(
            Output(manifest=built.manifest, glb=write_glb(built)), issues=notes,
            input_refs={"concept_id": data.concept.concept_id},
        )  # fmt: skip

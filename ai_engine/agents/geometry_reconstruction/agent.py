"""Turns confirmed drawings into connected, calibrated plan geometry."""

from __future__ import annotations

from ai_engine.agents.base import Agent, AgentStopped
from ai_engine.agents.geometry_reconstruction.contract import Input, Output
from drawing_engine.reconstruction.building import ReconstructionBlocked, reconstruct_sheets
from shared.contracts.common import AgentResult


class GeometryReconstructionAgent(Agent[Input, Output]):
    number, name, title = 3, "geometry_reconstruction", "Geometry Reconstruction"

    def work(self, data: Input) -> AgentResult[Output]:
        try:
            uabm = reconstruct_sheets(data.project_id, data.project_name, data.sheets)
        except ReconstructionBlocked as exc:
            raise AgentStopped(exc.issues) from exc
        sure = [w.provenance.confidence for w in uabm.walls().values() if w.provenance.confidence is not None]
        return self.result(
            uabm, issues=uabm.issues, confidence=round(min(sure), 3) if sure else None,
            input_refs={"drawings": uabm.metadata.source_file_ids},
        )  # fmt: skip

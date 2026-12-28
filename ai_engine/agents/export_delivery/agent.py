"""Writes every requested format, reads each one back and packs them with the reports."""

from __future__ import annotations

from ai_engine.agents.base import Agent, stop
from ai_engine.agents.export_delivery.contract import Input, Output
from export_engine.model_packager import CannotExport, package
from shared.contracts.common import AgentResult


class ExportDeliveryAgent(Agent[Input, Output]):
    number, name, title = 15, "export_delivery", "Export and Delivery"

    def work(self, data: Input) -> AgentResult[Output]:
        try:
            archive, manifest = package(data.bundle, data.formats)
        except CannotExport as exc:
            raise stop("CANNOT_EXPORT", str(exc)) from exc
        return self.result(Output(archive=archive, manifest=manifest))

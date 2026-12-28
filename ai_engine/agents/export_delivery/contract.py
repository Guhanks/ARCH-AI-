"""Input and output of agent 15."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from export_engine.model_packager import Bundle
from shared.contracts.export import ExportFormat, ExportManifest


class Input(AgentInput):
    bundle: Bundle
    formats: list[ExportFormat]


class Output(AgentInput):
    archive: bytes
    manifest: ExportManifest

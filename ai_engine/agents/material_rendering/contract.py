"""Input and output of agent 12."""

from __future__ import annotations

from ai_engine.agents.base import AgentInput
from shared.contracts.export import RenderRequest, RenderTask
from shared.contracts.model import ModelManifest
from shared.contracts.validation import ModelValidationReport


class Input(AgentInput):
    render_job_id: str
    request: RenderRequest
    manifest: ModelManifest
    validation: ModelValidationReport
    glb_key: str
    latitude: float | None = None
    output_prefix: str


Output = RenderTask

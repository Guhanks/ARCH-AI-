"""Prepares the task for the Blender worker. Refuses a model that has not passed validation."""

from __future__ import annotations

from ai_engine.agents.base import Agent, stop
from ai_engine.agents.material_rendering.contract import Input, Output
from shared.contracts.common import AgentResult
from shared.contracts.export import RenderTask


class MaterialRenderingAgent(Agent[Input, Output]):
    number, name, title = 12, "material_rendering", "Material and Rendering"

    def work(self, data: Input) -> AgentResult[Output]:
        if not data.validation.passed:
            raise stop("MODEL_NOT_VALIDATED", "Only a model that passed validation can be rendered.")
        m, r = data.manifest, data.request
        return self.result(
            RenderTask(
                render_job_id=data.render_job_id, model_id=m.model_id, glb_key=data.glb_key,
                glb_sha256=data.validation.glb_sha256, materials=m.materials, views=r.views, quality=r.quality,
                lighting=r.lighting, surroundings=r.surroundings, front_direction=m.front_direction, north_angle=m.north_angle,
                latitude=data.latitude, output_prefix=data.output_prefix,
            )
        )  # fmt: skip

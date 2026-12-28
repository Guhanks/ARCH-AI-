"""Send a validated model to the Blender worker, wait for it, then check the images."""

from __future__ import annotations

import json
import uuid

from langgraph.graph import END, START, StateGraph

from ai_engine.agents.material_rendering.contract import Input as TaskInput
from ai_engine.agents.visual_qa.contract import Input as LookInput
from ai_engine.orchestrator.errors import Stopped
from ai_engine.orchestrator.human_approval import ask
from ai_engine.orchestrator.state import State
from ai_engine.workflows.common import call, need
from backend.app.database import transaction
from backend.app.models import GeometryModel, RenderAsset, RenderJob
from backend.app.services import jobs, models3d, storage
from shared.contracts.common import Issue
from shared.contracts.export import RenderRequest
from shared.contracts.model import ModelManifest
from shared.enums import Severity


def prepare(state: State) -> State:
    with transaction() as db:
        render = db.get(RenderJob, state["subject_id"])
        model = db.get(GeometryModel, render.geometry_model_id)
        report = models3d.validation(db, model.id)
        uabm, _, _ = models3d.context(db, model)
        request, manifest, glb = RenderRequest.model_validate(render.request), model.manifest, model.artifact_path
    # A new folder for every attempt, because stored files are never replaced.
    prefix = f"projects/{state['project_id']}/renders/{state['subject_id']}/{uuid.uuid4().hex[:8]}"
    task = need(call(state, "material_rendering", TaskInput(
        render_job_id=state["subject_id"], request=request, manifest=ModelManifest.model_validate(manifest),
        validation=report, glb_key=glb, latitude=uabm.site.latitude, output_prefix=prefix,
    )))  # fmt: skip
    from workers.celery_app import app

    with transaction() as db:
        db.get(RenderJob, state["subject_id"]).status = "RUNNING"
    jobs.begin(state["job_id"], "blender_render")
    app.send_task("workers.render", args=[state["job_id"], task.model_dump(mode="json")], queue="blender")
    return {"draft": {"prefix": prefix}}


def wait_for_blender(state: State) -> State:
    answer = ask("blender")
    if not answer.get("ok"):
        _fail(state)
        raise Stopped(answer.get("error") or "Blender could not finish the render.")
    jobs.end(state["job_id"], "blender_render", note=f"{answer.get('seconds', 0):.0f} s")
    return {"draft": {**state["draft"], "views": answer["views"]}}


def inspect(state: State) -> State:
    prefix = state["draft"]["prefix"]
    info = json.loads(storage.get(f"{prefix}/render.json"))
    names = [v["view"] for v in info["views"]]
    with transaction() as db:
        render = db.get(RenderJob, state["subject_id"])
        glb = storage.get(db.get(GeometryModel, render.geometry_model_id).artifact_path)
    images = {n: storage.get(f"{prefix}/{n}.png") for n in names}
    masks = {n: storage.get(f"{prefix}/{n}_mask.png") for n in names}
    report = need(call(state, "visual_qa", LookInput(glb=glb, views=info["views"], images=images, masks=masks)))
    with transaction() as db:
        render = db.get(RenderJob, state["subject_id"])
        render.status = "SUCCEEDED" if report.passed else "FAILED"
        render.result = {
            "visual": report.model_dump(mode="json"), "sun": info["sun"], "blender": info["blender"],
            "seconds": {v["view"]: v["seconds"] for v in info["views"]},
            "blend_key": f"{prefix}/model.blend", "blend_readback_key": f"{prefix}/blend.json",
        }  # fmt: skip
        if not db.query(RenderAsset).filter_by(render_job_id=render.id).count():
            for v in info["views"]:
                cam = v["camera"]
                db.add(RenderAsset(render_job_id=render.id, path=f"{prefix}/{v['view']}.png", view_type=v["view"],
                                   width=cam["width"], height=cam["height"]))  # fmt: skip
    problems = [Issue(code=f.code, severity=f.severity, message=f"{f.view}: {f.message}") for f in report.findings]
    if not report.passed:
        raise Stopped("Some images did not pass the visual check.", problems)
    return {"notes": [i.model_dump(mode="json") for i in problems if i.severity is not Severity.INFO], "draft": {}}


def _fail(state: State) -> None:
    with transaction() as db:
        db.get(RenderJob, state["subject_id"]).status = "FAILED"


def build() -> StateGraph:
    g = StateGraph(State)
    g.add_node("material_rendering", prepare)
    g.add_node("blender_render", wait_for_blender)
    g.add_node("visual_qa", inspect)
    g.add_edge(START, "material_rendering")
    g.add_edge("material_rendering", "blender_render")
    g.add_edge("blender_render", "visual_qa")
    g.add_edge("visual_qa", END)
    return g

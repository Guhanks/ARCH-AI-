"""Build the approved concept in 3D and measure the result."""

from __future__ import annotations

import hashlib

from langgraph.graph import END, START, StateGraph

from ai_engine.agents.compliance.contract import Input as ComplianceInput
from ai_engine.agents.geometry_construction.contract import Input as BuildInput
from ai_engine.agents.structural_plausibility.contract import Input as StructureInput
from ai_engine.orchestrator.errors import Stopped
from ai_engine.orchestrator.state import State
from ai_engine.workflows.common import call, dump, findings, need, stable_id
from backend.app.database import transaction
from backend.app.models import DesignConcept, GeometryModel
from backend.app.services import concepts, models3d, storage
from shared.contracts.common import Issue
from shared.contracts.model import ModelManifest


def _design(state: State):
    concept_id = state.get("concept_id") or state["subject_id"]
    with transaction() as db:
        row = db.get(DesignConcept, concept_id)
        if row.status != "APPROVED":
            raise Stopped("Approve the concept before building it in 3D.")
        _, uabm = concepts.building_of(db, row)
        return uabm, concepts.load(row), row.project_id


def construct(state: State) -> State:
    uabm, concept, project_id = _design(state)
    model_id = stable_id(state["job_id"], "model")
    result = call(state, "geometry_construction", BuildInput(uabm=uabm, concept=concept, model_id=model_id))
    built = need(result)
    storage.put(models3d.glb_key(project_id, model_id), built.glb, "model/gltf-binary")
    return {"model_id": model_id, "draft": {"manifest": built.manifest.model_dump(mode="json")}, "notes": dump(result.issues)}


def validate(state: State) -> State:
    uabm, concept, project_id = _design(state)
    manifest = ModelManifest.model_validate(state["draft"]["manifest"])
    # Read the stored file back: that is the one people will download.
    glb = storage.get(models3d.glb_key(project_id, state["model_id"]))
    report = need(call(state, "compliance", ComplianceInput(glb=glb, uabm=uabm, concept=concept, manifest=manifest)))
    with transaction() as db:
        known = db.get(GeometryModel, state["model_id"]) is not None
        row = models3d.store(db, db.get(DesignConcept, concept.concept_id), manifest, hashlib.sha256(glb).hexdigest(),
                             state["user_id"])  # fmt: skip
        if not known or row.status == "BUILT":
            models3d.save_validation(db, row, report)
    if not report.passed:
        reasons = findings(report.gate) + [Issue(code=f.code, severity=f.severity, message=f.message, element_ids=f.element_ids)
                                           for f in report.integrity]  # fmt: skip
        raise Stopped("The finished model does not match the drawing, so it was not released.", reasons)
    return {}


def structure(state: State) -> State:
    uabm, concept, _ = _design(state)
    flags = need(call(state, "structural_plausibility", StructureInput(uabm=uabm, concept=concept)))
    notes = [Issue(code=f.code, severity=f.severity, message=f.message, element_ids=f.element_ids) for f in flags]
    return {"notes": [*(state.get("notes") or []), *dump(notes)], "draft": {}}


def add_model_stages(g: StateGraph) -> None:
    g.add_node("geometry_construction", construct)
    g.add_node("compliance", validate)
    g.add_node("structural_plausibility", structure)
    g.add_edge("geometry_construction", "compliance")
    g.add_edge("compliance", "structural_plausibility")
    g.add_edge("structural_plausibility", END)


def build() -> StateGraph:
    g = StateGraph(State)
    add_model_stages(g)
    g.add_edge(START, "geometry_construction")
    return g

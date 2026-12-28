"""Package a validated model."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from ai_engine.agents.export_delivery.contract import Input as PackInput
from ai_engine.orchestrator.state import State
from ai_engine.workflows.common import call, need
from backend.app.database import transaction
from backend.app.models import Export, GeometryModel
from backend.app.services import audit, models3d, storage
from export_engine.delivery_manager import key


def pack(state: State) -> State:
    export_id = state["subject_id"]
    with transaction() as db:
        export = db.get(Export, export_id)
        export.status = "RUNNING"
        formats = export.formats
        created = export.created_at.strftime("%d %B %Y").lstrip("0")
        bundle = models3d.bundle(db, db.get(GeometryModel, export.geometry_model_id), export_id, created)
    try:
        out = need(call(state, "export_delivery", PackInput(bundle=bundle, formats=formats)))
        path = key(state["project_id"], export_id)
        checksum = storage.put(path, out.archive, "application/zip")
    except Exception:
        with transaction() as db:
            db.get(Export, export_id).status = "FAILED"
        raise
    with transaction() as db:
        export = db.get(Export, export_id)
        export.status, export.path, export.size, export.checksum = "SUCCEEDED", path, len(out.archive), checksum
        export.manifest = out.manifest.model_dump(mode="json")
        audit.record(db, "export.created", user_id=state["user_id"], project_id=state["project_id"], entity_type="export",
                     entity_id=export_id, formats=formats, size=len(out.archive))  # fmt: skip
    return {}


def build() -> StateGraph:
    g = StateGraph(State)
    g.add_node("export_delivery", pack)
    g.add_edge(START, "export_delivery")
    g.add_edge("export_delivery", END)
    return g

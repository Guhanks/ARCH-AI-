"""Read one drawing. Nothing is confirmed here; the reviewer does that next."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from ai_engine.orchestrator.state import State
from ai_engine.workflows.common import dump
from backend.app.database import transaction
from backend.app.models import Drawing, Project
from backend.app.services import drawings, jobs
from drawing_engine.ingestion import UnsupportedFile


def read(state: State) -> State:
    stage = "drawing_intelligence"
    jobs.begin(state["job_id"], stage)
    try:
        with transaction() as db:
            drawing = db.get(Drawing, state["subject_id"])
            result = drawings.ingest(db, drawing, db.get(Project, state["project_id"]))
    except UnsupportedFile as exc:
        with transaction() as db:
            row = db.get(Drawing, state["subject_id"])
            row.status, row.error = "FAILED", str(exc)
        raise
    jobs.end(state["job_id"], stage, result)
    return {"notes": dump(result.issues)}


def build() -> StateGraph:
    g = StateGraph(State)
    g.add_node("drawing_intelligence", read)
    g.add_edge(START, "drawing_intelligence")
    g.add_edge("drawing_intelligence", END)
    return g

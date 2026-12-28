"""Confirmed drawings to a reviewed building, with two points where a person decides."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select

from ai_engine.agents.architectural_reasoning.contract import Input as ReasonInput
from ai_engine.agents.building_classification.contract import Input as ClassifyInput
from ai_engine.agents.geometry_reconstruction.contract import Input as RebuildInput
from ai_engine.agents.multi_floor.contract import Input as FloorsInput
from ai_engine.agents.orientation.contract import Input as OrientInput
from ai_engine.orchestrator.human_approval import ask
from ai_engine.orchestrator.routing import if_blocked
from ai_engine.orchestrator.state import State
from ai_engine.workflows.common import call, dump, need, stable_id
from architecture_engine.orientation import apply_to_facades
from backend.app.core.exceptions import Blocked
from backend.app.database import transaction
from backend.app.models import BuildingVersion, Job, Project
from backend.app.repositories.lookup import newest
from backend.app.services import drawings, jobs, versions
from shared.contracts.building import UABM
from shared.contracts.common import Issue
from shared.enums import OrientationStatus, Severity


def reconstruct(state: State) -> State:
    with transaction() as db:
        name = db.get(Project, state["project_id"]).name
        try:
            sheets = drawings.sheets(db, state["project_id"])
        except Blocked as exc:
            return {"blocked": dump([Issue(code=exc.code, severity=Severity.ERROR, message=exc.message, needs_user=True)])}
    result = call(state, "geometry_reconstruction",
                  RebuildInput(project_id=state["project_id"], project_name=name, sheets=sheets))  # fmt: skip
    if not result.ok:
        return {"blocked": dump(result.issues)}
    north = [c.model_dump(mode="json") for s in sheets for c in s.analysis.north_candidates]
    return {"blocked": [], "draft": {"uabm": result.output.model_dump(mode="json"), "north": north}}


def drawing_review(state: State) -> State:
    """The reviewer corrects the drawing settings, then reconstruction runs again."""
    ask("drawing_review", state["blocked"])
    return {"blocked": []}


def orientation(state: State) -> State:
    u = _uabm(state)
    need(call(state, "orientation", OrientInput(uabm=u, candidates=state["draft"]["north"])))
    _keep_earlier_answers(state["project_id"], u)
    return _saved(state, u)


def classification(state: State) -> State:
    u = _uabm(state)
    need(call(state, "building_classification", ClassifyInput(uabm=u)))
    return _saved(state, u)


def reasoning(state: State) -> State:
    u = _uabm(state)
    need(call(state, "architectural_reasoning", ReasonInput(uabm=u)))
    return _saved(state, u)


def multi_floor(state: State) -> State:
    u = _uabm(state)
    need(call(state, "multi_floor", FloorsInput(uabm=u)))
    return _saved(state, u)


def save_draft(state: State) -> State:
    version_id = stable_id(state["job_id"], "building")
    with transaction() as db:
        if db.get(BuildingVersion, version_id) is None:
            older = list(db.scalars(select(BuildingVersion).where(
                BuildingVersion.project_id == state["project_id"], BuildingVersion.status == "DRAFT")))  # fmt: skip
            for draft in older:
                draft.status = "SUPERSEDED"
            last = newest(db, BuildingVersion, BuildingVersion.project_id == state["project_id"])
            versions.create_draft(
                db, project_id=state["project_id"], uabm=_uabm(state), user_id=state["user_id"],
                reason="Reconstructed from the drawings", parent=last.id if last else None, version_id=version_id,
            )  # fmt: skip
        db.get(Job, state["job_id"]).subject_id = version_id
    return {"building_version_id": version_id}


def geometry_review(state: State) -> State:
    """Waits until the building is approved. The approval itself is checked by the API."""
    with transaction() as db:
        points = versions.blockers(versions.load(db.get(BuildingVersion, state["building_version_id"])))
    ask("geometry_review", dump(points))
    jobs.end(state["job_id"], "geometry_review", note="approved")
    return {"draft": {}, "notes": []}


def _uabm(state: State) -> UABM:
    return UABM.model_validate(state["draft"]["uabm"])


def _saved(state: State, u: UABM) -> State:
    return {"draft": {**state["draft"], "uabm": u.model_dump(mode="json")}}


def _keep_earlier_answers(project_id: str, u: UABM) -> None:
    """Reading the drawings again should not ask for the same heights and directions twice."""
    with transaction() as db:
        last = newest(db, BuildingVersion, BuildingVersion.project_id == project_id)
        if last is None:
            return
        old = versions.load(last)
    u.site = old.site
    for level in u.vertical.levels:
        before = old.vertical.level(level.floor_id)
        if before:
            level.elevation, level.floor_to_floor = before.elevation, before.floor_to_floor
    for field in ("slab_thickness", "plinth_height", "parapet_height"):
        setattr(u.vertical, field, getattr(old.vertical, field))
    o = old.orientation
    if o.status is OrientationStatus.CONFIRMED or any(a.assumption_id == "A-NORTH" for a in o.assumptions):
        u.orientation.north_angle, u.orientation.status, u.orientation.source = o.north_angle, o.status, o.source
        u.orientation.assumptions = o.assumptions
    if o.front_known:
        u.orientation.front_direction, u.orientation.front_status = o.front_direction, o.front_status
    apply_to_facades(u)


def build() -> StateGraph:
    g = StateGraph(State)
    for name, step in (
        ("geometry_reconstruction", reconstruct), ("drawing_review", drawing_review), ("orientation", orientation),
        ("building_classification", classification), ("architectural_reasoning", reasoning), ("multi_floor", multi_floor),
        ("save_draft", save_draft), ("geometry_review", geometry_review),
    ):  # fmt: skip
        g.add_node(name, step)
    g.add_edge(START, "geometry_reconstruction")
    g.add_conditional_edges("geometry_reconstruction", if_blocked("drawing_review", "orientation"),
                            ["drawing_review", "orientation"])  # fmt: skip
    g.add_edge("drawing_review", "geometry_reconstruction")
    g.add_edge("orientation", "building_classification")
    g.add_edge("building_classification", "architectural_reasoning")
    g.add_edge("architectural_reasoning", "multi_floor")
    g.add_edge("multi_floor", "save_draft")
    g.add_edge("save_draft", "geometry_review")
    g.add_edge("geometry_review", END)
    return g

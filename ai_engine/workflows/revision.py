"""Apply a change request to a copy, prove what changed, wait for acceptance, then rebuild."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from ai_engine.agents.adaptability.contract import Input as CheckInput
from ai_engine.agents.revision_management.contract import Input as ReviseInput
from ai_engine.llm.registry import assistant
from ai_engine.orchestrator.errors import Stopped
from ai_engine.orchestrator.human_approval import ask
from ai_engine.orchestrator.state import State
from ai_engine.workflows.common import call, dump, findings, stable_id
from ai_engine.workflows.model import add_model_stages
from backend.app.database import transaction
from backend.app.models import BuildingVersion, DesignConcept, GeometryModel, Project, Revision
from backend.app.repositories.lookup import newest
from backend.app.services import concepts, jobs
from geometry_engine.kernel import CannotBuild, build_model
from revision_engine import impact_analyser
from shared.contracts.concept import ExteriorConcept
from shared.contracts.export import RevisionChange
from shared.contracts.model import ModelManifest
from shared.contracts.validation import GateReport
from shared.enums import GateOutcome


def _parent(state: State):
    with transaction() as db:
        revision = db.get(Revision, state["subject_id"])
        row = db.get(DesignConcept, revision.parent_version)
        version, uabm = concepts.building_of(db, row)
        allow_ai = db.get(Project, state["project_id"]).allow_ai
        return row.id, concepts.load(row), uabm, version.version, allow_ai


def revise(state: State) -> State:
    _, concept, uabm, _, allow_ai = _parent(state)
    if state["request"].get("rollback_to"):
        return _earlier(state)
    result = call(state, "revision_management", ReviseInput(
        uabm=uabm, concept=concept, new_concept_id=stable_id(state["job_id"], "concept"), text=state["request"].get("text", ""),
        changes=[RevisionChange.model_validate(c) for c in state["request"].get("changes", [])],
        assistant=assistant(allow_ai),
    ))  # fmt: skip
    if not result.ok:
        _mark(state, "REFUSED")
        raise Stopped("This change cannot be made.", result.issues)
    out = result.output
    with transaction() as db:
        db.get(Revision, state["subject_id"]).plan = {**out.plan.model_dump(mode="json"), "summary": out.summary}
    return {"draft": {"concept": out.concept.model_dump(mode="json")}, "notes": dump(result.issues)}


def _earlier(state: State) -> State:
    """A copy of an earlier approved version becomes the newest version."""
    jobs.begin(state["job_id"], "revision_management")
    with transaction() as db:
        target = db.get(DesignConcept, state["request"]["rollback_to"])
        concept = concepts.load(target)
        concept.concept_id = stable_id(state["job_id"], "concept")
        words = f"Same design as version {target.version}"
        db.get(Revision, state["subject_id"]).plan = {"summary": [words]}
    jobs.end(state["job_id"], "revision_management", note=words)
    return {"draft": {"concept": concept.model_dump(mode="json")}, "notes": []}


def check(state: State) -> State:
    _, _, uabm, number, _ = _parent(state)
    concept = ExteriorConcept.model_validate(state["draft"]["concept"])
    report = call(state, "adaptability", CheckInput(uabm=uabm, concept=concept, building_version=number)).output
    if report.outcome is not GateOutcome.APPROVED:
        _mark(state, "REFUSED")
        raise Stopped("The changed design no longer fits the building, so it was not applied.", findings(report))
    return {"reports": {"gate": report.model_dump(mode="json")}}


def impact(state: State) -> State:
    """Build both versions and compare every component."""
    jobs.begin(state["job_id"], "impact_analysis")
    parent_id, before, uabm, _, _ = _parent(state)
    after = ExteriorConcept.model_validate(state["draft"]["concept"])
    with transaction() as db:
        built = newest(db, GeometryModel, GeometryModel.concept_id == parent_id)
        old = ModelManifest.model_validate(built.manifest) if built else None
    try:
        old = old or build_model(uabm, before, "before").manifest
        new = build_model(uabm, after, "after").manifest
    except CannotBuild as exc:
        _mark(state, "REFUSED")
        raise Stopped(str(exc)) from exc
    result = impact_analyser.analyse(before, after, old, new)
    with transaction() as db:
        parent = db.get(DesignConcept, parent_id)
        row = concepts.store(
            db, version=db.get(BuildingVersion, parent.building_version_id), concept=after,
            report=GateReport.model_validate(state["reports"]["gate"]), user_id=state["user_id"], parent_id=parent_id,
        )  # fmt: skip
        revision = db.get(Revision, state["subject_id"])
        revision.impact, revision.result_version, revision.status = result.model_dump(mode="json"), row.id, "READY"
    jobs.end(state["job_id"], "impact_analysis",
             note=f"{len(result.changed) + len(result.added) + len(result.removed)} parts differ")  # fmt: skip
    return {"concept_id": after.concept_id, "draft": {}, "reports": {}}


def review(state: State) -> State:
    answer = ask("revision_review", state.get("notes"))
    jobs.end(state["job_id"], "revision_review", note="accepted" if answer.get("accepted") else "discarded")
    return {"decision": answer}


def _mark(state: State, status: str) -> None:
    with transaction() as db:
        db.get(Revision, state["subject_id"]).status = status


def build() -> StateGraph:
    g = StateGraph(State)
    for name, step in (("revision_management", revise), ("adaptability", check), ("impact_analysis", impact),
                       ("revision_review", review)):  # fmt: skip
        g.add_node(name, step)
    add_model_stages(g)
    g.add_edge(START, "revision_management")
    g.add_edge("revision_management", "adaptability")
    g.add_edge("adaptability", "impact_analysis")
    g.add_edge("impact_analysis", "revision_review")
    g.add_conditional_edges(
        "revision_review", lambda s: "geometry_construction" if s["decision"].get("accepted") else END,
        ["geometry_construction", END],
    )  # fmt: skip
    return g

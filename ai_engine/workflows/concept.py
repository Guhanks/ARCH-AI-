"""Propose exteriors and check each one. A correctable failure gets one automatic second attempt."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from ai_engine.agents.adaptability.contract import Input as CheckInput
from ai_engine.agents.exterior_design.contract import Input as DesignInput
from ai_engine.llm.registry import assistant
from ai_engine.orchestrator.errors import Stopped
from ai_engine.orchestrator.routing import retry_design
from ai_engine.orchestrator.state import State
from ai_engine.workflows.common import call, dump, findings, need, stable_id
from backend.app.database import transaction
from backend.app.models import BuildingVersion, Project
from backend.app.services import concepts, versions
from shared.contracts.concept import DesignPreferences, ExteriorConcept
from shared.contracts.validation import GateReport
from shared.enums import DesignStyle, GateOutcome, RoofType


def _building(state: State):
    with transaction() as db:
        row = db.get(BuildingVersion, state["request"]["building_version_id"])
        project = db.get(Project, state["project_id"])
        if row.status != "APPROVED":
            raise Stopped("Approve the building before designing its exterior.")
        return versions.load(row), row.version, project.allow_ai


def design(state: State) -> State:
    uabm, number, allow_ai = _building(state)
    prefs = DesignPreferences.model_validate(state["request"]["preferences"])
    helper = assistant(allow_ai)
    again = {b["style"] for b in state.get("blocked") or []}
    drafts, notes = dict(state.get("draft") or {}), list(state.get("notes") or [])
    for style in dict.fromkeys(prefs.styles):
        if again and style not in again:
            continue
        chosen = prefs
        if again:  # the plainest version of the same style
            chosen = prefs.model_copy(update={"sunshades": False, "roof_type": RoofType.FLAT})
        result = call(
            state, "exterior_design",
            DesignInput(uabm=uabm, building_version=number, concept_id=stable_id(state["job_id"], "concept", style),
                        style=style, preferences=chosen, assistant=None if again else helper),
            note=style.lower(),
        )  # fmt: skip
        concept = need(result)
        if concept.status == "NEEDS_INFORMATION":
            raise Stopped("More information is needed before a design can be made.", concept.unresolved_questions)
        drafts[style] = concept.model_dump(mode="json")
        notes += dump([i for i in result.issues if i.code == "AI_UNAVAILABLE"])
    return {"draft": drafts, "notes": notes, "attempt": state.get("attempt", 0) + 1}


def check(state: State) -> State:
    uabm, number, _ = _building(state)
    reports, again = {}, []
    for style, data in state["draft"].items():
        concept = ExteriorConcept.model_validate(data)
        report = need(call(state, "adaptability", CheckInput(uabm=uabm, concept=concept, building_version=number),
                           note=style.lower()))  # fmt: skip
        reports[style] = report.model_dump(mode="json")
        if report.outcome is GateOutcome.NEEDS_REVISION:
            again.append({"style": style, "reasons": [i.message for i in findings(report)]})
    return {"reports": reports, "blocked": again}


def save(state: State) -> State:
    """Failed designs are kept too, with the reasons, so the reviewer can see what was tried."""
    ids = []
    with transaction() as db:
        version = db.get(BuildingVersion, state["request"]["building_version_id"])
        for style in DesignStyle:
            if style in state["draft"]:
                row = concepts.store(
                    db, version=version, concept=ExteriorConcept.model_validate(state["draft"][style]),
                    report=GateReport.model_validate(state["reports"][style]), user_id=state["user_id"],
                )  # fmt: skip
                ids.append(row.id)
    return {"concept_ids": ids, "draft": {}, "reports": {}, "blocked": []}


def build() -> StateGraph:
    g = StateGraph(State)
    g.add_node("exterior_design", design)
    g.add_node("adaptability", check)
    g.add_node("save", save)
    g.add_edge(START, "exterior_design")
    g.add_edge("exterior_design", "adaptability")
    g.add_conditional_edges("adaptability", retry_design("save"), ["exterior_design", "save"])
    g.add_edge("save", END)
    return g

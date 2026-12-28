"""Every agent: typed input and output, a prompt that states its limits, and honest results."""

from __future__ import annotations

import json

import pytest

from adaptability_engine import check_concept
from ai_engine.agents.base import AgentInput
from ai_engine.agents.exterior_design.agent import describe
from ai_engine.agents.registry import AGENTS
from ai_engine.llm.providers import GeminiProvider, ProviderError
from ai_engine.llm.registry import Assistant
from ai_engine.llm.structured_output import ask, schema_for
from drawing_engine.reconstruction.building import Sheet
from drawing_engine.reconstruction.scale import from_user
from shared.contracts import DesignPreferences, RenderRequest
from shared.enums import ApprovalStatus, GateOutcome, GeneratorKind
from tests.helpers import approved_concept, building, primitives


class FakeProvider:
    name = "fake"

    def __init__(self, *answers) -> None:
        self.answers, self.calls = list(answers), []

    def complete(self, *, model, system, prompt, schema):
        self.calls.append({"model": model, "system": system, "prompt": prompt, "schema": schema})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else json.dumps(answer)


def helper(*answers) -> Assistant:
    return Assistant(FakeProvider(*answers), "design-model", "parse-model")


def call(name: str, **fields):
    agent = AGENTS[name]
    module = __import__(f"ai_engine.agents.{name}.contract", fromlist=["Input"])
    return agent.run(module.Input(**fields))


def finish(color="#F0EDE4", texture="PLASTER", name="Lime plaster"):
    return {"name": name, "color": color, "texture": texture}


BRIEF = {
    "name": "Quiet lines", "intent": "Calm horizontal planes.", "main_wall": finish(), "second_wall": finish("#B9AFA0"),
    "accent": finish("#8A5A3B", "WOOD"), "trim": finish("#303336", "NONE"), "window_frames": finish("#26292B", "METAL"),
    "doors": finish("#7A4E2D", "WOOD"), "roof": finish("#B9B7B1", "CONCRETE"), "roof_type": "FLAT",
    "parapet_height": 1.1, "sunshade_depth": 0.6, "floor_band_projection": 0.05, "entrance": "PORTAL", "feature_bay": True,
    "vertical_fins": False, "timber_screen": False, "base_course_height": 0.0, "rationale": ["The front has one door."],
}  # fmt: skip


def test_there_are_fifteen_and_each_states_its_limits():
    assert sorted(a.number for a in AGENTS.values()) == list(range(1, 16))
    for agent in AGENTS.values():
        text = agent.prompt()
        assert "Rules" in text and any(w in text.lower() for w in ("never", "do not", "only")), agent.name
        module = __import__(f"ai_engine.agents.{agent.name}.contract", fromlist=["Input"])
        assert issubclass(module.Input, AgentInput)


def test_analysis_to_validated_model_through_the_agents():
    prims = primitives("l_shaped")
    first = call("drawing_intelligence", drawing_id="D1", primitives=prims)
    assert first.ok and first.output.views and first.duration_ms is not None
    analysis = first.output
    unconfirmed = call("geometry_reconstruction", project_id="P", project_name="x", sheets=[
        Sheet(analysis.model_copy(update={"scale": analysis.scale.model_copy(update={"status": "UNKNOWN"})}), prims)])  # fmt: skip
    assert not unconfirmed.ok and unconfirmed.issues[0].needs_user  # it stops and asks
    analysis.scale = from_user(analysis.scale.metres_per_unit)
    uabm = call("geometry_reconstruction", project_id="P", project_name="x", sheets=[Sheet(analysis, prims)]).output
    north = call("orientation", uabm=uabm, candidates=analysis.north_candidates)
    assert north.evidence and uabm.facades
    assert call("building_classification", uabm=uabm).output.shape == "L_SHAPED"
    assert call("architectural_reasoning", uabm=uabm).output.adjacencies
    assert call("multi_floor", uabm=uabm).ok

    ready = building("l_shaped")
    concept = call("exterior_design", uabm=ready, building_version=1, concept_id="C", style="CONTEMPORARY",
                   preferences=DesignPreferences()).output  # fmt: skip
    for a in concept.assumptions:
        a.approval_status = ApprovalStatus.APPROVED
    assert call("adaptability", uabm=ready, concept=concept, building_version=1).output.outcome is GateOutcome.APPROVED
    built = call("geometry_construction", uabm=ready, concept=concept, model_id="M").output
    report = call("compliance", glb=built.glb, uabm=ready, concept=concept, manifest=built.manifest).output
    assert report.passed
    assert call("structural_plausibility", uabm=ready, concept=concept).ok
    render = {"render_job_id": "R", "request": RenderRequest(model_id="M"), "manifest": built.manifest, "glb_key": "k",
              "output_prefix": "p"}  # fmt: skip
    assert call("material_rendering", validation=report, **render).output.glb_sha256 == report.glb_sha256
    refused = call("material_rendering", validation=report.model_copy(update={"passed": False}), **render)
    assert not refused.ok and refused.issues[0].code == "MODEL_NOT_VALIDATED"


def test_an_unreadable_model_stops_instead_of_passing():
    u = building("l_shaped")
    c = approved_concept(u)
    built = call("geometry_construction", uabm=u, concept=c, model_id="M").output
    assert not call("compliance", glb=b"not a model", uabm=u, concept=c, manifest=built.manifest).ok


# -- with a model -------------------------------------------------------------
def design_with(assistant, **prefs):
    u = building("l_shaped")
    r = call("exterior_design", uabm=u, building_version=1, concept_id="C", style="CONTEMPORARY",
             preferences=DesignPreferences(**prefs), assistant=assistant)  # fmt: skip
    return u, r


def test_ai_brief_sets_parameters_and_still_faces_the_checker():
    assistant = helper(BRIEF)
    u, r = design_with(assistant)
    c = r.output
    assert c.generator.kind is GeneratorKind.AI and c.generator.model == "design-model" and c.generator.prompt_version
    assert c.material("M-PRIMARY").base_color == "#F0EDE4" and c.roofs[0].parapet_height == 1.0  # the confirmed height wins
    assert check_concept(u, c, 1).outcome is not GateOutcome.REJECTED
    assert {m.source_opening_id for m in c.opening_mappings} == set(u.openings())


def test_only_outline_facts_are_sent():
    assistant = helper(BRIEF)
    u, _ = design_with(assistant)
    sent = assistant.provider.calls[0]["prompt"]
    labels = {r.label for f in u.floors for r in f.rooms if r.label}
    assert not any(x in sent for x in labels) and u.metadata.name not in sent and "path" not in describe(u)


@pytest.mark.parametrize(
    "answers",
    [
        [{**BRIEF, "roof_type": "DOME"}, {**BRIEF, "sunshade_depth": 40}],
        ["not json", "still not json"],
        [ProviderError("The Gemini key is not valid.")],
        [ProviderError("busy", retry=True), ProviderError("busy", retry=True)],
    ],
)
def test_bad_ai_answers_fall_back_to_the_rules(answers):
    _, r = design_with(helper(*answers))
    assert r.ok and r.output.generator.kind is GeneratorKind.RULE_BASED
    assert any(i.code == "AI_UNAVAILABLE" for i in r.issues)


def test_one_bad_answer_is_repaired():
    assistant = helper("oops", BRIEF)
    _, r = design_with(assistant)
    assert r.output.generator.kind is GeneratorKind.AI and "not valid" in assistant.provider.calls[1]["prompt"]


def test_ai_reads_only_what_the_rules_did_not():
    u = building("l_shaped")
    c = approved_concept(u)
    answer = {"changes": [{"operation": "SET_MATERIAL_COLOR", "material_id": "M-ACCENT", "color": "#446655"}], "not_understood": []}
    assistant = helper(answer)
    r = call("revision_management", uabm=u, concept=c, new_concept_id="C2",
             text="Remove the portal. Give the timber a mossy tone. Move the front door.", assistant=assistant)  # fmt: skip
    assert r.ok and r.output.concept.material("M-ACCENT").base_color == "#446655"
    sent = assistant.provider.calls[0]["prompt"]
    assert "mossy" in sent and "front door" not in sent
    assert any(i.code == "REVISION_REFUSED" for i in r.issues)


def test_revision_with_unknown_ids_is_stopped():
    u = building("l_shaped")
    c = approved_concept(u)
    bad = {"changes": [{"operation": "SET_MATERIAL_COLOR", "material_id": "M-NOPE", "color": "#446655"}], "not_understood": []}
    r = call("revision_management", uabm=u, concept=c, new_concept_id="C2", text="Make it mossy", assistant=helper(bad))
    assert not r.ok and r.issues[0].code == "REVISION_IMPOSSIBLE"


def test_ai_layer_names_are_only_suggestions():
    prims = primitives("l_shaped").model_copy(deep=True)
    for line in prims.lines:
        if "GLAZ" in line.layer.upper():
            line.layer = "VITRAGE"
    plain = call("drawing_intelligence", drawing_id="D", primitives=prims).output
    assert next(x for x in plain.layers if x.name == "VITRAGE").suggested_role == "UNKNOWN"
    assistant = helper({"layers": [{"name": "VITRAGE", "role": "WINDOW"}, {"name": "INVENTED", "role": "DOOR"}]})
    r = call("drawing_intelligence", drawing_id="D", primitives=prims, assistant=assistant)
    layer = next(x for x in r.output.layers if x.name == "VITRAGE")
    assert layer.suggested_role == "WINDOW" and layer.confidence < 0.6 and "AI" in layer.reason
    assert r.output.views and "INVENTED" not in {x.name for x in r.output.layers}


def test_wall_layer_with_an_unknown_name_is_a_question():
    """Its lines give it away, but only the user can confirm it."""
    prims = primitives("l_shaped").model_copy(deep=True)
    for line in prims.lines:
        if "WALL" in line.layer.upper():
            line.layer = "MUR-EXT"
    r = call("drawing_intelligence", drawing_id="D", primitives=prims)
    layer = next(x for x in r.output.layers if x.name == "MUR-EXT")
    assert layer.suggested_role == "WALL" and layer.confidence < 0.6
    assert "WALL_LAYER_UNKNOWN" in {i.code for i in r.issues}


def test_schemas_use_only_plain_keywords():
    from ai_engine.agents.exterior_design.contract import DesignBrief
    from ai_engine.agents.revision_management.contract import PlanDraft

    for model in (DesignBrief, PlanDraft):
        text = json.dumps(schema_for(model))
        assert "$ref" not in text and "anyOf" not in text and "pattern" not in text


def test_gemini_adapter_request_and_errors():
    """Against a local stand-in for the service; the live service needs a key."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from pydantic import BaseModel

    class Answer(BaseModel):
        a: int

    seen, status = [], {"code": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            stamp = "2026-12-28T00:00:00Z"
            body = {"id": "1", "status": "completed", "model": "m", "created": stamp, "updated": stamp,
                    "steps": [{"type": "model_output", "content": [{"type": "text", "text": '{"a": 1}'}]}]}  # fmt: skip
            data = json.dumps(body if status["code"] == 200 else {"error": {"code": status["code"], "message": "x"}}).encode()
            self.send_response(status["code"])
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    provider = GeminiProvider("key", 5, f"http://127.0.0.1:{server.server_port}")
    assert ask(provider, model="gemini-x", system="s", prompt="p", answer=Answer).a == 1
    assert seen[0]["model"] == "gemini-x" and seen[0]["response_format"]["schema"]["properties"]["a"]
    status["code"] = 401
    with pytest.raises(ProviderError, match="key is not valid"):
        ask(provider, model="gemini-x", system="s", prompt="p", answer=Answer)
    server.shutdown()


def test_description_names_only_what_the_design_contains():
    """The words follow the parts: a gable is not mentioned over a flat roof, nor shades that were removed."""
    from ai_engine.agents.exterior_design.designer import design
    from revision_engine.model_modifier import apply
    from shared.contracts.concept import DesignPreferences
    from shared.contracts.export import RevisionChange, RevisionPlan
    from shared.enums import DesignStyle

    u = building("courtyard")
    c = design(u, 1, "C1", DesignStyle.TRADITIONAL, DesignPreferences())
    assert "gable" not in c.design_intent
    assert "flat roof" in c.design_intent and "shaded windows" in c.design_intent
    plan = RevisionPlan(request="Remove the sunshades", changes=[RevisionChange(operation="REMOVE_COMPONENTS", component_type="SUNSHADE")])
    assert "shaded" not in apply(u, c, plan, "C2").design_intent
    blue = design(u, 1, "C3", DesignStyle.TRADITIONAL, DesignPreferences(primary_color="#3355AA"))
    assert "ream plaster" not in blue.design_intent and "ream" not in blue.material("M-PRIMARY").name

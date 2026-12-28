"""Interrupted, repeated and failing work."""

from __future__ import annotations

import pytest

from tests.benchmarks.draw import draw, to_dxf
from tests.benchmarks.office_style import office_pdf
from tests.benchmarks.shapes import by_name

pytestmark = pytest.mark.stack


def dxf(name: str = "narrow_urban") -> bytes:
    return to_dxf(draw(by_name(name)))


class PowerCut(BaseException):
    """The worker process disappears: nothing gets the chance to clean up."""


@pytest.fixture
def approved(me):
    concept = me.concepts(me.building(dxf()))[0]["id"]
    me.approve_concept(concept)
    return concept


def test_a_job_continues_after_the_worker_dies(me, approved, monkeypatch):
    from ai_engine.agents.compliance.agent import ComplianceAgent
    from ai_engine.agents.geometry_construction.agent import GeometryConstructionAgent
    from ai_engine.orchestrator.runner import run
    from backend.app.services import jobs

    started = []
    monkeypatch.setattr(jobs, "enqueue", lambda job_id, decision=None: started.append(job_id))
    job_id = me.post("/models/generate", {"concept_id": approved})["job_id"]
    built, real_build, real_check = [], GeometryConstructionAgent.work, ComplianceAgent.work
    monkeypatch.setattr(GeometryConstructionAgent, "work", lambda self, d: (built.append(1), real_build(self, d))[1])

    def cut(self, data):
        raise PowerCut

    monkeypatch.setattr(ComplianceAgent, "work", cut)
    with pytest.raises(PowerCut):
        run(job_id)
    j = me.get(f"/jobs/{job_id}")
    assert j["status"] == "RUNNING" and j["completed_stages"] == ["geometry_construction"] and 0 < j["progress"] < 100

    monkeypatch.setattr(ComplianceAgent, "work", real_check)
    assert run(job_id) == "SUCCEEDED"  # the queue delivers the message again
    assert len(built) == 1, "finished stages are not repeated"
    assert run(job_id) == "SKIPPED"
    assert len(me.get(f"/projects/{me.project}/models")) == 1


def test_a_model_that_fails_validation_is_not_released(me, approved, monkeypatch):
    """The build step is sabotaged. The measured file gives it away."""
    from ai_engine.agents.geometry_construction import agent
    from ai_engine.agents.geometry_construction.agent import GeometryConstructionAgent
    from shared.contracts import UABM

    real = GeometryConstructionAgent.work

    def shifted(self, data):
        uabm = UABM.model_validate(data.uabm.model_dump())
        for o in uabm.openings().values():
            if o.opening_type == "WINDOW":
                o.width = round(o.width * 0.8, 3)
        return real(self, data.model_copy(update={"uabm": uabm}))

    assert agent
    monkeypatch.setattr(GeometryConstructionAgent, "work", shifted)
    job = me.job(me.post("/models/generate", {"concept_id": approved})["job_id"], "FAILED")
    assert job["issues"] and job["can_retry"]
    model = me.get(f"/projects/{me.project}/models")[0]
    assert model["status"] == "REJECTED"
    me.post(f"/models/{model['id']}/render", {"views": ["front"]}, expect=409)
    me.post(f"/models/{model['id']}/export", {"formats": ["GLB"]}, expect=409)
    assert {s["key"]: s["state"] for s in me.get(f"/projects/{me.project}/steps")}["model"] == "ATTENTION"

    monkeypatch.setattr(GeometryConstructionAgent, "work", real)
    again = me.post(f"/jobs/{job['job_id']}/retry")
    me.job(again["job_id"])
    assert [m["status"] for m in me.get(f"/projects/{me.project}/models")] == ["VALIDATED", "REJECTED"]


def test_an_answer_given_twice_counts_once(me):
    from ai_engine.orchestrator.runner import run

    building = me.building(dxf())
    job = next(j for j in me.get(f"/projects/{me.project}/jobs") if j["workflow"] == "building")
    assert job["status"] == "SUCCEEDED"
    assert run(job["job_id"], {"approved": True}) == "SKIPPED"
    assert len(me.get(f"/projects/{me.project}/buildings")) == 1 and building


def test_reading_again_keeps_the_answers(me):
    building = me.building(dxf())
    before = me.get(f"/buildings/{building}")["uabm"]
    fresh = me.reconstruct()
    after = me.get(f"/buildings/{fresh}")
    assert after["version"] == 2 and after["uabm"]["vertical"]["levels"] == before["vertical"]["levels"]
    assert after["uabm"]["orientation"]["front_direction"] == before["orientation"]["front_direction"]


def test_an_unreadable_drawing_fails_with_a_reason_and_can_be_left_out(me):
    import io

    import ezdxf

    text = io.StringIO()
    ezdxf.new().write(text)
    blank = text.getvalue().encode()
    out = me.call("POST", "/drawings/upload", data={"project_id": me.project}, files={"file": ("empty.dxf", blank)})
    job = me.job(out["jobs"][0]["job_id"], "FAILED")
    assert "No linework" in job["error"]
    drawing = me.get(f"/projects/{me.project}/drawings")[0]
    assert drawing["status"] == "FAILED" and drawing["error"]
    me.call("PATCH", f"/drawings/{drawing['id']}", json={"included": False})
    assert me.confirm(me.upload(dxf())[0])["status"] == "CONFIRMED"
    me.reconstruct()


def test_blender_answer_that_arrives_early_or_twice(me, approved, monkeypatch):
    """The Blender worker is replaced here; the real one is used in tests/end_to_end."""
    from ai_engine.orchestrator.runner import run
    from backend.app.services import jobs
    from workers.celery_app import app

    model = me.model(approved)["id"]
    sent, started = [], []
    monkeypatch.setattr(app, "send_task", lambda name, args, queue: sent.append((name, args, queue)))
    monkeypatch.setattr(jobs, "enqueue", lambda job_id, decision=None: started.append(job_id))
    r = me.post(f"/models/{model}/render", {"views": ["front", "front"]})
    assert r["views"] == ["front"]
    assert run(r["job_id"], {"ok": True, "views": []}) == "NOT_WAITING"
    assert run(r["job_id"]) == "RUNNING"
    name, args, queue = sent[0]
    assert (name, queue, len(sent)) == ("workers.render", "blender", 1) and args[1]["views"] == ["front"]
    jobs.part_done(r["job_id"], "blender_render", 1, 2, "front")
    assert me.get(f"/jobs/{r['job_id']}")["progress"] == 50
    assert run(r["job_id"], {"ok": False, "error": "Blender stopped before the images were ready."}) == "FAILED"
    assert run(r["job_id"], {"ok": True, "views": ["front"]}) == "SKIPPED"
    assert len(sent) == 1, "resuming must not start Blender again"
    assert me.get(f"/projects/{me.project}/renders")[0]["status"] == "FAILED"
    again = me.post(f"/jobs/{r['job_id']}/retry")
    assert again["subject_id"] != r["id"] and started[-1] == again["job_id"]


def test_an_unreachable_queue_is_reported(me, approved, monkeypatch):
    from kombu.exceptions import OperationalError

    from backend.app.services import jobs
    from workers.celery_app import app

    def down(*args, **kw):
        raise OperationalError("connection refused")

    monkeypatch.undo()
    monkeypatch.setattr(app, "send_task", down)
    job = me.job(me.post("/models/generate", {"concept_id": approved})["job_id"], "FAILED")
    assert "queue" in job["error"] and job["can_retry"] and jobs


def test_edits_at_the_same_moment_are_all_kept(me):
    """Two people, or one person clicking fast, must not overwrite each other."""
    from concurrent.futures import ThreadPoolExecutor

    for d in me.upload(to_dxf(draw(by_name("l_shaped")))):
        me.confirm(d)
    building = me.reconstruct()
    rooms = [r["room_id"] for f in me.get(f"/buildings/{building}")["uabm"]["floors"] for r in f["rooms"]]
    names = {room: f"Room {i}" for i, room in enumerate(rooms)}
    heights = me.get(f"/buildings/{building}/height-suggestions")
    tasks = [
        lambda r=r, n=n: me.post(
            f"/buildings/{building}/edits", {"edits": [{"op": "LABEL_SPACE", "space_id": r, "label": n}]}
        )
        for r, n in names.items()
    ]
    tasks += [
        lambda: me.call("PUT", f"/buildings/{building}/heights", json=heights),
        lambda: me.call("PATCH", f"/orientation/{building}/confirm", json={"front_direction": 270}),
        lambda: me.call("PUT", f"/buildings/{building}/site", json={"constraints": ["Keep the tree"]}),
    ]
    with ThreadPoolExecutor(len(tasks)) as pool:
        list(pool.map(lambda t: t(), tasks))
    u = me.get(f"/buildings/{building}")["uabm"]
    assert {r["room_id"]: r["label"] for f in u["floors"] for r in f["rooms"]} == names
    assert u["site"]["constraints"] == ["Keep the tree"]
    assert u["orientation"]["front_direction"] is not None
    assert u["vertical"]["plinth_height"]["value"] is not None


def test_walls_found_by_shape_wait_for_the_reviewer(me):
    drawing = me.upload(office_pdf(), "office.pdf")[0]
    body = {
        "metres_per_unit": drawing["analysis"]["scale"]["metres_per_unit"],
        "views": [{k: v[k] for k in ("view_id", "drawing_type", "floor_index")} for v in drawing["analysis"]["views"]],
    }
    path = f"/drawings/{drawing['id']}/confirm"
    first = me.call("PATCH", path, json=body)
    assert first["status"] == "NEEDS_REVIEW" and [i["code"] for i in first["open_points"]] == ["WALL_LAYER_UNKNOWN"]
    guessed = [x["name"] for x in drawing["analysis"]["layers"] if x["suggested_role"] == "WALL"]
    then = me.call("PATCH", path, json=body | {"layer_roles": dict.fromkeys(guessed, "WALL")})
    assert then["status"] == "CONFIRMED" and not then["open_points"]
    assert me.get(f"/buildings/{me.reconstruct()}")["uabm"]["floors"][0]["walls"]


def test_a_new_scale_reads_the_shapes_again(me):
    """Doors and dimension lines are told apart by their real size, so a wrong scale hides them."""
    drawing = me.upload(office_pdf(), "office.pdf")[0]
    by_shape = lambda d: [i["message"] for i in d["analysis"]["issues"] if i["code"] == "LINES_SORTED_BY_SHAPE"]  # noqa: E731
    path = f"/drawings/{drawing['id']}/confirm"
    right = drawing["analysis"]["scale"]["metres_per_unit"]
    wrong = me.call("PATCH", path, json={"metres_per_unit": right * 10})
    assert by_shape(wrong) != by_shape(drawing)
    assert by_shape(me.call("PATCH", path, json={"metres_per_unit": right})) == by_shape(drawing)

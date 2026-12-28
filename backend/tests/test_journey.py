"""The whole path from drawing to package, except rendering, which needs the Blender worker."""

from __future__ import annotations

import io
import json
import zipfile

import pytest

from tests.benchmarks.draw import draw, to_dxf
from tests.benchmarks.shapes import by_name

pytestmark = pytest.mark.stack


def dxf(name: str) -> bytes:
    return to_dxf(draw(by_name(name)))


def states(me) -> dict[str, str]:
    return {s["key"]: s["state"] for s in me.get(f"/projects/{me.project}/steps")}


def test_drawing_to_package(me):
    assert states(me)["drawings"] == "TODO"
    drawing = me.upload(dxf("l_shaped"))[0]
    assert drawing["status"] == "NEEDS_REVIEW", "nothing is confirmed without a person"
    assert me.get(f"/drawings/{drawing['id']}/preview")["lines"]

    # Reconstruction refuses to start before the review.
    refused = me.post(f"/projects/{me.project}/reconstruct", expect=422)
    assert refused["error"]["code"] == "DRAWINGS_UNCONFIRMED"
    assert me.confirm(drawing)["status"] == "CONFIRMED"
    building = me.reconstruct()
    assert states(me)["orientation"] == "ATTENTION" and states(me)["heights"] == "ATTENTION"

    # Approval is refused while north, front and heights are unknown.
    refused = me.post(f"/buildings/{building}/approve", expect=422)
    codes = {i["code"] for i in refused["error"]["details"]}
    assert {"FRONT_UNKNOWN", "HEIGHT_UNKNOWN"} <= codes
    me.post("/concepts/generate", {"building_id": building}, expect=409)
    approved = me.complete(building)
    assert approved["status"] == "APPROVED"
    assert me.get(f"/projects/{me.project}/jobs")[0]["status"] == "SUCCEEDED"

    listed = me.concepts(building, styles=["CONTEMPORARY", "MINIMALIST", "TROPICAL", "TRADITIONAL"])
    assert len(listed) == 4 and all(c["outcome"] == "APPROVED" for c in listed)
    chosen = listed[0]["id"]
    me.post("/models/generate", {"concept_id": chosen}, expect=409)
    refused = me.post(f"/concepts/{chosen}/approve", expect=422)
    assert refused["error"]["code"] == "ASSUMPTIONS_OPEN"
    me.approve_concept(chosen)
    model = me.model(chosen)
    assert model["status"] == "VALIDATED" and model["validation"]["passed"]
    glb = me.get(f"/models/{model['id']}/glb")
    assert glb[:4] == b"glTF"
    assert me.post(f"/models/{model['id']}/validate")["passed"]

    # A change, then back again.
    revision = me.revise(chosen, "Paint the front white and remove the sunshades")
    assert revision["status"] == "READY" and revision["impact"]["changed"] and not revision["impact"]["unexpected"]
    me.post(f"/concepts/{revision['result_id']}/approve", expect=409)
    second = me.accept(revision)
    assert second["version"] == 2 and second["status"] == "VALIDATED"
    back = me.post("/revisions/rollback", {"concept_id": revision["result_id"], "target_id": chosen})
    me.job(back["job"]["job_id"], "WAITING_FOR_USER")
    back = me.get(f"/revisions/{back['id']}")
    third = me.accept(back)
    hashes = [
        {c["component_id"]: c["geometry_hash"] for c in me.get(f"/models/{i}")["manifest"]["components"]}
        for i in (model["id"], second["id"], third["id"])
    ]
    assert hashes[0] == hashes[2] != hashes[1], "going back gives exactly the first model"

    refused = me.post(f"/models/{third['id']}/export", {"formats": ["BLEND"]}, expect=409)
    assert refused["error"]["code"] == "RENDER_FIRST"
    archive = zipfile.ZipFile(io.BytesIO(me.export(third["id"], ["GLB", "DAE", "IFC", "SKP"])))
    manifest = json.loads(archive.read("manifest.json"))
    assert {f["format"] for f in manifest["files"] if f["verified"]} >= {"GLB", "DAE", "IFC", "SKP"}
    assert states(me)["export"] == "DONE"
    actions = [a["action"] for a in me.get(f"/projects/{me.project}/activity?limit=200")]
    for expected in ("file.uploaded", "drawing.confirmed", "building.approved", "concept.approved", "model.built",
                     "revision.requested", "export.created", "export.downloaded"):  # fmt: skip
        assert expected in actions


def test_correcting_an_approved_building_makes_a_new_version(me):
    first = me.building(dxf("narrow_urban"))
    concept = me.concepts(first)[0]["id"]
    me.approve_concept(concept)
    u = me.get(f"/buildings/{first}")["uabm"]
    window = next(o for f in u["floors"] for o in f["openings"] if o["opening_type"] == "WINDOW")
    edit = {"op": "UPDATE_OPENING", "opening_id": window["opening_id"], "width": round(window["width"] + 0.1, 3)}
    draft = me.post(f"/buildings/{first}/edits", {"edits": [edit]})
    assert draft["id"] != first and draft["parent_version"] == first and draft["status"] == "DRAFT"
    assert me.get(f"/buildings/{first}")["uabm"] == u, "the approved version is untouched"
    me.post(f"/buildings/{draft['id']}/approve")
    assert me.get(f"/buildings/{first}")["status"] == "SUPERSEDED"
    # Work based on the old building can no longer go on.
    me.post("/models/generate", {"concept_id": concept}, expect=409)
    me.post("/revisions", {"concept_id": concept, "text": "Paint the front white"}, expect=409)
    assert me.get(f"/concepts/{concept}")["building_current"] is False


def test_impossible_changes_are_refused_with_a_reason(me):
    building = me.building(dxf("narrow_urban"))
    concept = me.concepts(building)[0]["id"]
    me.approve_concept(concept)
    r = me.revise(concept, "Add another floor", expect="FAILED")
    assert r["status"] == "REFUSED" and r["job"]["issues"][0]["code"] == "REVISION_REFUSED"
    discarded = me.revise(concept, "Paint the front white")
    me.post(f"/revisions/{discarded['id']}/discard")
    assert me.get(f"/revisions/{discarded['id']}")["status"] == "DISCARDED"
    assert me.get(f"/concepts/{discarded['result_id']}")["status"] == "REJECTED"
    me.post(f"/revisions/{discarded['id']}/accept", {"accepted_assumptions": []}, expect=409)
    assert len(me.get(f"/projects/{me.project}/models")) == 0

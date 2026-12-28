"""The real services: API over HTTP, queue, both workers and Blender. Needs ``./dev.ps1 up``."""

from __future__ import annotations

import io
import json
import os
import zipfile

import httpx
import pytest

from tests.benchmarks.draw import draw, to_dxf, to_pdf
from tests.benchmarks.shapes import by_name
from tests.journey import Journey

pytestmark = pytest.mark.stack
BASE = os.environ.get("API_URL", "http://127.0.0.1:8000")


@pytest.fixture
def me():
    with httpx.Client(base_url=BASE, timeout=60) as http:
        try:
            health = http.get("/health").json()
        except httpx.HTTPError:
            pytest.skip("the stack is not running")
        assert health["status"] == "ok", health
        j = Journey(http, patience=300)
        j.register("End-to-end test")
        j.new_project("End-to-end test")
        yield j


def test_pdf_to_rendered_package(me):
    concept = me.concepts(me.building(to_pdf(draw(by_name("courtyard"))), "sheet.pdf"))[0]["id"]
    me.approve_concept(concept)
    model = me.model(concept)["id"]
    render = me.render(model, ["perspective_front", "aerial"])
    assert render["status"] == "SUCCEEDED" and render["visual"]["passed"] and len(render["assets"]) == 2
    for a in render["assets"]:
        assert me.get(f"/renders/{a['id']}/image")[:8] == b"\x89PNG\r\n\x1a\n"
    package = zipfile.ZipFile(io.BytesIO(me.export(model, ["GLB", "DAE", "IFC", "SKP", "BLEND"])))
    manifest = json.loads(package.read("manifest.json"))
    checked = {f["format"] for f in manifest["files"] if f["verified"]}
    assert checked >= {"GLB", "DAE", "IFC", "SKP", "BLEND"}


def test_change_is_built_and_accepted(me):
    concept = me.concepts(me.building(to_dxf(draw(by_name("t_shaped")))))[0]["id"]
    me.approve_concept(concept)
    first = me.model(concept)
    change = me.revise(concept, "Make the parapet 0.6 m high")
    assert not change["impact"]["unexpected"]
    second = me.accept(change)
    assert second["version"] == first["version"] + 1 and second["status"] == "VALIDATED"

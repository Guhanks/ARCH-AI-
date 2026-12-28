"""The delivery ZIP: complete, checked, and impossible to make from an unvalidated model."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import replace

import pymupdf
import pytest
from PIL import Image

from adaptability_engine import check_concept
from export_engine.asset_validator import reference_boxes
from export_engine.delivery_manager import download_name
from export_engine.model_packager import Bundle, CannotExport, check_package, package
from geometry_engine.interchange.glb import write_glb
from geometry_engine.kernel import build_model
from tests.helpers import approved_concept, building
from validation_engine.validate import validate_model


@pytest.fixture(scope="module")
def bundle():
    u = building("l_shaped")
    c = approved_concept(u)
    m = build_model(u, c, "M-1")
    glb = write_glb(m)
    picture = io.BytesIO()
    Image.new("RGB", (640, 360), "#aabbcc").save(picture, "PNG")
    boxes = {k: [list(map(float, lo)), list(map(float, hi))] for k, (lo, hi) in reference_boxes(glb).items()}
    return Bundle(
        export_id="E-1", project_name="Villa <Test> & Sons", created="1 January 2027", uabm=u, concept=c, model=m.manifest,
        glb=glb, gate=check_concept(u, c, 1), validation=validate_model(glb, u, c, m.manifest),
        renders={"front": picture.getvalue()}, blend=b"BLENDER", blend_readback=json.dumps(boxes).encode(),
    )  # fmt: skip


def test_package_holds_every_file_and_a_true_manifest(bundle):
    data, record = package(bundle, ["GLB", "DAE", "IFC", "SKP", "BLEND"])
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = set(z.namelist())
        text = "".join(p.get_text() for p in pymupdf.open(stream=z.read("reports/report.pdf")))
    assert {f"model/model.{x}" for x in ("glb", "dae", "ifc", "skp", "blend")} <= names
    assert {"reports/report.pdf", "data/building.json", "renders/front.png", "README.txt"} <= names
    assert all(f.verified for f in record.files if f.path.startswith("model/model."))
    assert any("Not verified in SketchUp" in n for n in record.notes)
    assert "Villa <Test> & Sons" in text and "Not a structural" in text and "PARAPET" not in text


def test_damaged_package_is_noticed(bundle):
    data, _ = package(bundle, ["GLB"])
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as z, zipfile.ZipFile(out, "w") as w:
        for n in z.namelist():
            w.writestr(n, z.read(n) if n != "data/concept.json" else b"{}")
    with pytest.raises(CannotExport):
        check_package(out.getvalue())


def test_unvalidated_or_swapped_models_are_refused(bundle):
    failed = bundle.validation.model_copy(update={"passed": False})
    with pytest.raises(CannotExport, match="not passed"):
        package(replace(bundle, validation=failed), ["GLB"])
    with pytest.raises(CannotExport, match="not the one"):
        package(replace(bundle, glb=bundle.glb + b" "), ["GLB"])
    other = approved_concept(bundle.uabm, "TROPICAL")
    with pytest.raises(CannotExport, match="reproduced"):
        package(replace(bundle, concept=other), ["GLB"])


def test_blend_needs_a_render_and_a_matching_read_back(bundle):
    with pytest.raises(CannotExport, match="Render the model first"):
        package(replace(bundle, blend=None), ["BLEND"])
    with pytest.raises(CannotExport, match="failed its check"):
        package(replace(bundle, blend_readback=b"{}"), ["BLEND"])


def test_download_name_is_safe():
    assert download_name("../Villa / Näme", 2) == "villa-n-me-model-v2.zip"

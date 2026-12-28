"""Sabotage finished models. Gate 2 must catch every case by measuring the file."""

from __future__ import annotations

import json
import struct

import numpy as np
import pytest
from manifold3d import Manifold

from adaptability_engine import check_model
from geometry_engine.interchange.glb import write_glb
from geometry_engine.kernel import build_model
from geometry_engine.kernel.solids import to_mesh
from shared.enums import ApprovalStatus, DesignStyle, GateOutcome
from tests.benchmarks.shapes import ALL
from tests.helpers import approved_concept, building
from validation_engine.geometry import GlbProbe, UnreadableModel
from validation_engine.validate import validate_model

NAMES = [f().name for f in ALL]


def gate(u, c, data: bytes):
    return check_model(u, c, GlbProbe(data), "M-1", 1)


def rebuild(model):
    """Refresh meshes after a part's solid was edited, then write the file."""
    for part in model.parts:
        part.mesh = to_mesh(part.solid)
    return write_glb(model)


@pytest.mark.parametrize("kind", ["dxf", "pdf"])
@pytest.mark.parametrize("name", NAMES)
def test_every_benchmark_builds_and_passes(name, kind):
    u = building(name, kind)
    for style in DesignStyle:
        c = approved_concept(u, style)
        model = build_model(u, c, "M-1")
        assert not model.warnings
        report = validate_model(write_glb(model), u, c, model.manifest)
        assert report.gate.outcome is GateOutcome.APPROVED, [
            f.message for k in report.gate.failed for f in k.findings
        ]
        assert report.passed and not report.integrity


def _part(model, prefix):
    return next(p for p in model.parts if p.component_id.startswith(prefix))


def drop(prefix):
    def run(model):
        i = model.parts.index(_part(model, prefix))
        del model.parts[i], model.manifest.components[i]

    return run


def shift(prefix, by):
    def run(model):
        p = _part(model, prefix)
        p.solid = p.solid.translate(by)

    return run


def everywhere(fn):
    def run(model):
        for p in model.parts:
            p.solid = fn(p.solid)

    return run


def fill_window(model):
    for p in model.parts:
        if p.component_id.startswith("WALL-"):
            p.solid = p.solid.hull()


def taller_walls(model):
    p = _part(model, "WALL-")
    p.solid = p.solid.scale((1, 1, 1.4))


def cover_front(model):
    p = _part(model, "BAND-")
    lo, hi = p.bounds()
    p.solid = Manifold.cube((hi[0] - lo[0], hi[1] - lo[1], 4)).translate((lo[0], lo[1], 0.4))


def wrong_origin(model):
    r = next(r for r in model.manifest.components if r.component_id.startswith("BAND-"))
    r.origin_type = "CONFIRMED"


def no_source(model):
    model.manifest.components[0].source_id = None


def turned_north(model):
    model.manifest.north_angle = (model.manifest.north_angle + 90) % 360


def turned_front(model):
    model.manifest.front_direction = (model.manifest.front_direction + 180) % 360


SABOTAGE = {
    "missing_wall": drop("WALL-"),
    "missing_window": drop("WINDOW-"),
    "missing_roof": drop("ROOF-"),
    "missing_slab": drop("SLAB-"),
    "missing_band": drop("BAND-"),
    "moved_wall": shift("WALL-", (0.06, 0.06, 0)),
    "sunk_slab": shift("SLAB-", (0, 0, -0.1)),
    "raised_roof": shift("ROOF-", (0, 0, 0.8)),
    "detached_band": shift("BAND-", (0, -1.0, 0)),
    "mirrored": everywhere(lambda s: s.mirror((1, 0, 0))),
    "rotated": everywhere(lambda s: s.rotate((0, 0, 90))),
    "scaled_up_1_percent": everywhere(lambda s: s.scale((1.01, 1.01, 1))),
    "millimetres": everywhere(lambda s: s.scale((1000, 1000, 1000))),
    "raised": everywhere(lambda s: s.translate((0, 0, 0.05))),
    "windows_filled_in": fill_window,
    "taller_wall": taller_walls,
    "openings_covered": cover_front,
    "wrong_origin": wrong_origin,
    "no_source": no_source,
    "turned_north": turned_north,
    "turned_front": turned_front,
}


@pytest.mark.parametrize("case", SABOTAGE)
@pytest.mark.parametrize("name", ["l_shaped", "courtyard", "cantilever", "irregular"])
def test_sabotaged_models_are_refused(name, case):
    u = building(name)
    c = approved_concept(u)
    model = build_model(u, c, "M-1")
    SABOTAGE[case](model)
    assert gate(u, c, rebuild(model)).outcome is not GateOutcome.APPROVED


EDITS = ["moved", "widened", "lowered", "taller", "thicker_slab"]


def edit_plan(u, how):
    o = u.ordered_floors()[0].openings
    window = next(x for x in o if x.opening_type == "WINDOW")
    if how == "moved":
        wall = u.walls()[window.wall_id]
        along = np.sign(np.subtract(wall.end_point, wall.start_point).round(6)) * 0.1
        window.center = (window.center[0] + along[0], window.center[1] + along[1])
    elif how == "widened":
        window.width += 0.1
    elif how == "lowered":
        window.sill_height.value -= 0.1
    elif how == "taller":
        window.head_height.value += 0.1
    elif how == "thicker_slab":
        u.vertical.slab_thickness.value += 0.05


@pytest.mark.parametrize("how", EDITS)
@pytest.mark.parametrize("name", ["l_shaped", "u_shaped", "narrow_urban"])
def test_model_built_from_a_changed_plan_is_rejected(name, how):
    """Everything agrees with itself, but not with the approved building."""
    original, altered = building(name), building(name)
    edit_plan(altered, how)
    model = build_model(altered, approved_concept(altered), "M-1")
    report = gate(original, approved_concept(original), write_glb(model))
    assert report.outcome is GateOutcome.REJECTED


def test_filled_courtyard_is_rejected():
    u = building("courtyard")
    c = approved_concept(u)
    model = build_model(u, c, "M-1")
    roof = _part(model, "ROOF-")
    lo, hi = roof.bounds()
    roof.solid = Manifold.cube(tuple(hi - lo)).translate(tuple(lo))
    report = gate(u, c, rebuild(model))
    assert report.outcome is GateOutcome.REJECTED
    assert "VOID_COVERED" in {f.code for k in report.failed for f in k.findings}


def test_extra_storey_is_rejected():
    u = building("l_shaped")
    c = approved_concept(u)
    model = build_model(u, c, "M-1")
    for p in model.parts:
        if p.component_id.startswith("WALL-"):
            p.solid = p.solid + p.solid.translate((0, 0, 3.0))
    assert gate(u, c, rebuild(model)).outcome is GateOutcome.REJECTED


def test_overlapping_solids_are_found():
    u = building("l_shaped")
    c = approved_concept(u)
    model = build_model(u, c, "M-1")
    shift("SUNSHADE-", (0, 0.1, 0))(model)
    report = gate(u, c, rebuild(model))
    assert "SOLIDS_OVERLAP" in {f.code for k in report.failed for f in k.findings}


def _edit_json(data: bytes, fn) -> bytes:
    size = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20 : 20 + size])
    fn(doc)
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    rest = data[20 + size :]
    return struct.pack("<4sII", b"glTF", 2, 20 + len(text) + len(rest)) + struct.pack("<I4s", len(text), b"JSON") + text + rest


def test_open_mesh_is_found():
    u = building("l_shaped")
    c = approved_concept(u)
    data = write_glb(build_model(u, c, "M-1"))

    def lose_a_triangle(doc):
        for key in ("POSITION", "NORMAL", "TEXCOORD_0"):
            doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"][key]]["count"] -= 3

    report = gate(u, c, _edit_json(data, lose_a_triangle))
    assert "SOLID_OPEN" in {f.code for k in report.failed for f in k.findings}


def test_stripped_labels_are_found():
    u = building("l_shaped")
    c = approved_concept(u)
    data = write_glb(build_model(u, c, "M-1"))

    def strip(doc):
        for item in doc["meshes"] + doc["nodes"]:
            item.pop("extras", None)

    assert gate(u, c, _edit_json(data, strip)).outcome is not GateOutcome.APPROVED


def test_unapproved_assumption_blocks_the_model():
    u = building("l_shaped")
    c = approved_concept(u)
    data = write_glb(build_model(u, c, "M-1"))
    c.assumptions[0].approval_status = ApprovalStatus.PENDING
    report = gate(u, c, data)
    assert report.outcome is GateOutcome.NEEDS_REVISION


def test_truncated_file_is_refused():
    u = building("l_shaped")
    data = write_glb(build_model(u, approved_concept(u), "M-1"))
    with pytest.raises(UnreadableModel):
        GlbProbe(data[: len(data) // 2])


def test_changed_file_fails_integrity():
    u = building("l_shaped")
    c = approved_concept(u)
    model = build_model(u, c, "M-1")
    drop("COPING-")(model)
    full = build_model(u, c, "M-1").manifest
    report = validate_model(write_glb(model), u, c, full)
    assert not report.passed
    assert "COMPONENT_LOST" in {f.code for f in report.integrity}


def test_structure_is_flagged_not_judged():
    u = building("cantilever")
    report = validate_model(write_glb(m := build_model(u, c := approved_concept(u), "M-1")), u, c, m.manifest)
    codes = {f.code for f in report.structural}
    assert "CANTILEVER" in codes and report.passed
    assert all("engineer" in f.message for f in report.structural)

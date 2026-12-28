"""The benchmark must notice mistakes. A measurement that cannot fail proves nothing."""

from __future__ import annotations

import pytest

import scripts.evaluate_benchmarks as bench
import tests.helpers as helpers


def _spoil(monkeypatch, change):
    real = helpers.building

    def spoiled(*args, **kwargs):
        plan = real(*args, **kwargs)
        change(plan.floors[0])
        return plan

    monkeypatch.setattr(helpers, "building", spoiled)


def _drop_wall(f):
    # An inner wall, so the footprint used to line the plans up stays the same.
    f.walls.remove(next(w for w in f.walls if w.wall_type == "INTERNAL"))


def _double_wall(f):
    f.walls.append(f.walls[0].model_copy(update={"wall_id": "W-EXTRA"}))


def _drop_opening(f):
    f.openings.pop()


def _double_opening(f):
    f.openings.append(f.openings[0].model_copy(update={"opening_id": "D-EXTRA"}))


def _window_to_door(f):
    next(o for o in f.openings if o.opening_type == "WINDOW").opening_type = "DOOR"


def _shift_opening(f):
    o = f.openings[0]
    o.center = (o.center[0] + 0.05, o.center[1])


def _rename_room(f):
    f.rooms[0].label = "SOMETHING ELSE"


@pytest.mark.parametrize(
    ("change", "metric"),
    [
        (_drop_wall, "wall_recall"), (_double_wall, "wall_precision"), (_drop_opening, "opening_recall"),
        (_double_opening, "opening_precision"), (_window_to_door, "opening_recall"),
        (_shift_opening, "opening_recall"), (_rename_room, "room_accuracy"),
    ],
)  # fmt: skip
def test_recognition_mistakes_lower_the_score(monkeypatch, change, metric):
    good, _ = bench.recognition("l_shaped", "dxf")
    assert good[metric][0] == good[metric][1]
    _spoil(monkeypatch, change)
    bad, notes = bench.recognition("l_shaped", "dxf")
    assert bad[metric][0] < bad[metric][1]
    assert notes


def test_wrong_north_and_scale_lower_the_score(monkeypatch):
    real = helpers.building

    def turned(*args, **kwargs):
        plan = real(*args, **kwargs)
        plan.orientation.north_angle += 2
        return plan

    monkeypatch.setattr(helpers, "building", turned)
    from drawing_engine import analysis

    read = analysis.analyse

    def scaled(*args, **kwargs):
        out = read(*args, **kwargs)
        out.scale.metres_per_unit *= 1.01
        return out

    monkeypatch.setattr(analysis, "analyse", scaled)
    for kind in ("dxf", "pdf"):
        tally, _ = bench.recognition("l_shaped", kind)
        assert tally["orientation_accuracy"] == [0, 1]
        assert tally["scale_accuracy"] == [0, 1]


def test_a_gate_that_approves_everything_is_exposed(monkeypatch):
    import adaptability_engine
    import tests.compliance.test_model_gate as gates
    from shared.enums import GateOutcome

    class Yes:
        outcome = GateOutcome.APPROVED

    monkeypatch.setattr(adaptability_engine, "check_concept", lambda *a: Yes)
    monkeypatch.setattr(gates, "gate", lambda *a: Yes)
    for tally, notes in (bench.concept_gate("l_shaped"), bench.model_gate("l_shaped")):
        hits, out_of = tally["false_approval_rate"]
        assert hits == out_of > 20
        assert len(notes) == hits


def test_missing_parts_are_counted(monkeypatch):
    from geometry_engine import kernel

    build = kernel.build_model

    def short(*args):
        model = build(*args)
        i = next(i for i, p in enumerate(model.parts) if p.component_id.startswith("SUNSHADE-"))
        del model.parts[i], model.manifest.components[i]
        return model

    monkeypatch.setattr(kernel, "build_model", short)
    tally, notes = bench.models("l_shaped", "CONTEMPORARY")
    found, expected = tally["model_completeness"]
    assert found == expected - 1
    assert tally["false_rejection_rate"] == [1, 1]
    assert any("SUNSHADE" in n for n in notes)


def test_bad_exports_are_counted(monkeypatch):
    from geometry_engine.sketchup import writer

    monkeypatch.setattr(writer, "write_skp", lambda model: b"not a SketchUp file")
    tally, notes = bench.models("l_shaped", "CONTEMPORARY")
    assert tally["export_success"] == [3, 4]
    assert any("SKP" in n for n in notes)


def test_real_drawing_is_compared_with_the_hand_check(tmp_path):
    from tests.benchmarks.draw import draw, to_dxf
    from tests.benchmarks.shapes import by_name

    truth = by_name("l_shaped").floors[0]
    source = tmp_path / "office.dxf"
    source.write_bytes(to_dxf(draw(by_name("l_shaped"))))
    seen = bench.real_drawing(str(source))
    assert not seen["checked_by_hand"] and not seen["problems"]
    floor = seen["floors"][0]
    assert floor["doors"] + floor["windows"] == len(truth.openings)

    import json

    wanted = {**floor, "doors": floor["doors"] + 1, "footprint_area": floor["footprint_area"] * 1.1, "rooms": ["CINEMA"]}
    source.with_suffix(".json").write_text(json.dumps({"floors": [wanted, {"index": 4}]}))
    problems = " ".join(bench.real_drawing(str(source))["problems"])
    assert "doors found" in problems and "m2 expected" in problems and "CINEMA" in problems and "Floor 4" in problems


def test_unreadable_real_drawing_is_reported_not_raised(tmp_path):
    source = tmp_path / "broken.dxf"
    source.write_bytes(b"this is not a drawing")
    assert bench.real_drawing(str(source))["problems"]

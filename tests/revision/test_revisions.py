"""Edits: understood or reported, applied to the right parts, and nothing else changes."""

from __future__ import annotations

from functools import lru_cache

import pytest

from adaptability_engine import check_concept
from geometry_engine.interchange.glb import write_glb
from geometry_engine.kernel import build_model
from revision_engine import impact_analyser, version_manager
from revision_engine.intent_parser import parse
from revision_engine.model_modifier import CannotApply, apply
from revision_engine.modification_planner import describe, order
from shared.contracts import UABM
from shared.contracts.concept import ExteriorConcept
from shared.enums import ApprovalStatus, GateOutcome
from tests.helpers import approved_concept, building
from validation_engine.validate import validate_model


@lru_cache(maxsize=8)
def _base(name: str, style: str):
    u = building(name)
    c = approved_concept(u, style.split("/")[0], sunshades="bare" not in style)
    return u.model_dump_json(), c.model_dump_json(), build_model(u, c, "M-1").manifest


def base(name="l_shaped", style="CONTEMPORARY"):
    u, c, m = _base(name, style)
    return UABM.model_validate_json(u), ExteriorConcept.model_validate_json(c), m


def revise(name, style, text):
    u, c, before = base(name, style)
    plan = order(parse(text, c, u))
    assert plan.changes and not plan.not_understood and not plan.refused, plan
    assert all(describe(x, u, c) for x in plan.changes)
    new = apply(u, c, plan, "C-2")
    for a in new.assumptions:
        a.approval_status = ApprovalStatus.APPROVED
    model = build_model(u, new, "M-2")
    return u, c, new, model, impact_analyser.analyse(c, new, before, model.manifest)


CASES = [
    ("l_shaped", "CONTEMPORARY", "Change the front facade to exposed brick", {"WALL"}),
    ("l_shaped", "CONTEMPORARY", "paint the whole house white", {"WALL", "SLAB", "PARAPET", "COLUMN"}),
    ("narrow_urban", "TROPICAL", "make the window frames black", {"WINDOW"}),
    ("l_shaped", "CONTEMPORARY", "raise the parapet by 200 mm", {"PARAPET", "COPING"}),
    ("l_shaped", "CONTEMPORARY", "Remove the sunshades on the rear", {"SUNSHADE"}),
    ("narrow_urban", "CONTEMPORARY", "make the roof a gable roof", {"ROOF", "PARAPET", "COPING"}),
    ("courtyard", "CONTEMPORARY", "make the sunshades 0.75 m deep", {"SUNSHADE"}),
    ("l_shaped", "CONTEMPORARY", "remove the portal and paint the left side beige", {"PORTAL", "WALL"}),
    ("u_shaped", "MINIMALIST/bare", "add sunshades on the front", {"SUNSHADE"}),
]


@pytest.mark.parametrize(("name", "style", "text", "kinds"), CASES)
def test_only_the_requested_parts_change(name, style, text, kinds):
    u, old, new, model, impact = revise(name, style, text)
    touched = [*impact.changed, *impact.added, *impact.removed]
    assert touched and not impact.unexpected
    records = {r.component_id: r for r in (*_base(name, style)[2].components, *model.manifest.components)}
    assert {records[i].component_type.value for i in touched} <= kinds
    assert impact.unchanged_count > len(touched) or "whole" in text
    assert check_concept(u, new, 1).outcome is GateOutcome.APPROVED
    data = write_glb(model)
    assert validate_model(data, u, new, model.manifest).passed


def test_original_is_untouched():
    u, c, _ = base()
    before = c.model_dump_json()
    apply(u, c, parse("remove the sunshades. paint the house green", c, u), "C-2")
    assert c.model_dump_json() == before


def test_side_words_reach_only_that_side():
    u, c, _ = base()
    new = apply(u, c, parse("use red brick on the left side", c, u), "C-2")
    changed = {t.facade_id for t, o in zip(new.facade_treatments, c.facade_treatments, strict=True) if t != o}
    assert changed == {f.facade_id for f in u.facades if f.side == "LEFT"}


@pytest.mark.parametrize(
    "text",
    [
        "move the front window to the left", "make the living room bigger", "add another floor",
        "remove the door at the back", "add a window in the kitchen", "widen the entrance door",
        "make the windows larger", "delete the internal wall", "remove the railing",
    ],
)  # fmt: skip
def test_changes_to_the_confirmed_building_are_refused(text):
    u, c, _ = base()
    plan = parse(text, c, u)
    assert plan.refused and not plan.changes


@pytest.mark.parametrize("text", ["make it nicer", "something with more character", "what does this cost?"])
def test_vague_requests_are_reported_not_guessed(text):
    u, c, _ = base()
    plan = parse(text, c, u)
    assert plan.not_understood and not plan.changes


def test_compass_words_need_a_known_north():
    u, c, _ = base()
    assert parse("paint the north side white", c, u).changes
    u.orientation.north_angle, u.orientation.status = None, "UNKNOWN"
    assert "north is not known" in parse("paint the north side white", c, u).not_understood[0]


def test_impossible_values_are_refused():
    u, c, _ = base()
    for text in ("set the parapet to 5 m", "make the sunshades 4 m deep"):
        with pytest.raises(CannotApply):
            apply(u, c, parse(text, c, u), "C-2")


def test_new_assumptions_need_approval_again():
    u, c, _ = base("narrow_urban")
    new = apply(u, c, parse("make the roof hipped", c, u), "C-2")
    status = {a.assumption_id: a.approval_status for a in new.assumptions}
    assert status["A-ROOF"] == "PENDING"


def test_adaptability_still_guards_revisions():
    """A deep shade that would hit another wing is stopped by AACS, not by the reviser."""
    u, c, _ = base("u_shaped")
    new = apply(u, c, parse("make the sunshades 3 m deep", c, u), "C-2")
    assert check_concept(u, new, 1).outcome is not GateOutcome.APPROVED


def test_version_rules():
    parents = {"a": None, "b": "a", "c": "b", "x": None}
    assert version_manager.next_version([1, 2, 5]) == 6
    assert version_manager.lineage("c", parents) == ["c", "b", "a"]
    assert version_manager.rollback_target("c", "a", parents, {"a"}) == "a"
    for target in ("x", "b", "c"):
        with pytest.raises(version_manager.VersionError):
            version_manager.rollback_target("c", target, parents, {"a", "c", "x"})

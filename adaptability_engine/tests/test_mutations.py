"""Break good designs on purpose. AACS must not approve a single one."""

from __future__ import annotations

import pytest
from shapely.affinity import scale, translate

from adaptability_engine import check_concept
from ai_engine.agents.exterior_design.designer import design
from shared.contracts import DesignPreferences
from shared.contracts.concept import FacadeComponent
from shared.enums import ApprovalStatus, DesignStyle, GateOutcome, OriginType
from shared.plan_geometry import from_shapely, polygons, union_of
from tests.benchmarks.shapes import ALL
from tests.helpers import building

NAMES = [f().name for f in ALL]


def _reshape(mass, fn):
    mass.footprint = [from_shapely(p) for p in polygons(fn(union_of(mass.footprint)))]


def drop_opening(u, c):
    c.opening_mappings.pop()


def move_opening(u, c):
    m = c.opening_mappings[0]
    m.center = (m.center[0] + 0.08, m.center[1] + 0.08)


def widen_opening(u, c):
    c.opening_mappings[0].width += 0.10


def raise_sill(u, c):
    c.opening_mappings[-1].sill_elevation += 0.15


def lower_head(u, c):
    c.opening_mappings[0].head_elevation -= 0.15


def wrong_wall(u, c):
    m = c.opening_mappings[0]
    m.wall_id = next(w for w in u.walls() if w != m.wall_id)


def duplicate_opening(u, c):
    c.opening_mappings.append(c.opening_mappings[0].model_copy())


def invent_opening(u, c):
    c.opening_mappings.append(c.opening_mappings[0].model_copy(update={"source_opening_id": "O-NEW"}))


def swap_opening_type(u, c):
    m = c.opening_mappings[0]
    m.opening_type = "WINDOW" if m.opening_type == "DOOR" else "DOOR"


def grow_footprint(u, c):
    _reshape(c.massing[0], lambda g: g.buffer(0.10, join_style="mitre"))


def shift_footprint(u, c):
    _reshape(c.massing[0], lambda g: translate(g, 0.10, 0))


def stretch_footprint(u, c):
    _reshape(c.massing[-1], lambda g: scale(g, 1.02, 1.0))


def mirror_footprint(u, c):
    _reshape(c.massing[0], lambda g: translate(scale(g, -1, 1), 0.3, 0))


def drop_floor(u, c):
    c.massing.pop()


def extra_storey(u, c):
    m = c.massing[-1]
    c.massing.append(
        m.model_copy(update={"massing_id": "MASS-X", "floor_id": "FL-X", "base_elevation": m.top_elevation,
                             "top_elevation": m.top_elevation + 3})
    )  # fmt: skip


def raise_floor(u, c):
    c.massing[-1].top_elevation += 0.5


def thicker_slab(u, c):
    c.slab_thickness += 0.1


def turn_north(u, c):
    c.north_angle = (c.north_angle + 180) % 360


def forget_north(u, c):
    c.north_angle = None


def turn_front(u, c):
    c.front_direction = (c.front_direction + 90) % 360


def cover_window(u, c):
    f = next(f for f in u.facades if f.opening_ids)
    o = u.openings()[f.opening_ids[0]]
    base = u.vertical.level(f.floor_id).elevation.value
    c.components.append(
        FacadeComponent(
            component_id="BAD-1", component_type="CLADDING", facade_id=f.facade_id, u_start=0, u_end=f.length,
            z_bottom=base + o.sill_height.value, z_top=base + o.head_height.value, projection=0.05,
            material_id=c.materials[0].material_id,
        )
    )  # fmt: skip


def run_past_wall(u, c):
    k = c.components[0]
    c.components[0] = k.model_copy(update={"u_end": u.facade(k.facade_id).length + 0.5})


def unknown_facade(u, c):
    c.components[0] = c.components[0].model_copy(update={"facade_id": "F-NOPE"})


def float_above(u, c):
    k = c.components[0]
    c.components[0] = k.model_copy(update={"z_bottom": k.z_bottom + 5, "z_top": k.z_top + 5})


def unknown_material(u, c):
    c.components[0] = c.components[0].model_copy(update={"material_id": "M-NOPE"})


def claim_confirmed(u, c):
    c.components[0] = c.components[0].model_copy(update={"origin_type": OriginType.CONFIRMED})


def duplicate_component(u, c):
    c.components.append(c.components[0].model_copy())


def drop_treatment(u, c):
    c.facade_treatments.pop(0)


def drop_roof(u, c):
    c.roofs.pop()


def low_roof(u, c):
    c.roofs[0].base_elevation -= 0.5


def shrink_roof(u, c):
    r = c.roofs[0]
    r.outline = [from_shapely(p) for p in polygons(union_of(r.outline).buffer(-0.6))]


def grow_roof(u, c):
    r = c.roofs[0]
    r.outline = [from_shapely(p) for p in polygons(union_of(r.outline).buffer(0.4, join_style="mitre"))]


def hide_assumptions(u, c):
    c.assumptions = []


def reject_assumption(u, c):
    c.assumptions[0].approval_status = ApprovalStatus.REJECTED


def other_project(u, c):
    c.project_id = "PRJ-OTHER"


def older_building(u, c):
    c.building_version = 2


MUTATIONS = [
    drop_opening, move_opening, widen_opening, raise_sill, lower_head, wrong_wall, duplicate_opening, invent_opening,
    swap_opening_type, grow_footprint, shift_footprint, stretch_footprint, mirror_footprint, drop_floor, extra_storey,
    raise_floor, thicker_slab, turn_north, forget_north, turn_front, cover_window, run_past_wall, unknown_facade,
    float_above, unknown_material, claim_confirmed, duplicate_component, drop_treatment, drop_roof, low_roof,
    shrink_roof, grow_roof, hide_assumptions, reject_assumption, other_project, older_building,
]  # fmt: skip
#: Changes to confirmed geometry must be rejected outright, not sent back for a touch-up.
CRITICAL = {
    drop_opening, move_opening, widen_opening, raise_sill, wrong_wall, invent_opening, grow_footprint, shift_footprint,
    stretch_footprint, drop_floor, extra_storey, raise_floor, turn_north, turn_front, other_project,
}  # fmt: skip


@pytest.mark.parametrize("kind", ["dxf", "pdf"])
@pytest.mark.parametrize("name", NAMES)
def test_good_designs_pass(name, kind):
    u = building(name, kind)
    for style in DesignStyle:
        c = design(u, 1, "C-1", style, DesignPreferences())
        report = check_concept(u, c, 1)
        assert report.outcome is GateOutcome.APPROVED, [f.message for k in report.failed for f in k.findings]
        assert report.score == 100
        assert len(report.checks) == 10


@pytest.mark.parametrize("mutate", MUTATIONS, ids=lambda f: f.__name__)
@pytest.mark.parametrize("name", NAMES)
def test_no_false_approval(name, mutate):
    u = building(name)
    c = design(u, 1, "C-1", DesignStyle.CONTEMPORARY, DesignPreferences())
    mutate(u, c)
    report = check_concept(u, c, 1)
    assert report.outcome is not GateOutcome.APPROVED
    if mutate in CRITICAL:
        assert report.outcome is GateOutcome.REJECTED


@pytest.mark.parametrize("what", ["massing", "roof"])
def test_covered_courtyard_is_rejected(what):
    u = building("courtyard")
    c = design(u, 1, "C-1", DesignStyle.MINIMALIST, DesignPreferences())
    for item in c.massing if what == "massing" else c.roofs:
        rings = item.footprint if what == "massing" else item.outline
        for p in rings:
            p.holes = []
    assert check_concept(u, c, 1).outcome is GateOutcome.REJECTED


def test_high_score_cannot_buy_approval():
    u = building("large_complex")
    c = design(u, 1, "C-1", DesignStyle.CONTEMPORARY, DesignPreferences())
    drop_opening(u, c)
    report = check_concept(u, c, 1)
    assert report.score > 95 and report.grade == "Excellent"
    assert report.outcome is GateOutcome.REJECTED


def test_missing_heights_ask_instead_of_guessing():
    u = building("l_shaped", heights=False)
    c = design(u, 1, "C-1", DesignStyle.CONTEMPORARY, DesignPreferences())
    assert c.status == "NEEDS_INFORMATION" and not c.components and not c.roofs
    assert check_concept(u, c, 1).outcome is GateOutcome.INSUFFICIENT_INFORMATION


def test_unknown_front_asks():
    u = building("l_shaped")
    u.orientation.front_direction = None
    c = design(u, 1, "C-1", DesignStyle.CONTEMPORARY, DesignPreferences())
    assert any(q.code == "FRONT_UNKNOWN" for q in c.unresolved_questions)
    assert check_concept(u, c, 1).outcome is GateOutcome.INSUFFICIENT_INFORMATION


def test_invented_north_is_rejected():
    u = building("l_shaped")
    u.orientation.north_angle = None
    c = design(u, 1, "C-1", DesignStyle.CONTEMPORARY, DesignPreferences())
    assert c.north_angle is None
    assert check_concept(u, c, 1).outcome is GateOutcome.APPROVED
    c.north_angle = 90.0
    assert check_concept(u, c, 1).outcome is GateOutcome.REJECTED


def test_broken_rule_never_passes(monkeypatch):
    from adaptability_engine import engine

    def boom(ctx):
        raise RuntimeError("no")

    monkeypatch.setitem(engine.CONCEPT_RULES, "ROOF", boom)
    u = building("l_shaped")
    c = design(u, 1, "C-1", DesignStyle.CONTEMPORARY, DesignPreferences())
    assert check_concept(u, c, 1).outcome is GateOutcome.INSUFFICIENT_INFORMATION


def test_user_approved_exception_is_accepted():
    u = building("l_shaped")
    c = design(u, 1, "C-1", DesignStyle.MINIMALIST, DesignPreferences())
    c.opening_mappings[0].width += 0.2
    assert check_concept(u, c, 1).outcome is GateOutcome.REJECTED
    c.opening_mappings[0].exception_approved_by = "user-1"
    assert check_concept(u, c, 1).outcome is GateOutcome.APPROVED

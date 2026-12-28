"""Stair tower, portico and setting: built from what the plan shows, and refused when they are not."""

import io
import math

import ifcopenshell
import numpy as np
import pytest
import trimesh
from shapely.affinity import rotate
from shapely.geometry import Point

from adaptability_engine import check_concept, check_model
from ai_engine.agents.exterior_design.designer import design
from ai_engine.agents.exterior_design.styles import STYLES
from architecture_engine.orientation.front import likely_front
from architecture_engine.reasoning import reason
from geometry_engine.interchange.glb import write_glb
from geometry_engine.interchange.ifc import write_ifc
from geometry_engine.kernel import build_model
from geometry_engine.sketchup.writer import write_skp
from revision_engine import impact_analyser
from revision_engine.intent_parser import parse
from revision_engine.model_modifier import CannotApply, apply
from revision_engine.modification_planner import describe, order
from shared.contracts import DesignPreferences
from shared.contracts.concept import Block, ProposedElement
from shared.contracts.orientation import OrientationRecord
from shared.enums import ApprovalStatus, DesignStyle, OriginType, RoofType, WallType
from shared.plan_geometry import Frame, from_shapely, to_shapely, union_of
from tests.drawing.test_office_style import reviewed
from tests.helpers import building
from validation_engine.geometry import GlbProbe

MODERN = [DesignStyle.CONTEMPORARY, DesignStyle.MINIMALIST]


@pytest.fixture(scope="module")
def plan():
    return reviewed()


def proposal(u, style=DesignStyle.CONTEMPORARY, **prefs):
    return design(u, 1, "C-1", style, DesignPreferences(**prefs))


def approve(c):
    for a in c.assumptions:
        a.approval_status = ApprovalStatus.APPROVED
    return c


def codes(report):
    return {f.code for k in report.checks for f in k.findings if k.status != "PASS"}


def groups(c):
    return {e.group for e in c.elements}


def element(c, eid) -> ProposedElement:
    return next(e for e in c.elements if e.element_id == eid)


@pytest.mark.parametrize("style", MODERN)
def test_the_whole_street_front_passes_both_gates(plan, style):
    c = proposal(plan, style)
    assert groups(c) == {"STAIR_TOWER", "PORCH", "SETTING"}
    assert check_concept(plan, c, 1).outcome == "APPROVED"
    model = build_model(plan, approve(c), "M-1")
    report = check_model(plan, c, GlbProbe(write_glb(model)), "M-1", 1)
    assert report.outcome == "APPROVED", codes(report)
    assert {e.element_id for e in c.elements} <= {p.component_id for p in model.parts}


def test_tower_follows_the_drawn_stair(plan):
    c = proposal(plan)
    stair = to_shapely(plan.floors[0].stairs[0].boundary)
    flights = element(c, "STAIR-T-FLIGHTS")
    steps = [to_shapely(b.outline) for b in flights.blocks]
    assert max(p.difference(stair.envelope.buffer(1.5)).area for p in steps) < 0.01
    base, top = 0.45, 3.45
    tops = sorted({round(b.z_top, 4) for b in flights.blocks})
    rises = np.diff([base, *tops])
    assert tops[-1] == pytest.approx(top) and rises.max() < 0.19 and rises.max() - rises.min() < 0.001
    said = next(a for a in c.assumptions if a.assumption_id.startswith("A-TOWER"))
    assert said.critical and f"{len(rises)} risers" in said.statement and "structural review" in said.statement
    drawn = {w.wall_id for w in plan.floors[0].walls if w.wall_type is WallType.UNKNOWN}
    assert plan.floors[0].stairs[0].stair_id in said.element_ids and drawn <= set(said.element_ids)
    assert not any(a.assumption_id.startswith("A-OUTSIDE") for a in c.assumptions)


def test_people_can_walk_from_the_entrance_to_the_terrace(plan):
    """Every way through is really open in the finished model: head height, width and no parapet across it."""
    c = approve(proposal(plan))
    model = {p.component_id: p for p in build_model(plan, c, "M-1").parts}
    probe = GlbProbe(write_glb(build_model(plan, c, "M-1")))
    frame = Frame(270)
    u0, v0, u1, v1 = frame.bounds(to_shapely(plan.floors[0].stairs[0].boundary))
    wall = model["STAIR_WALL-T-DOOR"].bounds()
    x = (wall[0][0] + wall[1][0]) / 2
    solid = [k for k in {p.component_type.value for p in model.values()} if k not in ("LIGHT", "GLAZING")]
    lower = Point(frame.xy(x, v1 - 0.45)).buffer(0.3)  # the lower flight, on the road side
    upper = Point(frame.xy(x, v0 + 0.45)).buffer(0.3)
    for z in (0.6, 1.5, 2.2):
        assert probe.section(z, solid).intersection(lower).area < 0.01, z
    for z in (3.6, 4.5, 5.3):
        assert probe.section(z, solid).intersection(upper).area < 0.01, z
    # between the terrace and the house roof there is no wall to climb over
    beside = Point(frame.xy(x + 0.6, frame.bounds(union_of(plan.floors[0].footprint))[3])).buffer(0.25)
    assert probe.section(3.9, solid).intersection(beside).area < 0.02
    guard = model["RAILING-P-GLASS"].bounds()
    assert guard[1][2] >= 3.45 + 1.0


def test_portico_stands_on_the_drawn_columns(plan):
    c = approve(proposal(plan))
    parts = {p.component_id: p for p in build_model(plan, c, "M-1").parts}
    soffit = min(b.z_bottom for b in element(c, "CLADDING-P-SOFFIT").blocks)
    outside = [p for i, p in parts.items() if i.startswith("COLUMN-") and p.bounds()[0][2] == pytest.approx(0, abs=1e-3)]
    assert len(outside) == 2
    for p in outside:
        assert p.bounds()[1][2] == pytest.approx(soffit, abs=1e-3) and p.material_id == "M-DARK"
    steps = parts["STEPS-P-STEPS"].bounds()
    assert steps[0][2] == pytest.approx(0) and steps[1][2] < 0.45
    door = next(o for o in plan.floors[0].openings if o.tag == "ED")
    assert not [k for k in c.components if k.host_opening_id == door.opening_id]  # no second canopy, no second steps


def test_house_itself_is_the_same_with_and_without_them(plan):
    bare = build_model(plan, approve(proposal(plan, stair_tower=False, setting=False)), "M-1")
    full = build_model(plan, approve(proposal(plan)), "M-1")
    kinds = ("WALL", "SLAB", "ROOF", "PLINTH", "WINDOW", "DOOR")
    a, b = ({r.component_id: r.geometry_hash for r in m.manifest.components if r.component_type in kinds} for m in (bare, full))
    assert a == b and len(a) > 20


def test_switched_off_or_not_fitting(plan):
    c = proposal(plan, stair_tower=False, setting=False)
    assert groups(c) == {"PORCH"} and not any(e.component_type in ("RAILING", "SCREEN") for e in c.elements)
    assert "terrace" not in next(a.statement for a in c.assumptions if a.assumption_id.startswith("A-PORCH"))
    assert groups(proposal(plan, DesignStyle.CONTEMPORARY, roof_type=RoofType.GABLE)) == {"SETTING"}
    for style in (DesignStyle.TROPICAL, DesignStyle.TRADITIONAL):
        assert groups(proposal(plan, style)) == {"SETTING"}


def test_no_tower_where_a_window_would_open_into_it(plan):
    u = plan.model_copy(deep=True)
    stair = to_shapely(u.floors[0].stairs[0].boundary)
    f = next(f for f in u.facades if f.side == "FRONT" and f.path[0][1] == pytest.approx(stair.bounds[3], abs=0.01))
    o = next(o for o in u.floors[0].openings if o.tag == "KW1")
    o.center, o.width = (stair.centroid.x, f.path[0][1]), 1.0
    f.opening_ids.append(o.opening_id)
    c = proposal(u)
    assert "STAIR_TOWER" not in groups(c) and any(a.assumption_id.startswith("A-OUTSIDE") for a in c.assumptions)


def test_a_stair_to_an_upper_storey_gets_no_tower(plan):
    u = plan.model_copy(deep=True)
    above = u.floors[0].model_copy(deep=True)
    above.floor_id, above.level_index, above.stairs, above.columns = "F-1", 1, [], []
    u.floors.append(above)
    level = u.vertical.levels[0].model_copy(deep=True)
    level.floor_id, level.elevation.value = "F-1", 3.45
    u.vertical.levels.append(level)
    c = proposal(u)
    assert "STAIR_TOWER" not in groups(c) and "PORCH" not in groups(c)


def test_setting_is_apart_from_the_building(plan):
    c = approve(proposal(plan))
    model = build_model(plan, c, "M-1")
    site = [r for r in model.manifest.components if r.floor_id is None]
    assert {r.component_type.value for r in site} >= {"BOUNDARY_WALL", "GATE", "PAVING", "LAWN", "KERB", "ROAD", "PIER", "LIGHT"}
    house = union_of(plan.floors[0].footprint)
    for e in c.elements:
        if e.group == "SETTING":
            assert all(to_shapely(b.outline).intersection(house).area < 1e-3 for b in e.blocks)
    said = next(a for a in c.assumptions if a.assumption_id == "A-SETTING")
    assert said.critical and "not on the plan" in said.statement
    ifc = ifcopenshell.file.from_string(write_ifc(model, plan).decode())
    held = {r.RelatingStructure.is_a(): len(r.RelatedElements) for r in ifc.by_type("IfcRelContainedInSpatialStructure")}
    assert held["IfcSite"] == len(site) and sum(held.values()) == len(model.parts)
    assert write_skp(model)[:2]


def test_courtyard_is_not_paved():
    u = building("courtyard")
    c = proposal(u)
    assert groups(c) == {"SETTING"} and check_concept(u, c, 1).outcome == "APPROVED"


@pytest.mark.parametrize("name", ["l_shaped", "u_shaped", "split_level", "narrow_urban", "curved"])
def test_setting_stays_clear_of_any_shape(name):
    u = building(name)
    c = proposal(u)
    assert check_concept(u, c, 1).outcome == "APPROVED"


# -- designs that must be refused --------------------------------------------------
def _shift(block: Block, dx=0.0, dy=0.0, dz=0.0) -> None:
    block.outline.exterior = [(x + dx, y + dy) for x, y in block.outline.exterior]
    block.outline.holes = [[(x + dx, y + dy) for x, y in h] for h in block.outline.holes]
    block.z_bottom, block.z_top = block.z_bottom + dz, block.z_top + dz


def _into_house(u, c):
    _shift(element(c, "STAIR_WALL-T-FRONT").blocks[0], dy=2.5)


def _too_high(u, c):
    element(c, "STAIR_WALL-T-FRONT").blocks[0].z_top += 3.0


def _too_wide(u, c):
    e = element(c, "STAIR_WALL-T-FRONT")
    e.blocks[0].outline = from_shapely(to_shapely(e.blocks[0].outline).buffer(1.6, join_style="mitre").difference(
        union_of(u.floors[0].footprint).buffer(0.1)).envelope.difference(union_of(u.floors[0].footprint).buffer(0.1)))  # fmt: skip


def _no_reason(u, c):
    element(c, "STAIR_WALL-T-FRONT").source_ids = []


def _invented_source(u, c):
    element(c, "PORCH_ROOF-P-ROOF").source_ids.append("C-NOT-THERE")


def _unlisted(u, c):
    c.assumptions = [a for a in c.assumptions if not a.assumption_id.startswith("A-PORCH")]


def _played_down(u, c):
    next(a for a in c.assumptions if a.assumption_id.startswith("A-TOWER")).critical = False


def _marked_confirmed(u, c):
    element(c, "STAIR-T-FLIGHTS").origin_type = OriginType.CONFIRMED


def _in_front_of_the_window(u, c):
    o = next(o for o in u.floors[0].openings if o.tag == "W4")
    e = element(c, "PIER-P-PIER")
    x, y = o.center
    e.blocks[0].outline = from_shapely(Point(x, y - 0.4).buffer(0.2, cap_style="square"))


def _tall_boundary(u, c):
    element(c, "BOUNDARY_WALL-S-PLOT").blocks[0].z_top = 4.0


def _no_material(u, c):
    element(c, "PIER-P-PIER").material_id = "M-NOWHERE"


def _twice(u, c):
    c.elements.append(element(c, "PIER-P-PIER").model_copy(deep=True))


@pytest.mark.parametrize(
    ("spoil", "code"),
    [
        (_into_house, "ELEMENT_IN_BUILDING"), (_too_high, "FLOOR_INVENTED"), (_too_wide, "ELEMENT_TOO_LARGE"),
        (_no_reason, "ELEMENT_WITHOUT_REASON"), (_invented_source, "SOURCE_MISSING"), (_unlisted, "ASSUMPTION_HIDDEN"),
        (_played_down, "ASSUMPTION_HIDDEN"), (_marked_confirmed, "ORIGIN_WRONG"),
        (_in_front_of_the_window, "OPENING_COVERED"), (_tall_boundary, "SETTING_TOO_TALL"),
        (_no_material, "MATERIAL_UNKNOWN"), (_twice, "DUPLICATE_ID"),
    ],
)  # fmt: skip
def test_spoilt_designs_are_refused(plan, spoil, code):
    c = proposal(plan).model_copy(deep=True)
    spoil(plan, c)
    report = check_concept(plan, c, 1)
    assert report.outcome != "APPROVED" and code in codes(report)


@pytest.mark.parametrize(
    ("spoil", "code"),
    [
        (lambda parts: parts.pop(next(i for i, p in enumerate(parts) if p.component_id == "PIER-P-PIER")), "ELEMENT_MISSING"),
        (lambda parts: _move(parts, "STAIR_WALL-T-BACK", (0, 0, 0.5)), "ELEMENT_WRONG_HEIGHT"),
        (lambda parts: _move(parts, "GATE-S-LEFT", (-9, 0, 0)), "ELEMENT_MOVED"),
        (lambda parts: _rename(parts, "GATE-S-LEFT"), "ELEMENT_UNPLANNED"),
    ],
)
def test_models_that_differ_from_the_design_are_refused(plan, spoil, code):
    c = approve(proposal(plan))
    model = build_model(plan, c, "M-1")
    pairs = list(zip(model.parts, model.manifest.components, strict=True))
    spoil(model.parts)
    kept = {id(p): r for p, r in pairs}
    model.manifest.components = [kept[id(p)] for p in model.parts]
    for p, r in zip(model.parts, model.manifest.components, strict=True):
        r.component_id = p.component_id
    report = check_model(plan, c, GlbProbe(write_glb(model)), "M-1", 1)
    assert report.outcome != "APPROVED" and code in codes(report)


def _move(parts, cid, by) -> None:
    p = next(p for p in parts if p.component_id == cid)
    p.mesh.vertices = p.mesh.vertices + np.array(by)


def _rename(parts, cid) -> None:
    next(p for p in parts if p.component_id == cid).component_id = "GATE-S-EXTRA"


# -- which side is the front ------------------------------------------------------------
def _without_front(u):
    u = u.model_copy(deep=True)
    u.orientation = OrientationRecord()
    for f in u.facades:
        f.side = None
    u.reasoning = reason(u)
    return u


@pytest.mark.parametrize("angle", [0, 90, 215])
def test_front_is_suggested_where_portico_door_and_stair_are(plan, angle):
    u = _without_front(_turn(plan.model_copy(deep=True), angle))
    hint = likely_front(u)
    assert hint.reasons == ["free-standing columns", "the entrance door", "an outside stair"]
    assert u.facade(hint.facade_id).outward_angle == pytest.approx((270 + angle) % 360, abs=0.1)
    assert any(u.openings()[i].tag == "ED" for i in u.facade(hint.facade_id).opening_ids)


def test_no_front_is_suggested_without_a_reason(plan):
    u = _without_front(plan)
    u.floors[0].columns, u.floors[0].stairs, u.reasoning.main_entrance_id = [], [], None
    assert likely_front(u) is None
    u.floors[0].stairs = plan.floors[0].stairs  # a stair alone may just as well be at the back
    assert likely_front(u) is None


# -- other plans -------------------------------------------------------------------
@pytest.mark.parametrize("angle", [90, 200])
def test_turned_plans_give_the_same_tower(plan, angle):
    """The tower is found from the road, so the direction of the sheet does not matter."""
    u = plan.model_copy(deep=True)
    turned = _turn(u, angle)
    a, b = proposal(plan), proposal(turned)
    assert [e.element_id for e in a.elements] == [e.element_id for e in b.elements]
    assert [round(e.span[1], 3) for e in a.elements] == [round(e.span[1], 3) for e in b.elements]
    assert check_concept(turned, b, 1).outcome == "APPROVED"


def _turn(u, angle):
    """Turn a whole reviewed plan about the origin."""
    t = math.radians(angle)

    def spin(p):
        return (p[0] * math.cos(t) - p[1] * math.sin(t), p[0] * math.sin(t) + p[1] * math.cos(t))

    def poly(q):
        return from_shapely(rotate(to_shapely(q), angle, origin=(0, 0)))

    for f in u.floors:
        f.footprint = [poly(p) for p in f.footprint]
        for w in f.walls:
            w.start_point, w.end_point = spin(w.start_point), spin(w.end_point)
        for o in f.openings:
            o.center = spin(o.center)
        for s in [*f.stairs, *f.columns]:
            s.boundary = poly(s.boundary)
    for f in u.facades:
        f.path = [spin(p) for p in f.path]
        f.outward_angle = (f.outward_angle + angle) % 360
    u.orientation.front_direction = (u.orientation.front_direction + angle) % 360
    if u.orientation.north_angle is not None:
        u.orientation.north_angle = (u.orientation.north_angle + angle) % 360
    return u


def test_file_holds_lamps_and_photo_textures(plan):
    c = approve(proposal(plan))
    scene = trimesh.load_scene(io.BytesIO(write_glb(build_model(plan, c, "M-1"))), file_type="glb", process=False)
    mats = {g.visual.material.name: g.visual.material for g in scene.geometry.values()}
    assert mats["M-LAMP"].emissiveFactor is not None and max(mats["M-LAMP"].emissiveFactor) > 0.3
    assert mats["M-DARK"].metallicRoughnessTexture is not None
    want = np.array([int(STYLES[DesignStyle.CONTEMPORARY].dark.base_color[i : i + 2], 16) for i in (1, 3, 5)])
    seen = np.asarray(mats["M-DARK"].baseColorTexture.convert("RGB")).reshape(-1, 3).mean(axis=0)
    assert np.abs(seen - want).max() < 14  # the photograph is tinted to the colour in the design


# -- changing them afterwards --------------------------------------------------------
def revised(u, text, start=None):
    c = start or approve(proposal(u))
    plan = order(parse(text, c, u))
    assert plan.changes and not plan.not_understood and not plan.refused, plan
    said = [describe(x, u, c) for x in plan.changes]
    new = approve(apply(u, c, plan, "C-2"))
    assert check_concept(u, new, 1).outcome == "APPROVED", text
    a, b = build_model(u, c, "M-1"), build_model(u, new, "M-2")
    assert check_model(u, new, GlbProbe(write_glb(b)), "M-2", 1).outcome == "APPROVED", text
    impact = impact_analyser.analyse(c, new, a.manifest, b.manifest)
    assert not impact.unexpected, impact.unexpected
    return c, new, impact, said


@pytest.mark.parametrize(
    ("text", "said", "gone", "stay"),
    [
        ("remove the gate", "Remove the gate.", {"GATE-S-LEFT"}, {"BOUNDARY_WALL-S-FRONT"}),
        ("take away the compound wall", "Remove the boundary wall.", {"GATE-S-LEFT", "PIER-S-PIERS"}, {"ROAD-S-ROAD"}),
        ("no more surroundings", "Remove the surroundings.", {"ROAD-S-ROAD", "GATE-S-LEFT"}, {"PORCH_ROOF-P-ROOF"}),
        ("remove the stair tower", "Remove the stair tower.", {"STAIR-T-FLIGHTS", "RAILING-P-GLASS"}, {"PORCH_ROOF-P-ROOF"}),
        ("remove the screens", "Remove 1 screens.", {"SCREEN-P-SCREEN"}, {"PORCH_ROOF-P-ROOF"}),
        ("remove the lights", "Remove 6 lights.", {"LIGHT-T-DOWN", "LIGHT-S-WALL"}, {"PORCH_ROOF-P-ROOF"}),
    ],
)
def test_parts_in_front_can_be_removed(plan, text, said, gone, stay):
    c, new, impact, lines = revised(plan, text)
    assert lines == [said]
    ids = {e.element_id for e in new.elements}
    assert not gone & ids and stay <= ids and gone <= set(impact.removed)
    if "tower" in text:
        assert any(a.assumption_id.startswith("A-OUTSIDE") for a in new.assumptions)
        assert not any(r.open_to for r in new.roofs)
        back, again, _, _ = revised(plan, "add the stair tower", new)
        assert {e.element_id for e in again.elements} == {e.element_id for e in c.elements}
        assert {k.component_id for k in again.components} == {k.component_id for k in c.components}
    if "surroundings" in text:
        assert not any(a.assumption_id == "A-SETTING" for a in new.assumptions)
        _, again, _, _ = revised(plan, "add a compound wall", new)
        assert groups(again) == groups(c)
        assert groups(revised(plan, "make it more minimalist", new)[1]) == {"STAIR_TOWER", "PORCH"}


@pytest.mark.parametrize(
    ("text", "kinds"),
    [("make the stair tower exposed brick", {"STAIR_WALL"}), ("paint the portico white", {"PORCH_ROOF", "PARAPET", "COPING"}),
     ("paint the gate dark green", {"GATE"}), ("make the boundary wall brick", {"BOUNDARY_WALL", "PIER"})],
)  # fmt: skip
def test_parts_in_front_can_be_given_a_finish(plan, text, kinds):
    _, new, impact, _ = revised(plan, text)
    kind = {e.element_id: e.component_type.value for e in new.elements}
    assert impact.changed and {kind[i] for i in impact.changed} == kinds


@pytest.mark.parametrize("text", ["remove the portico", "make the roof a gable roof", "add the stair tower"])
def test_changes_that_do_not_fit_say_why(plan, text):
    c = approve(proposal(plan))
    with pytest.raises(CannotApply) as e:
        apply(plan, c, order(parse(text, c, plan)), "C-2")
    assert len(str(e.value)) > 30


def test_the_drawn_stair_itself_stays(plan):
    c = proposal(plan)
    assert parse("remove the stair", c, plan).refused and parse("move the stair to the left", c, plan).refused
    assert not parse("paint the walls light grey", c, plan).not_understood

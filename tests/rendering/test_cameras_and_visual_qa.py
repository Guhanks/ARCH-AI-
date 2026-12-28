"""Cameras keep the whole building in frame, and the visual check spots bad pictures."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image
from shapely.geometry import box

from architecture_engine.massing import cover_rectangles
from geometry_engine.interchange.glb import write_glb
from geometry_engine.kernel import build_model
from geometry_engine.kernel.solids import prism
from rendering_engine.cameras import WIDEST, bearing, camera, frame_size
from rendering_engine.presets import LIGHTING, place_sun
from rendering_engine.surroundings import Axes, planting
from shared.contracts.export import ALL_VIEWS
from shared.plan_geometry import polygons, union_of
from tests.benchmarks.shapes import ALL
from tests.helpers import approved_concept, building
from validation_engine.visual import _project, _triangles, check, silhouette


def _model(name, style="CONTEMPORARY"):
    u = building(name)
    return build_model(u, approved_concept(u, style), "M-1")


def _camera(m, view, front=270.0, size=(960, 540)):
    return camera(view, m.manifest.bounds_min, m.manifest.bounds_max, front, *size)


@pytest.mark.parametrize("name", [f().name for f in ALL])
def test_building_is_framed_in_every_view(name):
    m = _model(name)
    lo, hi = m.manifest.bounds_min, m.manifest.bounds_max
    corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    for front in (270.0, 0.0, 33.0):
        for view in ALL_VIEWS:
            c = _camera(m, view, front)
            points = [c.project(p) for p in corners]
            assert all(p is not None and 0 < p[0] < 960 and 0 < p[1] < 540 for p in points), (view, front)


def test_left_view_is_the_viewers_left():
    """Front faces south (270). Someone looking north has west, -X, on their left."""
    c = _camera(_model("l_shaped"), "left")
    assert c.position[0] < 0 and c.forward[0] == pytest.approx(1)


def test_visual_check_projects_like_the_camera():
    m = _model("t_shaped")
    for view in ALL_VIEWS:
        c = _camera(m, view)
        ours, _ = _project(np.array([m.manifest.bounds_max]), c.to_dict())
        assert ours[0] == pytest.approx(c.project(m.manifest.bounds_max), abs=1e-6)


def _png(a: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, "PNG")
    return buf.getvalue()


def _fake(glb: bytes, cam, shade=170):
    """A stand-in render: shaded building on grey."""
    size = (cam.width, cam.height)
    inside = silhouette(_triangles(glb), cam.to_dict(), size)
    picture = np.full((*inside.shape, 3), 120, np.uint8)
    ramp = np.linspace(-50, 50, size[0]).astype(int)[None, :, None]
    picture[inside] = np.clip(shade + np.broadcast_to(ramp, (*inside.shape, 3))[inside], 0, 255)
    mask = np.zeros((*inside.shape, 4), np.uint8)
    mask[inside, 3] = 255
    return picture, mask


@pytest.fixture(scope="module")
def shot():
    m = _model("l_shaped")
    glb = write_glb(m)
    cam = _camera(m, "perspective_front")
    return glb, cam, *_fake(glb, cam)


def _check(glb, cam, picture, mask):
    v = "perspective_front"
    return check(glb, [{"view": v, "camera": cam.to_dict()}], {v: _png(picture)}, {v: _png(mask)})


def _codes(report):
    return {f.code for f in report.findings}


def test_good_picture_passes(shot):
    assert _check(*shot).passed


def test_picture_of_another_building_fails(shot):
    _, cam, picture, mask = shot
    assert "WRONG_MODEL" in _codes(_check(write_glb(_model("t_shaped")), cam, picture, mask))


def test_picture_of_another_revision_fails(shot):
    _, cam, picture, mask = shot
    assert "WRONG_MODEL" in _codes(_check(write_glb(_model("l_shaped", "TRADITIONAL")), cam, picture, mask))


def test_clipped_dark_and_untextured_pictures_fail(shot):
    glb, cam, picture, mask = shot
    side = mask.copy()
    side[200:300, 0, 3] = 255
    assert "CLIPPED" in _codes(_check(glb, cam, picture, side))
    assert "EXPOSURE" in _codes(_check(glb, cam, (picture * 0.05).astype(np.uint8), mask))
    assert "BLANK" in _codes(_check(glb, cam, np.full_like(picture, 128), mask))
    pink = picture.copy()
    pink[300:330, 400:460] = (255, 0, 255)
    assert "MISSING_TEXTURE" in _codes(_check(glb, cam, pink, mask))


def test_missing_and_damaged_files_fail(shot):
    glb, cam, picture, mask = shot
    v = [{"view": "front", "camera": cam.to_dict()}]
    assert _codes(check(glb, v, {}, {})) == {"RENDER_MISSING"}
    assert _codes(check(glb, v, {"front": b"nope"}, {"front": _png(mask)})) == {"RENDER_UNREADABLE"}


def test_sun_is_real_only_when_place_and_north_are_known():
    day = LIGHTING["DAY"]
    assert place_sun(270, day, None, 12.9).basis == "PRESENTATION"
    assert place_sun(270, day, 90, None).basis == "PRESENTATION"
    sun = place_sun(270, day, 90, 45.0)
    assert sun.basis == "SOLAR"
    assert 180 < sun.plan_angle < 360  # southern sky for a northern latitude
    assert sun.altitude < 46  # never higher than noon at the equinox


# -- the view from the street --------------------------------------------------------
def test_street_view_stands_on_the_road_at_eye_level():
    m = _model("l_shaped")
    w, h = frame_size("street", 1600, 900)
    assert (w, h) == (1600, 1200) and frame_size("front", 1600, 900) == (1600, 900)
    lo, hi = m.manifest.bounds_min, m.manifest.bounds_max
    for lean in (-1, 1):
        c = camera("street", lo, hi, 270.0, w, h, lean)
        assert c.forward == pytest.approx((0, 1, 0)) and not c.orthographic
        assert 1.2 < c.position[2] < 2.2 and c.position[1] < lo[1] - 6
        foot, top = c.project(((lo[0] + hi[0]) / 2, lo[1], 0.0)), c.project((lo[0], lo[1], hi[2]))
        assert foot[1] < 0.95 * c.height and top[1] > 0.03 * c.height  # road below the house, sky above it


@pytest.mark.parametrize("wide,high", [(4.8, 4.5), (8.4, 6.6), (13.1, 4.5), (13.1, 7.5), (16.1, 7.5), (40.7, 4.5)])
def test_street_view_is_filled_by_the_house_not_by_empty_ground(wide, high):
    c = camera("street", (0, 0, 0), (wide, 10, high), 270.0, *frame_size("street", 1600, 900))
    (left, top), (right, foot) = c.project((0, 0, high)), c.project((wide, 0, 0))
    assert 0 < left < right < c.width and 0 < top < foot < c.height <= 1200
    assert right - left > 0.55 * c.width or foot - top > 0.55 * c.height
    lowest = c.height == round(c.width / WIDEST)  # a very long house leaves room, which goes to the sky
    assert foot > 0.7 * c.height and (top < 0.5 * c.height or lowest)
    under = c.project((wide / 2, -10.0, 0.0))  # the road ends 11 m in front of the house
    assert under is None or under[1] >= c.height


def test_every_wing_closes_its_own_gable():
    """Two parallel wings of different size: the end of the higher one stands free above the lower roof."""
    u = building("t_shaped")
    model = build_model(u, approved_concept(u, "TRADITIONAL"), "M-1")
    roof = next(r for r in approved_concept(u, "TRADITIONAL").roofs if r.roof_type.value == "GABLE")
    wings = [r for p in polygons(union_of(roof.outline)) for r in cover_rectangles(p)]
    assert len(wings) > 1
    wall = next(p for p in model.parts if p.component_id == f"PARAPET-{roof.roof_id}").solid
    top = roof.base_elevation + roof.thickness
    for w in wings:
        x0, y0, x1, y1 = w.bounds
        along_x = x1 - x0 >= y1 - y0
        for end in ((x0, x1) if along_x else (y0, y1)):
            inside = end + (0.1 if end in (x0, y0) else -0.1)
            x, y = (inside, (y0 + y1) / 2) if along_x else ((x0 + x1) / 2, inside)
            probe = prism(box(x - 0.05, y - 0.05, x + 0.05, y + 0.05), top + 0.1, top + 0.4)
            assert (wall ^ probe).volume() == pytest.approx(probe.volume(), rel=1e-3), (w.bounds, end)


def test_corner_views_look_from_the_entrance_side():
    assert bearing("perspective_front", -1) == -bearing("perspective_front", 1) != 0
    assert bearing("left", 1) == bearing("left", -1)


def test_size_is_that_of_the_house_alone():
    u = building("l_shaped")
    with_street, bare = approved_concept(u, "CONTEMPORARY"), approved_concept(u, "CONTEMPORARY")
    bare.elements = []
    a, b = build_model(u, with_street, "M-1").manifest, build_model(u, bare, "M-1").manifest
    assert len(a.components) > len(b.components) and (a.bounds_min, a.bounds_max) == (b.bounds_min, b.bounds_max)


def test_street_is_no_part_of_the_image_check():
    u = building("l_shaped")
    with_street, bare = approved_concept(u, "CONTEMPORARY"), approved_concept(u, "CONTEMPORARY")
    bare.elements = []
    a, b = (_triangles(write_glb(build_model(u, c, "M-1"))) for c in (with_street, bare))
    assert a.shape == b.shape


# -- plants ----------------------------------------------------------------------------
HOUSE = (0.0, -10.0, 9.0, 0.0)
SETTING = {
    "PAVING-S-YARD": (-1.5, -11.0, 10.5, 3.0), "LAWN-S-YARD": (0.0, 1.0, 4.0, 3.0),
    "LAWN-S-VERGE": (-8.0, 3.2, 17.0, 4.6), "PAVING-S-MOUTH": (5.0, 3.2, 8.5, 4.6),
}  # fmt: skip


@pytest.mark.parametrize("right", [True, False])
@pytest.mark.parametrize("setting", [SETTING, {}])
def test_plants_keep_clear_of_the_house_and_the_drive(right, setting):
    plants = planting(HOUSE, setting, right)
    assert plants == planting(HOUSE, setting, right)  # the same picture every time
    assert {"tree", "bush", "palm"} <= {p.kind for p in plants}
    for p in plants:
        assert not (HOUSE[0] < p.u < HOUSE[2] and HOUSE[1] < p.v < HOUSE[3]), p
        if setting and p.v < 5:
            assert not (5.2 < p.u < 8.3 and p.v > 0), p


def test_road_coordinates_turn_with_the_front():
    for front in (270.0, 0.0, 33.0, 180.0):
        a = Axes(front)
        x, y = a.xy(*a.uv(3.0, -2.0))
        assert (x, y) == pytest.approx((3.0, -2.0))
    assert Axes(270.0).uv(3.0, -2.0) == pytest.approx((3.0, 2.0))  # the road is south: right is east


def test_evening_is_staged_and_day_follows_the_sun():
    assert place_sun(270, LIGHTING["EVENING"], 90, 45.0).basis == "PRESENTATION"
    assert LIGHTING["EVENING"].lamps and not LIGHTING["DAY"].lamps

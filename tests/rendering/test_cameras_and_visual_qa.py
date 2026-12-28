"""Cameras keep the whole building in frame, and the visual check spots bad pictures."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from geometry_engine.interchange.glb import write_glb
from geometry_engine.kernel import build_model
from rendering_engine.cameras import camera
from rendering_engine.presets import LIGHTING, place_sun
from shared.contracts.export import ALL_VIEWS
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

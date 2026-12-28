"""Scans: a basic path that refuses poor images and always demands review."""

from __future__ import annotations

import cv2
import numpy as np
import pytest
from shapely.affinity import translate

from adaptability_engine import check_concept
from drawing_engine.analysis import analyse
from drawing_engine.ingestion import render_page
from drawing_engine.ingestion.raster import PoorScan, read_image
from drawing_engine.reconstruction.building import ReconstructionBlocked, reconstruct
from drawing_engine.reconstruction.scale import from_user
from shared.contracts import Issue
from shared.enums import GateOutcome, OpeningType, ScaleStatus
from shared.plan_geometry import union_of
from tests.benchmarks.draw import draw, to_pdf, true_footprint
from tests.benchmarks.shapes import by_name
from tests.helpers import approved_concept, building

METRES_PER_PIXEL = 100 * 0.0254 / 200  # 1:100 sheet at 200 dpi


def page(name: str) -> np.ndarray:
    png = render_page(to_pdf(draw(by_name(name))), 0, 200)
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)


def encode(img) -> bytes:
    return cv2.imencode(".png", img)[1].tobytes()


@pytest.fixture(scope="module")
def l_shape():
    return page("l_shaped")


@pytest.mark.parametrize("turn", [0.0, 1.5])
def test_clean_scan_gives_the_right_outline(l_shape, turn):
    h, w = l_shape.shape
    m = cv2.getRotationMatrix2D((w / 2, h / 2), turn, 0.95)
    prims, quality = read_image(encode(cv2.warpAffine(l_shape, m, (w, h), borderValue=255)))
    assert quality.skew == pytest.approx(-turn, abs=0.15)
    analysis = analyse("D-1", prims)
    assert analysis.scale.status is ScaleStatus.UNKNOWN  # never guessed from a picture
    with pytest.raises(ReconstructionBlocked):
        reconstruct("P", "scan", analysis, prims, {})
    analysis.scale = from_user(METRES_PER_PIXEL / 0.95)
    for v in analysis.views:
        if v.drawing_type == "FLOOR_PLAN":
            v.floor_index = 0
    uabm = reconstruct("P", "scan", analysis, prims, {})
    got, want = union_of(uabm.floors[0].footprint), true_footprint(by_name("l_shaped").floors[0])
    got = translate(got, want.bounds[0] - got.bounds[0], want.bounds[1] - got.bounds[1])
    assert got.intersection(want).area / got.union(want).area > 0.985
    codes = {i.code for i in uabm.issues if i.needs_user}
    assert "SCAN_NOT_REVIEWED" in codes
    # Every gap is reported, including windows drawn as thin lines, but none is given a type.
    assert len(uabm.openings()) == len(building("l_shaped").openings())
    assert all(o.opening_type is OpeningType.OPENING for o in uabm.openings().values())


def test_unreviewed_scan_cannot_pass_aacs():
    u = building("l_shaped")
    c = approved_concept(u)
    u.issues.append(Issue(code="SCAN_NOT_REVIEWED", severity="ERROR", message="x", needs_user=True))
    assert check_concept(u, c, 1).outcome is GateOutcome.INSUFFICIENT_INFORMATION


def test_poor_scans_are_refused(l_shape):
    blurred = cv2.GaussianBlur(l_shape, (0, 0), 4)
    tiny = cv2.resize(l_shape, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    faint = (232 + l_shape // 12).astype(np.uint8)
    for picture, word in ((blurred, "blurry"), (tiny, "pixels"), (faint, "faint")):
        with pytest.raises(PoorScan, match=word):
            read_image(encode(picture))


def test_blank_page_is_refused():
    with pytest.raises(PoorScan):
        read_image(encode(np.full((1500, 1500), 255, np.uint8)))


def test_a_plan_with_wings_is_not_split_into_several_views():
    analysis = analyse("D-1", read_image(encode(page("u_shaped")))[0])
    assert [v.drawing_type for v in analysis.views] == ["FLOOR_PLAN"]
    assert "SCAN_NEEDS_REVIEW" in {i.code for i in analysis.issues}

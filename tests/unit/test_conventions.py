"""Coordinate, angle and provenance conventions are defined once and checked here."""

import math

import pytest

from architecture_engine.orientation import bearing, compass_label, side_of
from drawing_engine.detection.text_rules import (
    classify_title,
    mark,
    parse_length,
    parse_plot_scale,
    parse_schedule_row,
    room_type,
)
from drawing_engine.ingestion.file_classifier import UnsupportedFile, classify
from shared.contracts import Quantity
from shared.enums import ApprovalStatus, DrawingType, FacadeSide, OriginType
from shared.geometry_types import ArcGeometry, Transform2D


def test_transform_round_trip():
    t = Transform2D(scale=0.001, origin=(125_000, 78_000), source_unit="millimetre")
    assert t.apply((126_000, 80_000)) == pytest.approx((1.0, 2.0))
    assert t.inverse(t.apply((131_234.5, 79_999.0))) == pytest.approx((131_234.5, 79_999.0))


def test_compass_is_clockwise_and_plan_angles_are_not():
    assert bearing(0, 90) == 90  # +X is east when north is +Y
    assert compass_label(270, 90) == "S"
    assert compass_label(90, 45) == "NW"


def test_left_and_right_are_as_seen_from_the_front():
    # Front faces south (270). A viewer looks north, so west is on their left.
    assert side_of(270, 270) is FacadeSide.FRONT
    assert side_of(180, 270) is FacadeSide.LEFT
    assert side_of(0, 270) is FacadeSide.RIGHT
    assert side_of(90, 270) is FacadeSide.REAR


def test_arc_tessellation_stays_close_to_the_curve():
    arc = ArcGeometry(center=(0, 0), radius=4, start_angle=-90, end_angle=90)
    pts = arc.points()
    for a, b in zip(pts, pts[1:], strict=False):
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        assert 4 - math.hypot(*mid) <= 0.0021


def test_unknown_or_unapproved_quantities_cannot_drive_geometry():
    assert not Quantity().usable
    proposed = Quantity.proposed(3.0, "suggestion")
    assert proposed.origin_type is OriginType.PROPOSED and not proposed.usable
    proposed.approval_status = ApprovalStatus.APPROVED
    assert proposed.usable
    assert Quantity.confirmed(3.0, "user").usable


@pytest.mark.parametrize(
    ("text", "metres"),
    [("3500", 3.5), ("12'-6\"", 3.81), ("12' 6 1/2\"", 3.8227), ("3.50", 3.5), ("450 mm", 0.45), ("9\"", 0.2286),
     ("BED ROOM", None), ("W1", None)],
)  # fmt: skip
def test_dimension_text(text, metres):
    found = parse_length(text)
    assert (found is None) if metres is None else found[0] == pytest.approx(metres, abs=1e-4)


def test_titles_marks_rooms_and_schedules():
    assert classify_title("GROUND FLOOR PLAN") == (DrawingType.FLOOR_PLAN, 0)
    assert classify_title("First Floor Plan (1:100)") == (DrawingType.FLOOR_PLAN, 1)
    assert classify_title("SITE PLAN") == (DrawingType.SITE_PLAN, None)
    assert classify_title("SECTION A-A") == (DrawingType.SECTION, None)
    assert classify_title("LIVING") is None
    assert mark("W-12a") == "W12A" and mark("WC") is None
    assert room_type("M.BED ROOM") == "BEDROOM" and room_type("TOI") == "BATHROOM"
    assert parse_schedule_row("W1 1500 X 1200 SILL 900") == ("W1", 1.5, 1.2, 0.9)
    assert parse_schedule_row("W3 600x600") == ("W3", 0.6, 0.6, None)  # unknown sill stays unknown
    assert parse_plot_scale("SCALE 1:100") == 100


def test_files_are_identified_by_content():
    assert classify(b"%PDF-1.7 ...", "x.dxf").kind == "PDF"
    with pytest.raises(UnsupportedFile, match="DXF"):
        classify(b"AC1032" + b"\0" * 40, "plan.dwg")
    with pytest.raises(UnsupportedFile):
        classify(b"hello", "plan.dxf")
    with pytest.raises(UnsupportedFile):
        classify(b"", "plan.dxf")

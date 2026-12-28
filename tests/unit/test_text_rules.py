"""Marks, sizes and room names as offices write them."""

import pytest

from drawing_engine.detection.text_rules import legend_mark, mark, mark_kind, parse_schedule_row, parse_size, room_type

FT = 0.3048


@pytest.mark.parametrize(("text", "want"), [
    ("D1", "D1"), ("w-2a", "W2A"), ("KW1", "KW1"), ("ED", "ED"), ("PD", "PD"), ("KV 2", "KV2"),
    ("DN", None), ("UP", None), ("N", None), ("KW", None), ("DW", None), ("GKC", None), ("ED - ENTRANCE DOOR", None),
])  # fmt: skip
def test_marks(text, want):
    assert mark(text) == want


def test_mark_kinds():
    assert [mark_kind(m) for m in ("D1", "ED", "KW1", "W2A", "V2", "KV1")] == ["D", "D", "W", "W", "V", "V"]


@pytest.mark.parametrize(("text", "want"), [
    ("1500X1200", (1.5, 1.2)), ("5' 0\" X 4' 0\"", (5 * FT, 4 * FT)), ("3'-6\" x 7'-0\"", (3.5 * FT, 7 * FT)),
    ("5' X 4' 6 1/2\"", (5 * FT, 4 * FT + 6.5 * 0.0254)), ("PASSAGE - 3' 6\" WIDE", None), ("SIZE", None),
])  # fmt: skip
def test_sizes(text, want):
    got = parse_size(text)
    assert got == (pytest.approx(want) if want else None)


def test_schedule_rows():
    assert parse_schedule_row("W1 1500 X 1200 SILL 900") == ("W1", 1.5, 1.2, 0.9)
    assert parse_schedule_row("ED 3' 6\" X 7' 0\"")[:2] == ("ED", pytest.approx(3.5 * FT))
    assert parse_schedule_row("ED 1000 X 2100") == ("ED", 1.0, 2.1, 0.0)
    assert parse_schedule_row("KW1 1200 X 900") == ("KW1", 1.2, 0.9, None)
    assert parse_schedule_row("BED 3000 X 4000") is None


def test_lines_of_a_joinery_list():
    assert legend_mark("ED - ENTRANCE DOOR") == "ED" and legend_mark("KW1 - GLASS WINDOW") == "KW1"
    assert legend_mark("O - OPEN") is None and legend_mark("PASSAGE - WIDE") is None


def test_title_block_words_are_not_rooms():
    assert room_type("DRAWING DETAILS") is None and room_type("DRAWING NO") is None
    assert room_type("DRAWING ROOM") == "LIVING" and room_type("DRAWING / DINING") == "LIVING"

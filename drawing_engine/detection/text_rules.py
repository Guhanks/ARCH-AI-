"""Interpret text found on drawings: titles, room names, marks, lengths, scales."""

from __future__ import annotations

import re

from shared.enums import DrawingType

_ORDINALS = {
    "BASEMENT": -1, "CELLAR": -1, "LOWER GROUND": -1, "GROUND": 0, "STILT": 0,
    "FIRST": 1, "1ST": 1, "SECOND": 2, "2ND": 2, "THIRD": 3, "3RD": 3,
    "FOURTH": 4, "4TH": 4, "FIFTH": 5, "5TH": 5, "SIXTH": 6, "6TH": 6,
    "SEVENTH": 7, "7TH": 7, "EIGHTH": 8, "8TH": 8, "NINTH": 9, "9TH": 9, "TENTH": 10, "10TH": 10,
}  # fmt: skip
_FLOOR_RX = re.compile(r"\b(" + "|".join(map(re.escape, _ORDINALS)) + r")\b(?:\s+(?:FLOOR|LEVEL))?")


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\n", " ")).strip()


def classify_title(text: str) -> tuple[DrawingType, int | None] | None:
    """Drawing type and floor index from a sheet title, or None if it is not a title."""
    t = clean(text).upper()
    if len(t) > 80:
        return None
    if re.search(r"\b(SITE|LAYOUT|LOCATION|KEY)\s+PLAN\b", t):
        return DrawingType.SITE_PLAN, None
    if re.search(r"\b(ROOF|TERRACE)\b.*\bPLAN\b", t):
        return DrawingType.ROOF_PLAN, None
    if re.search(r"\bELEVATION\b", t):
        return DrawingType.ELEVATION, None
    if re.search(r"\bSECTION(AL)?\b", t):
        return DrawingType.SECTION, None
    if re.search(r"\b(DOOR|WINDOW|OPENING)S?\b.*\bSCHEDULE\b|\bSCHEDULE\b.*\b(DOOR|WINDOW)", t):
        return DrawingType.SCHEDULE, None
    if re.search(r"\bPLAN\b", t):
        m = _FLOOR_RX.search(t)
        return DrawingType.FLOOR_PLAN, (_ORDINALS[m.group(1)] if m else None)
    return None


ROOM_TYPES: list[tuple[str, str]] = [
    ("BEDROOM", r"BED ?ROOM|\bBED\b|\bBR ?\d|MASTER|\bM\.? ?BED|GUEST"),
    ("LIVING", r"LIVING|DRAWING(?!S| *(?:DETAIL|NO\b|NUMBER|TITLE|SHEET|BY\b|DATE|SCALE))|LOUNGE|FAMILY|\bHALL\b|SITTING"),
    ("DINING", r"DINING|\bDIN\b"),
    ("KITCHEN", r"KITCHEN|\bKIT\b|PANTRY"),
    ("BATHROOM", r"BATH|TOILET|\bTOI\b|\bWC\b|W\.C|WASH ?ROOM|POWDER|LAVATORY|\bT ?& ?B\b"),
    ("UTILITY", r"UTILITY|LAUNDRY|\bWASH\b|STORE|STORAGE"),
    ("ENTRANCE", r"ENTRANCE|FOYER|LOBBY|PORCH|VERANDAH?|SIT ?OUT|PORTICO"),
    ("CIRCULATION", r"PASSAGE|CORRIDOR|STAIR|\bLIFT\b|LANDING"),
    ("BALCONY", r"BALCONY|TERRACE|DECK"),
    ("PARKING", r"PARKING|GARAGE|CAR ?PORCH"),
    ("OFFICE", r"OFFICE|STUDY|WORK|CABIN|MEETING|CONFERENCE|RECEPTION"),
    ("RETAIL", r"SHOP|RETAIL|SHOWROOM|STORE FRONT|COMMERCIAL"),
    ("PRAYER", r"POOJA|PUJA|PRAYER"),
]
VOID_RX = re.compile(
    r"COURT ?YARD|OPEN TO SKY|\bO\.?T\.?S\b|\bATRIUM\b|\bSHAFT\b|\bDUCT\b|\bVOID\b|DOUBLE HEIGHT|CUT ?OUT"
)
COVERED_VOID_RX = re.compile(r"ATRIUM|DOUBLE HEIGHT|\bDUCT\b")


def room_type(label: str) -> str | None:
    t = clean(label).upper()
    for name, rx in ROOM_TYPES:
        if re.search(rx, t):
            return name
    return None


#: D1, W2, V1 and the two-letter marks offices add to them: ED entrance door, PD pooja
#: door, KW1 kitchen window. Without a number only door marks are accepted.
MARK_RX = re.compile(
    r"^(?:(?P<kind>[DWV]|[EMPFSTBKG]D|[KBTFSCL]W|[KBT]V)[\s-]?(?P<num>\d{1,3})(?P<suffix>[A-Z]?)|(?P<bare>[EMPFSTBKG]D))$"
)

#: Places that are open on at least one side, so no walls are expected around them.
OPEN_AREA_RX = re.compile(
    r"PORTICO|\bPORCH|VERANDAH?|SIT ?OUT|PASSAGE|BALCONY|TERRACE|\bDECK\b|PARKING|CAR ?PORCH|DRIVE ?WAY|LAWN|GARDEN"
)


def mark(text: str) -> str | None:
    m = MARK_RX.match(clean(text).upper())
    if not m:
        return None
    return m["bare"] or f"{m['kind']}{m['num']}{m['suffix']}"


def mark_kind(tag: str) -> str:
    """D, W or V: what a mark stands for."""
    letters = re.match(r"[A-Z]+", tag)[0]
    return letters[-1]


_FEET_RX = re.compile(
    r"""^\s*(?:(?P<ft>\d+(?:\.\d+)?)\s*(?:'|ft))?\s*-?\s*
        (?:(?P<inch>\d+(?:\.\d+)?)?\s*(?:(?P<num>\d+)/(?P<den>\d+))?\s*(?:"|''|in))?\s*$""",
    re.VERBOSE | re.IGNORECASE,
)


def parse_length(label: str) -> tuple[float, str] | None:
    """Parse a dimension label to (metres, how). Bare integers are read as millimetres."""
    t = clean(label).replace("\u2032", "'").replace("\u2033", '"').replace("\u2019", "'")
    t = t.replace("\u201d", '"').replace(",", "")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(mm|cm|m)\.?$", t, re.IGNORECASE)
    if m:
        factor = {"mm": 0.001, "cm": 0.01, "m": 1.0}[m[2].lower()]
        return float(m[1]) * factor, m[2].lower()
    if "'" in t or '"' in t or re.search(r"\d\s*(ft|in)\b", t, re.IGNORECASE):
        m = _FEET_RX.match(t)
        if m and (m["ft"] or m["inch"] or m["num"]):
            inches = float(m["inch"] or 0)
            if m["num"]:
                inches += int(m["num"]) / int(m["den"])
            return float(m["ft"] or 0) * 0.3048 + inches * 0.0254, "feet-inches"
    if re.match(r"^\d+\.\d{1,3}$", t) and float(t) < 100:
        return float(t), "m (decimal)"
    if re.match(r"^\d{2,6}$", t):
        return int(t) / 1000, "mm (assumed)"
    return None


def parse_plot_scale(text: str) -> float | None:
    """'SCALE 1:100' -> 100."""
    m = re.search(r"\b1\s*:\s*(\d{1,4})\b", text)
    return float(m[1]) if m and int(m[1]) >= 5 else None


_SIZE_RX = re.compile(r"(\d{3,4})\s*(?:MM)?\s*[X\u00d7*]\s*(\d{3,4})", re.IGNORECASE)
_FEET = r"\d+\s*['\u2019\u2032]\s*-?\s*(?:\d+(?:\s*\d+/\d+)?\s*[\"\u201d\u2033])?"
_FEET_SIZE_RX = re.compile(rf"({_FEET})\s*[X\u00d7*]\s*({_FEET})", re.IGNORECASE)
_LEGEND_RX = re.compile(r"^\s*([A-Z]{1,2}[\s-]?\d{0,3}[A-Z]?)\s*[-:=]\s*[A-Z]", re.IGNORECASE)
_SILL_RX = re.compile(r"\bSILL\b\D{0,12}(\d{1,4})", re.IGNORECASE)


def parse_size(text: str) -> tuple[float, float] | None:
    """The first 'width x height' in a text, in metres: 1500x1200 or 5' 0" X 4' 0"."""
    t = clean(text)
    m = _FEET_SIZE_RX.search(t)
    if m:
        w, h = parse_length(m[1]), parse_length(m[2])
        return (w[0], h[0]) if w and h else None
    m = _SIZE_RX.search(t)
    return (int(m[1]) / 1000, int(m[2]) / 1000) if m else None


def legend_mark(text: str) -> str | None:
    """'ED - ENTRANCE DOOR' -> 'ED': a line of a door and window list."""
    m = _LEGEND_RX.match(clean(text))
    return mark(m[1]) if m else None


def parse_schedule_row(text: str) -> tuple[str, float, float, float | None] | None:
    """'W1 1500x1200 SILL 900' -> (mark, width, height, sill), metres."""
    t = clean(text)
    # After a two-letter mark a space ends the name: 'ED 3' 6"' is ED, not ED3.
    head = re.match(r"^\s*([DWV][\s-]?\d{1,3}[A-Z]?|[A-Z]{2}-?\d{0,3}[A-Z]?)\b", t, re.IGNORECASE)
    size = parse_size(t)
    if not head or not size:
        return None
    tag = mark(head[1])
    if tag is None:
        return None
    sill = _SILL_RX.search(t)
    return (tag, *size, int(sill[1]) / 1000 if sill else (0.0 if mark_kind(tag) == "D" else None))

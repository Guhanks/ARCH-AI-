"""Words an architect or client is likely to use, mapped to structured values."""

from __future__ import annotations

import re

from shared.enums import ComponentType as C
from shared.enums import DesignStyle, FacadeSide, RoofType

SIDES = {
    FacadeSide.FRONT: r"front|street|road|entrance side",
    FacadeSide.REAR: r"rear|back",
    FacadeSide.LEFT: r"left",
    FacadeSide.RIGHT: r"right",
    FacadeSide.COURTYARD: r"courtyard|court",
}
COMPASS = {
    "NE": r"north[- ]?east(ern)?", "NW": r"north[- ]?west(ern)?", "SE": r"south[- ]?east(ern)?",
    "SW": r"south[- ]?west(ern)?", "N": r"north(ern)?", "S": r"south(ern)?", "E": r"east(ern)?", "W": r"west(ern)?",
}  # fmt: skip
PARTS = {
    C.SUNSHADE: r"sun[- ]?shades?|chaj+as?|window shades?|shades?|awnings?|louvres?|overhangs?",
    C.PORTAL: r"portals?|entrance frame|door surround",
    C.CANOPY: r"canop(y|ies)|porch roof",
    C.BALCONY: r"balcon(y|ies)",
    C.RAILING: r"railings?|balustrades?|handrails?",
    C.SCREEN: r"screens?|slats?|jal+is?",
    C.FIN: r"fins?",
    C.BAND: r"bands?|string courses?|floor lines?",
    C.CLADDING: r"cladding|feature (wall|bay|panel)s?|accent (wall|panel)s?|base course",
    C.STEPS: r"entrance steps|steps",
    C.LIGHT: r"lamps?|lights|(wall|down|spot|gate)[- ]?lights?",
}
#: Whole groups in front of the house, or one kind of part within a group.
GROUPS = {
    ("STAIR_TOWER", None): r"stair(case)?[- ]?(towers?|rooms?|blocks?|enclosures?|head ?rooms?)|towers?|mumt(y|ies)",
    ("PORCH", None): r"porticos?|(car[- ]?)?porch(es)?|car ?ports?",
    ("SETTING", C.GATE): r"gates?",
    ("SETTING", C.BOUNDARY_WALL): r"(compound|boundary|plot|garden|perimeter)[- ]walls?|fences?|fencing",
    ("SETTING", C.LAWN): r"lawns?|grass",
    ("SETTING", None): r"surroundings|setting|gardens?|roads?|streets?|driveways?|paving|kerbs?|landscap(e|ing)",
}
GROUP_NAMES = {"STAIR_TOWER": "stair tower", "PORCH": "portico", "SETTING": "surroundings"}
TEXTURES = {
    "TRAVERTINE": r"travertine", "SLATE": r"(dark )?slate", "BRICK": r"brick(s|work)?",
    "STONE": r"stone|granite|sandstone|laterite",
    "WOOD": r"wood(en)?|timber|teak", "CONCRETE": r"concrete|cement",
    "PLASTER": r"plaster(ed)?|stucco|render(ed)?|paint(ed)?", "TILE": r"tiles?|tiled",
    "METAL": r"metal(lic)?|alumini?um|steel|zinc",
}  # fmt: skip
DEFAULT_COLOR = {
    "BRICK": "#A4553A", "STONE": "#A89F91", "WOOD": "#9A6B43", "CONCRETE": "#9C9B97", "PLASTER": "#ECEAE4",
    "TILE": "#A65A3C", "METAL": "#5A5F63", "TRAVERTINE": "#E4D9C6", "SLATE": "#343A41",
}  # fmt: skip
COLORS = {
    "off-white": "#F1EEE6", "off white": "#F1EEE6", "white": "#F5F4F0", "cream": "#EFE6D0", "ivory": "#F2EBDA",
    "beige": "#DCCDB0", "sand": "#D6C3A0", "light grey": "#C9C9C6", "light gray": "#C9C9C6",
    "dark grey": "#4B4E51", "dark gray": "#4B4E51", "charcoal": "#36393C", "grey": "#8F9193", "gray": "#8F9193",
    "black": "#232527", "dark brown": "#4E3524", "brown": "#7A5236", "terracotta": "#B9603F", "red": "#A33B32",
    "maroon": "#6E2B2B", "orange": "#C9773A", "yellow": "#E3C25B", "mustard": "#C79A32", "olive": "#77794A",
    "dark green": "#2F4A3A", "green": "#6C8B67", "sage": "#A3AF97", "navy": "#27364F", "dark blue": "#27364F",
    "light blue": "#B7CBD6", "blue": "#4E6E8E", "teal": "#3F7476", "pink": "#D9AFA6",
}  # fmt: skip
ROOFS = {
    RoofType.GABLE: r"gabled?|double[- ]pitched", RoofType.HIP: r"hip(ped)?",
    RoofType.FLAT: r"flat",
}  # fmt: skip
STYLES = {
    DesignStyle.CONTEMPORARY: r"contemporary|modern", DesignStyle.MINIMALIST: r"minimal(ist)?",
    DesignStyle.TROPICAL: r"tropical|kerala", DesignStyle.TRADITIONAL: r"traditional|classical?|heritage",
}  # fmt: skip

_LENGTH = re.compile(
    r"(?P<n>\d+(?:\.\d+)?)\s*(?P<u>mm|cm|metres?|meters?|m|feet|foot|ft|inch(?:es)?|in|')(?![a-z])", re.I
)
_FACTOR = {"mm": 0.001, "cm": 0.01, "m": 1.0, "f": 0.3048, "'": 0.3048, "i": 0.0254}


def find(table: dict, text: str):
    """First key whose words appear in the text."""
    for key, words in table.items():
        if re.search(rf"\b(?:{words})\b", text):
            return key
    return None


def find_color(text: str) -> str | None:
    code = re.search(r"#[0-9a-f]{6}\b", text)
    if code:
        return code.group().upper()
    for name in sorted(COLORS, key=len, reverse=True):
        if re.search(rf"\b{name}\b", text):
            return COLORS[name]
    return None


def find_length(text: str) -> float | None:
    m = _LENGTH.search(text)
    if not m:
        return None
    unit = m["u"].lower()
    key = unit if unit in ("mm", "cm") else unit[0]
    return round(float(m["n"]) * _FACTOR[key], 4)

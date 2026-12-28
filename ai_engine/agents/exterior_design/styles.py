"""Parametric style library used by the rule-based designer.

Values are design intent only. Nothing here can change confirmed geometry.
"""

from __future__ import annotations

from dataclasses import dataclass

from shared.contracts.concept import MaterialSpec
from shared.enums import DesignStyle, RoofType


@dataclass(frozen=True)
class Style:
    style: DesignStyle
    title: str
    primary: MaterialSpec
    secondary: MaterialSpec
    accent: MaterialSpec
    trim: MaterialSpec
    frame: MaterialSpec
    door: MaterialSpec
    roof: MaterialSpec
    roof_type: RoofType
    parapet: float
    sunshade_depth: float
    sunshade_thickness: float
    band_projection: float  # 0 disables
    portal: bool
    canopy_depth: float  # 0 disables
    feature_bay: bool
    fins: bool
    screen: bool
    base_course: float  # height of a stone or brick base; 0 disables
    # Finishes of a stair tower and a portico. Styles without them keep simpler parts there.
    modern: bool = False
    stone: MaterialSpec | None = None  # the large light surfaces
    dark: MaterialSpec | None = None  # edges, columns and surrounds
    slat: MaterialSpec | None = None
    concrete: MaterialSpec | None = None
    step: MaterialSpec | None = None


def _m(mid: str, name: str, color: str, texture="NONE", rough=0.8, metal=0.0) -> MaterialSpec:
    return MaterialSpec(
        material_id=mid, name=name, base_color=color, texture=texture, roughness=rough, metallic=metal
    )


GLASS = MaterialSpec(
    material_id="M-GLASS", name="Clear glass", base_color="#9DB4BC", roughness=0.05, transmission=0.85
)
INTERIOR = _m("M-INTERIOR", "Interior paint", "#EFECE6", "PLASTER", 0.9)
PLINTH = _m("M-PLINTH", "Plinth concrete", "#8C8A86", "CONCRETE", 0.9)
METAL = _m("M-METAL", "Dark steel", "#26282B", "METAL", 0.4, 0.6)  # rails, handles, gate and lamps
LAMP = MaterialSpec(material_id="M-LAMP", name="Warm lamp", base_color="#FFD8A0", roughness=0.4, emission=18)
#: The street around the house. The same for every style.
SETTING = {
    "stone": _m("M-WALL-STONE", "Split-face stone", "#CFC6B7", "STONE", 0.9),
    "plaster": _m("M-WALL-PLASTER", "Boundary plaster", "#D9D5CC", "PLASTER", 0.9),
    "pavers": _m("M-PAVERS", "Paving blocks", "#A39B91", "PAVERS", 0.75),
    "grass": _m("M-GRASS", "Grass", "#5E7F35", "GRASS", 0.95),
    "kerb": _m("M-KERB", "Kerb stone", "#B9B4AB", "CONCRETE", 0.85),
    "asphalt": _m("M-ASPHALT", "Asphalt", "#4A4B4D", "ASPHALT", 0.6),
}

STYLES: dict[DesignStyle, Style] = {
    DesignStyle.CONTEMPORARY: Style(
        DesignStyle.CONTEMPORARY,
        "Contemporary",
        _m("M-PRIMARY", "Off-white plaster", "#ECEAE4", "PLASTER", 0.85),
        _m("M-SECONDARY", "Warm grey plaster", "#A9A39A", "PLASTER", 0.85),
        _m("M-ACCENT", "Timber cladding", "#9C5B33", "WOOD", 0.55),
        _m("M-TRIM", "Charcoal trim", "#3A3D40", "NONE", 0.5),
        _m("M-FRAME", "Dark aluminium frames", "#26282B", "METAL", 0.4, 0.6),
        _m("M-DOOR", "Timber door", "#87491F", "VENEER", 0.4),
        _m("M-ROOF", "Roof waterproofing", "#B9B7B1", "CONCRETE", 0.9),
        RoofType.FLAT, 1.0, 0.45, 0.10, 0.04, True, 0.0, True, True, False, 0.0,
        modern=True,
        stone=_m("M-STONE", "Travertine tiles", "#E4D9C6", "TRAVERTINE", 0.55),
        dark=_m("M-DARK", "Dark slate", "#343A41", "SLATE", 0.6),
        slat=_m("M-SLAT", "Dark timber slats", "#4E3226", "NONE", 0.55),
        concrete=_m("M-CONCRETE", "Exposed concrete", "#9B9893", "CONCRETE", 0.8),
        step=_m("M-STEP", "Dark granite", "#55534F", "NONE", 0.45),
    ),
    DesignStyle.MINIMALIST: Style(
        DesignStyle.MINIMALIST,
        "Minimalist",
        _m("M-PRIMARY", "White plaster", "#F5F4F1", "PLASTER", 0.85),
        _m("M-SECONDARY", "Light grey plaster", "#D5D3CE", "PLASTER", 0.85),
        _m("M-ACCENT", "Exposed concrete", "#9C9A95", "CONCRETE", 0.8),
        _m("M-TRIM", "White trim", "#E9E8E4", "NONE", 0.6),
        _m("M-FRAME", "Black aluminium frames", "#1F2123", "METAL", 0.4, 0.6),
        _m("M-DOOR", "Pale oak door", "#B8946A", "VENEER", 0.5),
        _m("M-ROOF", "Roof waterproofing", "#C9C7C2", "CONCRETE", 0.9),
        RoofType.FLAT, 0.9, 0.30, 0.06, 0.0, False, 0.9, True, False, False, 0.0,
        modern=True,
        stone=_m("M-STONE", "Smooth white plaster", "#F1EFEA", "PLASTER", 0.8),
        dark=_m("M-DARK", "Grey stone tiles", "#8F8F8D", "SLATE", 0.7),
        slat=_m("M-SLAT", "Pale oak slats", "#B8946A", "NONE", 0.55),
        concrete=_m("M-CONCRETE", "White concrete", "#DAD8D3", "CONCRETE", 0.8),
        step=_m("M-STEP", "Grey granite", "#8B8984", "NONE", 0.5),
    ),
    DesignStyle.TROPICAL: Style(
        DesignStyle.TROPICAL,
        "Tropical",
        _m("M-PRIMARY", "Cream plaster", "#EFE6D2", "PLASTER", 0.85),
        _m("M-SECONDARY", "Sand plaster", "#CDB893", "PLASTER", 0.85),
        _m("M-ACCENT", "Laterite stone", "#A5583A", "STONE", 0.9),
        _m("M-TRIM", "Dark timber", "#5A3B25", "WOOD", 0.6),
        _m("M-FRAME", "Timber frames", "#6B4629", "WOOD", 0.55),
        _m("M-DOOR", "Teak door", "#6E4321", "VENEER", 0.5),
        _m("M-ROOF", "Clay roof tiles", "#A4502F", "TILE", 0.85),
        RoofType.HIP, 0.9, 0.75, 0.10, 0.0, False, 1.2, False, False, True, 0.6,
    ),
    DesignStyle.TRADITIONAL: Style(
        DesignStyle.TRADITIONAL,
        "Traditional",
        _m("M-PRIMARY", "Cream plaster", "#E9DDC4", "PLASTER", 0.85),
        _m("M-SECONDARY", "Ochre plaster", "#D2AE6D", "PLASTER", 0.85),
        _m("M-ACCENT", "Red brick", "#9B4A33", "BRICK", 0.9),
        _m("M-TRIM", "White mouldings", "#F2EEE4", "PLASTER", 0.8),
        _m("M-FRAME", "White painted frames", "#EDEAE2", "NONE", 0.5),
        _m("M-DOOR", "Panelled hardwood door", "#5C3420", "VENEER", 0.5),
        _m("M-ROOF", "Clay roof tiles", "#96452B", "TILE", 0.85),
        RoofType.GABLE, 0.9, 0.55, 0.08, 0.07, True, 0.0, False, False, False, 0.75,
    ),
}

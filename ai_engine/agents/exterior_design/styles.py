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
    intent: str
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


def _m(mid: str, name: str, color: str, texture="NONE", rough=0.8, metal=0.0) -> MaterialSpec:
    return MaterialSpec(
        material_id=mid, name=name, base_color=color, texture=texture, roughness=rough, metallic=metal
    )


GLASS = MaterialSpec(
    material_id="M-GLASS", name="Clear glass", base_color="#9DB4BC", roughness=0.05, transmission=0.85
)
INTERIOR = _m("M-INTERIOR", "Interior paint", "#EFECE6", "PLASTER", 0.9)
PLINTH = _m("M-PLINTH", "Plinth concrete", "#8C8A86", "CONCRETE", 0.9)

STYLES: dict[DesignStyle, Style] = {
    DesignStyle.CONTEMPORARY: Style(
        DesignStyle.CONTEMPORARY,
        "Contemporary",
        "Crisp planes in light plaster, a timber-clad entrance bay and slim dark horizontal shades.",
        _m("M-PRIMARY", "Off-white plaster", "#ECEAE4", "PLASTER", 0.85),
        _m("M-SECONDARY", "Warm grey plaster", "#A9A39A", "PLASTER", 0.85),
        _m("M-ACCENT", "Timber cladding", "#9A6B43", "WOOD", 0.6),
        _m("M-TRIM", "Charcoal trim", "#3A3D40", "NONE", 0.5),
        _m("M-FRAME", "Dark aluminium frames", "#2E3134", "METAL", 0.4, 0.6),
        _m("M-DOOR", "Timber door", "#7A4E2D", "WOOD", 0.5),
        _m("M-ROOF", "Roof waterproofing", "#B9B7B1", "CONCRETE", 0.9),
        RoofType.FLAT, 1.0, 0.45, 0.10, 0.04, True, 0.0, True, True, False, 0.0,
    ),
    DesignStyle.MINIMALIST: Style(
        DesignStyle.MINIMALIST,
        "Minimalist",
        "Plain white volumes, one exposed-concrete entrance bay and almost invisible shades.",
        _m("M-PRIMARY", "White plaster", "#F5F4F1", "PLASTER", 0.85),
        _m("M-SECONDARY", "Light grey plaster", "#D5D3CE", "PLASTER", 0.85),
        _m("M-ACCENT", "Exposed concrete", "#9C9A95", "CONCRETE", 0.8),
        _m("M-TRIM", "White trim", "#E9E8E4", "NONE", 0.6),
        _m("M-FRAME", "Black aluminium frames", "#1F2123", "METAL", 0.4, 0.6),
        _m("M-DOOR", "Pale oak door", "#B8946A", "WOOD", 0.5),
        _m("M-ROOF", "Roof waterproofing", "#C9C7C2", "CONCRETE", 0.9),
        RoofType.FLAT, 0.9, 0.30, 0.06, 0.0, False, 0.9, True, False, False, 0.0,
    ),
    DesignStyle.TROPICAL: Style(
        DesignStyle.TROPICAL,
        "Tropical",
        "Deep shades and overhanging roofs, timber screens and a laterite-coloured stone base.",
        _m("M-PRIMARY", "Cream plaster", "#EFE6D2", "PLASTER", 0.85),
        _m("M-SECONDARY", "Sand plaster", "#CDB893", "PLASTER", 0.85),
        _m("M-ACCENT", "Laterite stone", "#A5583A", "STONE", 0.9),
        _m("M-TRIM", "Dark timber", "#5A3B25", "WOOD", 0.6),
        _m("M-FRAME", "Timber frames", "#6B4629", "WOOD", 0.55),
        _m("M-DOOR", "Teak door", "#6E4321", "WOOD", 0.5),
        _m("M-ROOF", "Clay roof tiles", "#A4502F", "TILE", 0.85),
        RoofType.HIP, 0.9, 0.75, 0.10, 0.0, False, 1.2, False, False, True, 0.6,
    ),
    DesignStyle.TRADITIONAL: Style(
        DesignStyle.TRADITIONAL,
        "Traditional",
        "Warm brick and cream plaster, string courses, a framed entrance and a tiled gable roof.",
        _m("M-PRIMARY", "Cream plaster", "#E9DDC4", "PLASTER", 0.85),
        _m("M-SECONDARY", "Ochre plaster", "#D2AE6D", "PLASTER", 0.85),
        _m("M-ACCENT", "Red brick", "#9B4A33", "BRICK", 0.9),
        _m("M-TRIM", "White mouldings", "#F2EEE4", "PLASTER", 0.8),
        _m("M-FRAME", "White painted frames", "#EDEAE2", "NONE", 0.5),
        _m("M-DOOR", "Panelled hardwood door", "#5C3420", "WOOD", 0.5),
        _m("M-ROOF", "Clay roof tiles", "#96452B", "TILE", 0.85),
        RoofType.GABLE, 0.9, 0.55, 0.08, 0.07, True, 0.0, False, False, False, 0.75,
    ),
}

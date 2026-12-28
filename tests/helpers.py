"""Shared fixtures-as-functions: run a benchmark drawing through the pipeline."""

from __future__ import annotations

from functools import lru_cache

from architecture_engine.interpret import interpret
from architecture_engine.orientation import confirm, from_candidates
from drawing_engine.analysis import analyse
from drawing_engine.ingestion import read_dxf, read_pdf
from drawing_engine.reconstruction.building import reconstruct
from drawing_engine.reconstruction.scale import from_user
from shared.contracts import UABM, OrientationConfirmation, Quantity
from shared.plan_geometry import union_of
from tests.benchmarks.draw import draw, to_dxf, to_pdf
from tests.benchmarks.shapes import by_name

LEVELS = {"split_level": 1.5}


@lru_cache(maxsize=64)
def primitives(name: str, kind: str = "dxf"):
    ops = draw(by_name(name))
    return read_dxf(to_dxf(ops)) if kind == "dxf" else read_pdf(to_pdf(ops))


@lru_cache(maxsize=64)
def _reconstructed(name: str, kind: str) -> str:
    prims = primitives(name, kind)
    analysis = analyse("DRW-1", prims)
    # Split-level floors sit side by side, so the test supplies the reference point
    # a user would pick: the lower-left corner of each plan.
    align = None
    analysis.scale = from_user(analysis.scale.metres_per_unit)
    if name == "split_level":
        first = reconstruct("PRJ-1", name, analysis, prims, {})
        align = {}
        for floor, shift in zip(first.floors, (0, 6), strict=True):
            x0, y0, *_ = union_of(floor.footprint).bounds
            align[floor.source_view_id] = floor.transform.inverse((x0 - shift, y0))
    uabm = reconstruct("PRJ-1", name, analysis, prims, {}, align)
    uabm.orientation = confirm(
        from_candidates(analysis.north_candidates), OrientationConfirmation(front_direction=270), "test"
    )
    return interpret(uabm).model_dump_json()


def building(name: str, kind: str = "dxf", heights: bool = True) -> UABM:
    """A fresh, reviewed UABM. ``heights`` adds the vertical values a user would confirm."""
    uabm = UABM.model_validate_json(_reconstructed(name, kind))
    if heights:
        confirm_heights(uabm)
        interpret(uabm)
    return uabm


def confirm_heights(uabm: UABM, floor_to_floor: float = 3.0) -> None:
    v = uabm.vertical
    v.slab_thickness = Quantity.confirmed(0.15, "user")
    v.plinth_height = Quantity.confirmed(0.45, "user")
    v.parapet_height = Quantity.confirmed(1.0, "user")
    step = LEVELS.get(uabm.metadata.name, floor_to_floor)
    for i, level in enumerate(v.levels):
        level.elevation = Quantity.confirmed(0.45 + i * step, "user")
        level.floor_to_floor = Quantity.confirmed(floor_to_floor, "user")
    for o in uabm.openings().values():
        if not o.sill_height.usable:
            o.sill_height = Quantity.confirmed(0.0 if o.opening_type == "DOOR" else 0.3, "user")
        if not o.head_height.usable:
            o.head_height = Quantity.confirmed(2.1, "user")


def approved_concept(uabm: UABM, style="CONTEMPORARY", **prefs):
    """A rule-based design whose assumptions the user has approved."""
    from ai_engine.agents.exterior_design.designer import design
    from shared.contracts import DesignPreferences
    from shared.enums import ApprovalStatus, DesignStyle

    concept = design(uabm, 1, "C-1", DesignStyle(style), DesignPreferences(**prefs))
    for a in concept.assumptions:
        a.approval_status = ApprovalStatus.APPROVED
    return concept

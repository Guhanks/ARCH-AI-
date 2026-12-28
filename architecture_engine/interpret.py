"""Run every architectural-understanding step on a UABM, in dependency order.

Called after reconstruction and after each user edit or confirmation.
"""

from __future__ import annotations

from architecture_engine.classification import classify
from architecture_engine.facade import build_facades
from architecture_engine.multifloor import coordinate
from architecture_engine.orientation import apply_to_facades
from architecture_engine.reasoning import reason
from shared.contracts.building import UABM

_OWN_ISSUES = {
    "MISSING_FLOOR_PLAN", "SPLIT_LEVEL", "CANTILEVER", "LEVELS_REVERSED", "LEVELS_INCONSISTENT",
    "HEAD_ABOVE_CEILING", "SILL_ABOVE_HEAD", "SHARED_DOORWAY",
}  # fmt: skip


def interpret(uabm: UABM) -> UABM:
    uabm.facades = build_facades(uabm)
    apply_to_facades(uabm)
    uabm.building = classify(uabm)
    uabm.reasoning = reason(uabm)
    uabm.issues = [i for i in uabm.issues if i.code not in _OWN_ISSUES] + coordinate(uabm)
    return uabm

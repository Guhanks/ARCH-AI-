"""Decisions about which stage comes next."""

from __future__ import annotations

from collections.abc import Callable

from ai_engine.orchestrator.state import State


def if_blocked(back: str, onward: str) -> Callable[[State], str]:
    """Return to a person when the last stage could not continue."""
    return lambda state: back if state.get("blocked") else onward


def retry_design(onward: str) -> Callable[[State], str]:
    """One automatic second attempt when the checker found something that can be corrected."""
    return lambda state: "exterior_design" if state.get("attempt", 0) == 1 and state.get("blocked") else onward

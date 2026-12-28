"""Pause a workflow until a person, or another worker, answers."""

from __future__ import annotations

from typing import Any

from langgraph.types import interrupt


def ask(gate: str, issues: list[dict] | None = None) -> dict[str, Any]:
    """Returns the answer once somebody resumes the job. Everything before this call runs again then."""
    return interrupt({"gate": gate, "issues": issues or []})

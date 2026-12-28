"""State shared by the stages of a workflow. IDs and small values only; files stay in storage."""

from __future__ import annotations

from typing import Any, TypedDict


class State(TypedDict, total=False):
    job_id: str
    project_id: str
    user_id: str
    request: dict[str, Any]
    subject_id: str | None
    #: Issues that sent the workflow back to a person.
    blocked: list[dict[str, Any]]
    decision: dict[str, Any]
    attempt: int
    building_version_id: str
    concept_ids: list[str]
    concept_id: str
    model_id: str
    render_id: str
    draft: dict[str, Any]
    reports: dict[str, Any]
    #: Remarks shown with a finished job.
    notes: list[dict[str, Any]]

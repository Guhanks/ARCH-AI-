"""Helpers shared by all workflows."""

from __future__ import annotations

import uuid
from typing import Any

from ai_engine.agents.base import AgentInput, AgentStopped
from ai_engine.agents.registry import AGENTS
from ai_engine.orchestrator.state import State
from backend.app.services import jobs
from shared.contracts.common import AgentResult, Issue
from shared.contracts.validation import GateReport
from shared.enums import Severity

_NAMESPACE = uuid.UUID("5f0c1c1e-6d0b-4b8e-9d5e-6a2a5a7f2d11")


def stable_id(job_id: str, *parts: str) -> str:
    """The same stage of the same job always gets the same ID, so a repeated stage adds nothing twice."""
    return str(uuid.uuid5(_NAMESPACE, "/".join((job_id, *parts))))


def call(state: State, name: str, data: AgentInput, note: str = "") -> AgentResult[Any]:
    """Run one agent as a stage of this job. The result may be a refusal."""
    jobs.begin(state["job_id"], name)
    result = AGENTS[name].run(data)
    jobs.end(state["job_id"], name, result, note)
    return result


def need(result: AgentResult[Any]) -> Any:
    if not result.ok:
        raise AgentStopped(result.issues)
    return result.output


def dump(issues: list[Issue]) -> list[dict]:
    return [i.model_dump(mode="json") for i in issues]


def findings(report: GateReport) -> list[Issue]:
    """The reasons a gate did not pass, as issues for the user."""
    return [
        Issue(code=f.code, severity=f.severity if f.severity is not Severity.INFO else Severity.WARNING, message=f.message,
              element_ids=f.element_ids)
        for c in report.checks if c.status in ("FAIL", "INSUFFICIENT") for f in c.findings
    ]  # fmt: skip

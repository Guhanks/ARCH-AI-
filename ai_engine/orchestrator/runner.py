"""Run, pause and resume jobs. This is the only place that turns errors into job results."""

from __future__ import annotations

import time

from langgraph.types import Command

from ai_engine.agents.base import AgentStopped
from ai_engine.orchestrator.errors import Stopped
from ai_engine.orchestrator.graph import graph
from backend.app.core.exceptions import AppError
from backend.app.core.logging import get_logger
from backend.app.database import transaction
from backend.app.models import Job
from backend.app.services import jobs
from drawing_engine.ingestion import UnsupportedFile
from shared.contracts.common import Issue
from shared.enums import JobStatus

log = get_logger("workflow")


def _paused(workflow: str, job_id: str) -> bool:
    state = graph(workflow).get_state({"configurable": {"thread_id": job_id}})
    return any(t.interrupts for t in state.tasks)


def run(job_id: str, decision: dict | None = None) -> str:
    with transaction() as db:
        job = db.get(Job, job_id, with_for_update=True)
        if job is None or job.status in (JobStatus.SUCCEEDED, JobStatus.CANCELLED, JobStatus.FAILED):
            return "SKIPPED"
        if decision is not None and not _paused(job.workflow, job_id):
            return "NOT_WAITING"  # answered twice, or answered before the workflow got there
        job.attempts += 1
        job.status = JobStatus.RUNNING
        workflow = job.workflow
        start = {
            "job_id": job.id, "project_id": job.project_id, "user_id": job.created_by, "request": job.request,
            "subject_id": job.subject_id, "attempt": 0,
        }  # fmt: skip
    app = graph(workflow)
    config = {"configurable": {"thread_id": job_id}}
    began = time.perf_counter()
    try:
        if decision is not None:
            todo = Command(resume=decision)
        else:
            # A job that was cut off continues after its last finished stage.
            todo = None if app.get_state(config).next else start
        app.invoke(todo, config, durability="sync")
        state = app.get_state(config)
        waiting = [i.value for t in state.tasks for i in t.interrupts]
        if waiting:
            gate = waiting[0]
            if gate["gate"] == "blender":  # another worker is busy; there is nothing for a person to do
                result = JobStatus.RUNNING
            else:
                jobs.wait(job_id, gate["gate"], [Issue.model_validate(i) for i in gate["issues"]])
                result = JobStatus.WAITING_FOR_USER
        else:
            jobs.close(job_id, JobStatus.SUCCEEDED, issues=[Issue.model_validate(i) for i in state.values.get("notes", [])])
            result = JobStatus.SUCCEEDED
    except (Stopped, AgentStopped) as exc:
        jobs.close(job_id, JobStatus.FAILED, getattr(exc, "message", str(exc)), exc.issues)
        result = JobStatus.FAILED
    except (AppError, UnsupportedFile) as exc:
        jobs.close(job_id, JobStatus.FAILED, str(exc))
        result = JobStatus.FAILED
    except Exception:
        log.exception("job crashed", job_id=job_id, workflow=workflow)
        jobs.close(job_id, JobStatus.FAILED, "Something went wrong on our side. Try again; if it repeats, check the worker log.")
        result = JobStatus.FAILED
    log.info("job finished", job_id=job_id, workflow=workflow, result=result.value, seconds=round(time.perf_counter() - began, 2))
    return result.value

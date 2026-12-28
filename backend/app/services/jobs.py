"""Job records. Progress is the share of stages that really finished, never an estimate."""

from __future__ import annotations

from kombu.exceptions import OperationalError
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import Conflict
from backend.app.core.logging import get_logger
from backend.app.database import transaction
from backend.app.models import Job, Revision
from shared.contracts.common import AgentResult, Issue
from shared.enums import JobStatus

log = get_logger("jobs")
OPEN = (JobStatus.QUEUED, JobStatus.RUNNING, JobStatus.WAITING_FOR_USER)
#: Stage names in order. They match the graph nodes in ``ai_engine/workflows``.
STAGES = {
    "analysis": ["drawing_intelligence"],
    "building": ["geometry_reconstruction", "orientation", "building_classification", "architectural_reasoning",
                 "multi_floor", "geometry_review"],
    "concept": ["exterior_design", "adaptability"],
    "model": ["geometry_construction", "compliance", "structural_plausibility"],
    "render": ["material_rendering", "blender_render", "visual_qa"],
    "revision": ["revision_management", "adaptability", "impact_analysis", "revision_review", "geometry_construction",
                 "compliance", "structural_plausibility"],
    "export": ["export_delivery"],
}  # fmt: skip


def create(
    db: Session, *, project_id: str, workflow: str, user_id: str, subject_id: str | None = None, request: dict | None = None
) -> Job:
    job = Job(
        project_id=project_id, workflow=workflow, subject_id=subject_id, created_by=user_id, request=request or {},
        status=JobStatus.QUEUED, completed_stages=[], pending_stages=list(STAGES[workflow]), issues=[], trace=[],
    )  # fmt: skip
    db.add(job)
    db.flush()
    return job


def enqueue(job_id: str, decision: dict | None = None) -> None:
    """Call only after the job row is committed, or the worker may not find it."""
    from workers.celery_app import app

    try:
        app.send_task("workers.run_job", args=[job_id, decision], queue="default", retry=False)
    except OperationalError:
        log.error("queue unreachable", job_id=job_id)
        close(job_id, JobStatus.FAILED, "The work queue could not be reached. Try again in a moment.")


def answered(job: Job) -> None:
    """A person decided. Until a worker continues, the job is queued and cannot be answered again."""
    job.status, job.waiting_for, job.issues = JobStatus.QUEUED, None, []


def cancel_open(db: Session, project_id: str, workflow: str) -> None:
    for job in db.scalars(select(Job).where(Job.project_id == project_id, Job.workflow == workflow, Job.status.in_(OPEN))):
        if job.status == JobStatus.RUNNING:
            raise Conflict("This is already running. Wait until it has finished.")
        job.status = JobStatus.CANCELLED
        job.waiting_for = None


def waiting(db: Session, subject_id: str, gate: str) -> Job | None:
    return db.scalars(
        select(Job).where(Job.subject_id == subject_id, Job.waiting_for == gate, Job.status == JobStatus.WAITING_FOR_USER)
    ).first()


def waiting_revision(db: Session, concept_id: str) -> bool:
    """True when this concept is the proposed result of a change nobody has decided on yet."""
    return db.scalars(select(Revision.id).where(Revision.result_version == concept_id, Revision.status == "READY")).first() is not None


def progress(job: Job) -> int:
    total = len(job.completed_stages) + len(job.pending_stages)
    if job.status == JobStatus.SUCCEEDED:
        return 100
    share = (job.trace[-1].get("share", 0) if job.trace and job.trace[-1].get("stage") == job.current_agent else 0) if total else 0
    return round(100 * (len(job.completed_stages) + share) / total) if total else 0


# -- called by the workflows ----------------------------------------------------
def begin(job_id: str, stage: str) -> None:
    with transaction() as db:
        job = db.get(Job, job_id)
        job.status, job.current_agent, job.waiting_for = JobStatus.RUNNING, stage, None


def end(job_id: str, stage: str, result: AgentResult | None = None, note: str = "") -> None:
    with transaction() as db:
        job = db.get(Job, job_id)
        job.trace = [t for t in job.trace if "share" not in t] + [
            {
                "stage": stage, "note": note,
                "ok": result.ok if result else True,
                "generator": result.generator if result else "deterministic",
                "prompt_version": result.prompt_version if result else None,
                "issues": len(result.issues) if result else 0,
                "duration_ms": result.duration_ms if result else None,
            }
        ]  # fmt: skip
        if result is None or result.ok:
            job.pending_stages = [s for s in job.pending_stages if s != stage]
            job.completed_stages = [*[s for s in job.completed_stages if s != stage], stage]


def part_done(job_id: str, stage: str, done: int, total: int, note: str) -> None:
    """Partial progress inside one stage, reported by the worker that is doing it."""
    with transaction() as db:
        job = db.get(Job, job_id)
        if job and job.status == JobStatus.RUNNING and job.current_agent == stage:
            job.trace = [t for t in job.trace if "share" not in t] + [
                {"stage": stage, "share": done / max(total, 1), "note": note}
            ]


def wait(job_id: str, gate: str, issues: list[Issue] = ()) -> None:
    with transaction() as db:
        job = db.get(Job, job_id)
        job.status, job.waiting_for, job.current_agent = JobStatus.WAITING_FOR_USER, gate, gate
        job.issues = [i.model_dump(mode="json") for i in issues]


def close(job_id: str, status: JobStatus, error: str | None = None, issues: list[Issue] = ()) -> None:
    with transaction() as db:
        job = db.get(Job, job_id)
        job.status, job.error, job.waiting_for, job.current_agent = status, error, None, None
        if issues or status == JobStatus.SUCCEEDED:
            job.issues = [i.model_dump(mode="json") for i in issues]
        if status == JobStatus.SUCCEEDED:
            job.pending_stages = []

"""Follow work in progress."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from backend.app import schemas as S
from backend.app.api.v1.models import start_export, start_render
from backend.app.core.exceptions import Conflict
from backend.app.database import transaction
from backend.app.dependencies import CurrentUser
from backend.app.models import Drawing, Export, GeometryModel, Job, RenderJob
from backend.app.repositories.lookup import project_for, row_for
from backend.app.schemas import build
from backend.app.services import jobs
from shared.enums import JobStatus, ProjectRole

router = APIRouter(tags=["jobs"])


@router.get("/jobs/{job_id}")
def get(job_id: str, user: CurrentUser) -> S.JobOut:
    """Status, stages and open questions of one job."""
    with transaction() as db:
        return build.job(row_for(db, Job, job_id, user))


@router.get("/projects/{project_id}/jobs")
def list_all(project_id: str, user: CurrentUser, open_only: bool = False) -> list[S.JobOut]:
    """Newest first."""
    with transaction() as db:
        project_for(db, project_id, user)
        query = select(Job).where(Job.project_id == project_id)
        if open_only:
            query = query.where(Job.status.in_(jobs.OPEN))
        return [build.job(j) for j in db.scalars(query.order_by(Job.created_at.desc()).limit(50))]


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry(job_id: str, user: CurrentUser) -> S.JobOut:
    """Start the same work again as a new job. The old one stays in the history."""
    with transaction() as db:
        old = row_for(db, Job, job_id, user, ProjectRole.EDITOR)
        if not build.can_retry(old):
            raise Conflict("This job cannot be started again.")
        if old.status != JobStatus.FAILED:
            old.status, old.error, old.waiting_for = JobStatus.CANCELLED, "The worker stopped responding.", None
        if old.workflow == "render":
            row = db.get(RenderJob, old.subject_id)
            row.status = "FAILED"
            new_id = start_render(db, db.get(GeometryModel, row.geometry_model_id), row.request, user.id).job_id
        elif old.workflow == "export":
            row = db.get(Export, old.subject_id)
            row.status = "FAILED"
            new_id = start_export(db, db.get(GeometryModel, row.geometry_model_id), row.formats, user.id).job_id
        else:
            if old.workflow == "analysis":
                drawing = db.get(Drawing, old.subject_id)
                drawing.status, drawing.error = "READING", None
            subject = None if old.workflow == "building" else old.subject_id
            new_id = jobs.create(db, project_id=old.project_id, workflow=old.workflow, user_id=user.id, subject_id=subject,
                                 request=old.request).id  # fmt: skip
        db.flush()
        job = db.get(Job, new_id)
        db.refresh(job)
        out = build.job(job)
    jobs.enqueue(out.job_id)
    return out

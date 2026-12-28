"""Upload, read and confirm drawings."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import Response
from sqlalchemy import select

from backend.app import schemas as S
from backend.app.core.config import get_settings
from backend.app.core.exceptions import AppError, Conflict
from backend.app.database import transaction
from backend.app.dependencies import CurrentUser
from backend.app.models import Drawing, Job, Project
from backend.app.repositories.lookup import newest, project_for, row_for
from backend.app.schemas import build
from backend.app.services import audit, drawings, jobs, storage
from shared.contracts.drawing import DrawingConfirmation
from shared.enums import JobStatus, ProjectRole

router = APIRouter(tags=["drawings"])
EDITOR = ProjectRole.EDITOR


@router.post("/drawings/upload", status_code=202)
def upload(project_id: Annotated[str, Form()], file: Annotated[UploadFile, File()], user: CurrentUser) -> S.UploadOut:
    """Store one file and start reading it. A PDF gives one drawing per page."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if not data:
        raise AppError("The file is empty.", "EMPTY_FILE")
    with transaction() as db:
        project = project_for(db, project_id, user, EDITOR)
        added = drawings.store_upload(db, project, user, file.filename or "drawing", data)
        started = [_start(db, d, user.id) for d in added]
        for d in added:
            db.refresh(d)
        out = S.UploadOut(drawings=[build.drawing(d) for d in added], jobs=[build.job(j) for j in started])
    for j in out.jobs:
        jobs.enqueue(j.job_id)
    return out


@router.get("/projects/{project_id}/drawings")
def list_all(project_id: str, user: CurrentUser) -> list[S.DrawingOut]:
    """All drawings, in the order they were uploaded."""
    with transaction() as db:
        project_for(db, project_id, user)
        rows = db.scalars(select(Drawing).where(Drawing.project_id == project_id).order_by(Drawing.created_at, Drawing.page))
        return [build.drawing(d) for d in rows]


@router.get("/drawings/{drawing_id}")
def get(drawing_id: str, user: CurrentUser) -> S.DrawingDetail:
    """One drawing: what was found, what was confirmed and what is still open."""
    with transaction() as db:
        return build.drawing_detail(row_for(db, Drawing, drawing_id, user))


@router.patch("/drawings/{drawing_id}")
def update(drawing_id: str, body: S.DrawingPatch, user: CurrentUser) -> S.DrawingOut:
    """Rename a drawing, or leave it out of the building. The original file never changes."""
    with transaction() as db:
        drawing = row_for(db, Drawing, drawing_id, user, EDITOR)
        given = body.model_dump(exclude_unset=True, exclude_none=True)
        for name, value in given.items():
            setattr(drawing, name, value)
        audit.record(db, "drawing.updated", user_id=user.id, project_id=drawing.project_id, entity_type="drawing",
                     entity_id=drawing.id, **given)  # fmt: skip
        return build.drawing(drawing)


@router.get("/drawings/{drawing_id}/preview")
def preview(drawing_id: str, user: CurrentUser) -> S.DrawingPreview:
    """Simplified linework to draw on screen, with the layer of every line."""
    with transaction() as db:
        drawing = row_for(db, Drawing, drawing_id, user)
    if not drawing.primitives_path:
        raise Conflict("This drawing has not been read yet.")
    return S.DrawingPreview.model_validate(drawings.preview(drawing))


@router.get("/drawings/{drawing_id}/original")
def original(drawing_id: str, user: CurrentUser) -> Response:
    """The uploaded file, byte for byte."""
    with transaction() as db:
        drawing = row_for(db, Drawing, drawing_id, user)
    return Response(storage.get(drawing.file.path), media_type="application/octet-stream",
                    headers={"Content-Disposition": "attachment"})  # fmt: skip


@router.post("/drawings/{drawing_id}/analyse", status_code=202)
def analyse(drawing_id: str, user: CurrentUser) -> S.JobOut:
    """Read the drawing again."""
    with transaction() as db:
        drawing = row_for(db, Drawing, drawing_id, user, EDITOR)
        busy = newest(db, Job, Job.subject_id == drawing.id, Job.status.in_((JobStatus.QUEUED, JobStatus.RUNNING)))
        if busy and not build.can_retry(busy):
            raise Conflict("This drawing is being read already.")
        out = build.job(_start(db, drawing, user.id))
    jobs.enqueue(out.job_id)
    return out


@router.patch("/drawings/{drawing_id}/confirm")
def confirm(drawing_id: str, body: DrawingConfirmation, user: CurrentUser) -> S.DrawingDetail:
    """Set layer roles, scale and what each view shows. ``open_points`` lists what is still missing."""
    with transaction() as db:
        drawing = row_for(db, Drawing, drawing_id, user, EDITOR)
        drawings.confirm(db, drawing, db.get(Project, drawing.project_id), body, user)
        return build.drawing_detail(drawing)


@router.post("/drawings/{drawing_id}/reconstruct", status_code=202)
def reconstruct(drawing_id: str, user: CurrentUser) -> S.JobOut:
    """Rebuild the building this drawing belongs to, from all confirmed drawings of the project."""
    with transaction() as db:
        project_id = row_for(db, Drawing, drawing_id, user, EDITOR).project_id
    return reconstruct_project(project_id, user)


@router.post("/projects/{project_id}/reconstruct", status_code=202)
def reconstruct_project(project_id: str, user: CurrentUser) -> S.JobOut:
    """Rebuild the building from all confirmed drawings. Says at once what is missing."""
    with transaction() as db:
        project_for(db, project_id, user, EDITOR)
        drawings.sheets(db, project_id)  # says at once what is missing
        paused = newest(db, Job, Job.project_id == project_id, Job.workflow == "building",
                        Job.waiting_for == "drawing_review", Job.status == JobStatus.WAITING_FOR_USER)  # fmt: skip
        if paused is None:
            jobs.cancel_open(db, project_id, "building")
        else:
            jobs.answered(paused)
        job = paused or jobs.create(db, project_id=project_id, workflow="building", user_id=user.id)
        db.flush()
        db.refresh(job)
        out = build.job(job)
    jobs.enqueue(out.job_id, {"retry": True} if paused else None)
    return out


def _start(db, drawing: Drawing, user_id: str) -> Job:
    drawing.status, drawing.error = "READING", None
    job = jobs.create(db, project_id=drawing.project_id, workflow="analysis", user_id=user_id, subject_id=drawing.id)
    db.refresh(job)
    return job

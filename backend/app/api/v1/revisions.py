"""Change requests and going back to earlier versions."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from backend.app import schemas as S
from backend.app.core.exceptions import AppError, Conflict
from backend.app.database import transaction
from backend.app.dependencies import CurrentUser
from backend.app.models import DesignConcept, Revision
from backend.app.repositories.lookup import project_for, row_for
from backend.app.schemas import build
from backend.app.services import audit, concepts, jobs
from revision_engine.version_manager import VersionError, rollback_target
from shared.enums import ProjectRole

router = APIRouter(tags=["revisions"])
EDITOR = ProjectRole.EDITOR


@router.post("/revisions", status_code=202)
def create(body: S.RevisionIn, user: CurrentUser) -> S.RevisionOut:
    """Ask for a change, in words, as structured edits, or both. Nothing changes until it is accepted."""
    if not body.text and not body.changes:
        raise AppError("Say what should change.", "NO_CHANGE")
    changes = [c.model_dump(mode="json") for c in body.changes]
    words = body.text or f"{len(changes)} change{'s' if len(changes) != 1 else ''} from the editor"
    return _start(body.concept_id, user, "CHANGE", words, {"text": body.text, "changes": changes})


@router.post("/revisions/rollback", status_code=202)
def rollback(body: S.RollbackIn, user: CurrentUser) -> S.RevisionOut:
    """Make a new version from an earlier one. The versions in between are kept."""
    with transaction() as db:
        now = row_for(db, DesignConcept, body.concept_id, user, EDITOR)
        family = {c.id: c for c in db.scalars(select(DesignConcept).where(DesignConcept.project_id == now.project_id))}
        try:
            rollback_target(now.id, body.target_id, {i: c.parent_id for i, c in family.items()},
                            {i for i, c in family.items() if c.status == "APPROVED"})  # fmt: skip
        except VersionError as exc:
            raise AppError(str(exc), "ROLLBACK_REFUSED") from exc
        words = f"Go back to version {family[body.target_id].version}"
    return _start(body.concept_id, user, "ROLLBACK", words, {"rollback_to": body.target_id})


def _start(concept_id: str, user, kind: str, words: str, request: dict) -> S.RevisionOut:
    with transaction() as db:
        parent = row_for(db, DesignConcept, concept_id, user, EDITOR)
        if parent.status != "APPROVED":
            raise Conflict("Only an approved concept can be revised.", "CONCEPT_NOT_APPROVED")
        if concepts.building_of(db, parent)[0].status != "APPROVED":
            raise Conflict("The building has changed since this concept was made. Generate concepts for the new version.")
        row = Revision(project_id=parent.project_id, parent_version=parent.id, change_request=words, kind=kind,
                       created_by=user.id)  # fmt: skip
        db.add(row)
        db.flush()
        job = jobs.create(db, project_id=row.project_id, workflow="revision", user_id=user.id, subject_id=row.id, request=request)
        audit.record(db, "revision.requested", user_id=user.id, project_id=row.project_id, entity_type="revision",
                     entity_id=row.id, kind=kind, request=words)  # fmt: skip
        db.refresh(row)
        db.refresh(job)
        out = build.revision(db, row)
    jobs.enqueue(out.job.job_id)
    return out


@router.get("/projects/{project_id}/revisions")
def list_all(project_id: str, user: CurrentUser) -> list[S.RevisionOut]:
    """Newest first."""
    with transaction() as db:
        project_for(db, project_id, user)
        rows = db.scalars(select(Revision).where(Revision.project_id == project_id).order_by(Revision.created_at.desc()).limit(100))
        return [build.revision(db, r) for r in rows]


@router.get("/revisions/{revision_id}")
def get(revision_id: str, user: CurrentUser) -> S.RevisionOut:
    """One change request: what was understood, what changed and what stayed the same."""
    with transaction() as db:
        return build.revision(db, row_for(db, Revision, revision_id, user))


@router.post("/revisions/{revision_id}/accept", status_code=202)
def accept(revision_id: str, body: S.ApproveConcept, user: CurrentUser) -> S.RevisionOut:
    """Approve the changed design and build its model."""
    with transaction() as db:
        row, waiting = _ready(db, revision_id, user)
        concepts.approve(db, db.get(DesignConcept, row.result_version), user, body.accepted_assumptions, body.note)
        row.status = "ACCEPTED"
        jobs.answered(waiting)
        db.flush()
        out = build.revision(db, row)
    jobs.enqueue(waiting.id, {"accepted": True})
    return out


@router.post("/revisions/{revision_id}/discard")
def discard(revision_id: str, body: S.DecisionIn, user: CurrentUser) -> S.RevisionOut:
    """Drop the changed design. The current version stays."""
    with transaction() as db:
        row, waiting = _ready(db, revision_id, user)
        concepts.reject(db, db.get(DesignConcept, row.result_version), user, body.note)
        row.status = "DISCARDED"
        jobs.answered(waiting)
        db.flush()
        out = build.revision(db, row)
    jobs.enqueue(waiting.id, {"accepted": False})
    return out


def _ready(db, revision_id: str, user):
    row = row_for(db, Revision, revision_id, user, EDITOR)
    waiting = jobs.waiting(db, row.id, "revision_review")
    if row.status != "READY" or waiting is None:
        raise Conflict("This change is not waiting for a decision.")
    return row, waiting

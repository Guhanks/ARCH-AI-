"""Generate, check and approve exterior concepts."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from adaptability_engine import check_concept
from backend.app import schemas as S
from backend.app.core.exceptions import Conflict
from backend.app.database import transaction
from backend.app.dependencies import CurrentUser
from backend.app.models import BuildingVersion, DesignConcept
from backend.app.repositories.lookup import project_for, row_for
from backend.app.schemas import build
from backend.app.services import concepts, jobs
from shared.contracts.validation import GateReport
from shared.enums import ProjectRole

router = APIRouter(tags=["concepts"])
EDITOR = ProjectRole.EDITOR


@router.post("/concepts/generate", status_code=202)
def generate(body: S.ConceptsIn, user: CurrentUser) -> S.JobOut:
    """Design exteriors for an approved building. Every design is checked before it is shown."""
    with transaction() as db:
        version = row_for(db, BuildingVersion, body.building_id, user, EDITOR)
        if version.status != "APPROVED":
            raise Conflict("Approve the building before designing its exterior.", "BUILDING_NOT_APPROVED")
        job = jobs.create(
            db, project_id=version.project_id, workflow="concept", user_id=user.id, subject_id=version.id,
            request={"building_version_id": version.id, "preferences": body.preferences.model_dump(mode="json")},
        )  # fmt: skip
        db.refresh(job)
        out = build.job(job)
    jobs.enqueue(out.job_id)
    return out


@router.get("/projects/{project_id}/concepts")
def list_all(project_id: str, user: CurrentUser) -> list[S.ConceptOut]:
    """Newest first."""
    with transaction() as db:
        project_for(db, project_id, user)
        rows = db.scalars(select(DesignConcept).where(DesignConcept.project_id == project_id).order_by(DesignConcept.version.desc()))
        return [build.concept(db, c) for c in rows]


@router.get("/concepts/{concept_id}")
def get(concept_id: str, user: CurrentUser) -> S.ConceptDetail:
    """One design with its check report, assumptions and sources."""
    with transaction() as db:
        return build.concept_detail(db, row_for(db, DesignConcept, concept_id, user))


@router.post("/concepts/{concept_id}/adaptability")
def check(concept_id: str, user: CurrentUser) -> GateReport:
    """Run the independent check again and keep the report."""
    with transaction() as db:
        row = row_for(db, DesignConcept, concept_id, user, EDITOR)
        version, uabm = concepts.building_of(db, row)
        report = check_concept(uabm, concepts.load(row), version.version)
        concepts.save_report(db, row, report)
        return report


@router.post("/concepts/{concept_id}/approve")
def approve(concept_id: str, body: S.ApproveConcept, user: CurrentUser) -> S.ConceptDetail:
    """Approve a design that passed the check. Every open assumption must be accepted by name."""
    with transaction() as db:
        row = row_for(db, DesignConcept, concept_id, user, EDITOR)
        if jobs.waiting_revision(db, row.id):
            raise Conflict("This is the result of a change request. Accept or discard it there.")
        concepts.approve(db, row, user, body.accepted_assumptions, body.note)
        return build.concept_detail(db, row)


@router.post("/concepts/{concept_id}/reject")
def reject(concept_id: str, body: S.DecisionIn, user: CurrentUser) -> S.ConceptDetail:
    """Turn a design down. It stays in the history."""
    with transaction() as db:
        row = row_for(db, DesignConcept, concept_id, user, EDITOR)
        if jobs.waiting_revision(db, row.id):
            raise Conflict("This is the result of a change request. Accept or discard it there.")
        concepts.reject(db, row, user, body.note)
        return build.concept_detail(db, row)

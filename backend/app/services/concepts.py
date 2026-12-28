"""Exterior concepts: storing, checking and approving."""

from __future__ import annotations

from sqlalchemy.orm import Session

from adaptability_engine import check_concept
from backend.app.core.exceptions import Blocked, Conflict
from backend.app.models import AdaptabilityReport, BuildingVersion, DesignConcept, FacadeComponentRow, Material, User
from backend.app.repositories.lookup import newest, next_version
from backend.app.services import audit
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.validation import GateReport
from shared.enums import ApprovalStatus, GateOutcome


def load(row: DesignConcept) -> ExteriorConcept:
    return ExteriorConcept.model_validate(row.concept)


def building_of(db: Session, row: DesignConcept) -> tuple[BuildingVersion, UABM]:
    version = db.get(BuildingVersion, row.building_version_id)
    return version, UABM.model_validate(version.uabm)


def store(
    db: Session, *, version: BuildingVersion, concept: ExteriorConcept, report: GateReport, user_id: str,
    parent_id: str | None = None,
) -> DesignConcept:  # fmt: skip
    """Safe to repeat: a retried task finds the concept it already stored."""
    row = db.get(DesignConcept, concept.concept_id)
    if row:
        return row
    row = DesignConcept(
        id=concept.concept_id, project_id=version.project_id, building_version_id=version.id, parent_id=parent_id,
        version=next_version(db, DesignConcept, version.project_id), name=concept.name, style=concept.style,
        status="PROPOSED", outcome=report.outcome, generator=concept.generator.kind,
        generator_model=concept.generator.model, prompt_version=concept.generator.prompt_version,
        concept=concept.model_dump(mode="json"), created_by=user_id,
    )  # fmt: skip
    db.add(row)
    db.flush()
    db.add_all(
        FacadeComponentRow(concept_id=row.id, object_id=k.component_id, component_type=k.component_type,
                           source_id=k.host_opening_id or k.facade_id, geometry_spec=k.model_dump(mode="json"))
        for k in concept.components
    )  # fmt: skip
    db.add_all(
        FacadeComponentRow(concept_id=row.id, object_id=e.element_id, component_type=e.component_type,
                           source_id=next(iter(e.source_ids), e.group), geometry_spec=e.model_dump(mode="json"))
        for e in concept.elements
    )  # fmt: skip
    db.add_all(
        Material(concept_id=row.id, object_id=m.material_id, name=m.name, properties=m.model_dump(mode="json"))
        for m in concept.materials
    )
    save_report(db, row, report)
    audit.record(db, "concept.created", user_id=user_id, project_id=row.project_id, entity_type="concept",
                 entity_id=row.id, version=row.version, outcome=report.outcome.value, generator=row.generator)  # fmt: skip
    return row


def save_report(db: Session, row: DesignConcept, report: GateReport) -> None:
    db.add(AdaptabilityReport(concept_id=row.id, status=report.outcome, score=report.score,
                              findings=report.model_dump(mode="json")))  # fmt: skip
    row.outcome = report.outcome


def latest_report(db: Session, concept_id: str) -> AdaptabilityReport | None:
    return newest(db, AdaptabilityReport, AdaptabilityReport.concept_id == concept_id)


def approve(db: Session, row: DesignConcept, user: User, accepted: list[str], note: str) -> DesignConcept:
    """Freeze a concept. The person accepts its assumptions; the checker has the last word."""
    if row.status != "PROPOSED":
        raise Conflict(f"This concept is already {row.status.lower()}.")
    version, uabm = building_of(db, row)
    if version.status != "APPROVED":
        raise Conflict("The building has changed since this concept was made. Generate concepts for the new version.")
    concept = load(row)
    # Accepted for this design now, or carried over word for word from the version it was made from.
    open_ones = [a for a in concept.assumptions
                 if a.critical and a.assumption_id not in accepted and a.approval_status is not ApprovalStatus.APPROVED]  # fmt: skip
    if open_ones:
        raise Blocked("Accept the open assumptions first, or change the design.", "ASSUMPTIONS_OPEN",
                      [a.model_dump(mode="json") for a in open_ones])  # fmt: skip
    for a in concept.assumptions:
        if a.assumption_id in accepted:
            a.approval_status = ApprovalStatus.APPROVED
    report = check_concept(uabm, concept, version.version)
    save_report(db, row, report)
    if report.outcome is not GateOutcome.APPROVED:
        raise Blocked("The adaptability check did not pass, so this concept cannot be approved.", "ADAPTABILITY_FAILED",
                      report.model_dump(mode="json"))  # fmt: skip
    row.concept = concept.model_dump(mode="json")
    db.flush()
    row.status = "APPROVED"
    audit.decide(db, project_id=row.project_id, entity_type="concept", entity_id=row.id, reviewer=user.id,
                 decision="APPROVED", note=note)  # fmt: skip
    return row


def reject(db: Session, row: DesignConcept, user: User, note: str) -> DesignConcept:
    if row.status != "PROPOSED":
        raise Conflict(f"This concept is already {row.status.lower()}.")
    row.status = "REJECTED"
    audit.decide(db, project_id=row.project_id, entity_type="concept", entity_id=row.id, reviewer=user.id,
                 decision="REJECTED", note=note)  # fmt: skip
    return row

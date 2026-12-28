"""Append-only record of who did what."""

from __future__ import annotations

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from backend.app.models import ApprovalRecord, AuditLog, Project


def record(
    db: Session, action: str, *, user_id: str | None, project_id: str | None = None, entity_type: str | None = None,
    entity_id: str | None = None, **detail,
) -> None:  # fmt: skip
    db.add(
        AuditLog(user_id=user_id, project_id=project_id, action=action, entity_type=entity_type, entity_id=entity_id,
                 detail=detail)
    )  # fmt: skip
    if project_id:  # the project list shows and sorts by the last activity
        db.execute(update(Project).where(Project.id == project_id).values(updated_at=func.now()))


def decide(
    db: Session, *, project_id: str, entity_type: str, entity_id: str, reviewer: str, decision: str, note: str = ""
) -> None:
    db.add(
        ApprovalRecord(project_id=project_id, entity_type=entity_type, entity_id=entity_id, reviewer=reviewer,
                       decision=decision, note=note)
    )  # fmt: skip
    record(db, f"{entity_type}.{decision.lower()}", user_id=reviewer, project_id=project_id, entity_type=entity_type,
           entity_id=entity_id, note=note)  # fmt: skip

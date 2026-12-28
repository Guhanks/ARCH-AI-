"""Fetch rows and check access to the project they belong to."""

from __future__ import annotations

from typing import TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import Forbidden, NotFound
from backend.app.core.permissions import allows
from backend.app.models import Base, Project, ProjectMember, User
from shared.enums import ProjectRole

T = TypeVar("T", bound=Base)
NAMES = {
    "Drawing": "drawing", "BuildingVersion": "building version", "DesignConcept": "concept", "GeometryModel": "model",
    "RenderJob": "render", "RenderAsset": "image", "Export": "export", "Revision": "revision", "Job": "job",
}  # fmt: skip


def role_of(db: Session, project_id: str, user_id: str) -> str | None:
    member = db.get(ProjectMember, (project_id, user_id))
    return member.role if member else None


def project_for(db: Session, project_id: str, user: User, needed: ProjectRole = ProjectRole.VIEWER) -> Project:
    """A project the user cannot see looks exactly like one that does not exist."""
    project = db.get(Project, project_id)
    role = role_of(db, project_id, user.id) if project else None
    if project is None or role is None:
        raise NotFound("That project does not exist, or you do not have access to it.")
    if not allows(role, needed):
        raise Forbidden(f"You need the {needed.value.lower()} role in this project to do that.")
    return project


def row_for(db: Session, model: type[T], row_id: str, user: User, needed: ProjectRole = ProjectRole.VIEWER) -> T:
    """Fetch a row that has a ``project_id`` and check the user's role in that project."""
    row = db.get(model, row_id)
    name = NAMES.get(model.__name__, "item")
    if row is None or role_of(db, row.project_id, user.id) is None:
        raise NotFound(f"That {name} does not exist, or you do not have access to it.")
    project_for(db, row.project_id, user, needed)
    return row


def newest(db: Session, model: type[T], *conditions) -> T | None:
    return db.scalars(select(model).where(*conditions).order_by(model.created_at.desc()).limit(1)).first()


def next_version(db: Session, model: type[T], project_id: str) -> int:
    """The project row is locked so two people cannot take the same number."""
    db.execute(select(Project.id).where(Project.id == project_id).with_for_update())
    return (db.scalar(select(func.max(model.version)).where(model.project_id == project_id)) or 0) + 1

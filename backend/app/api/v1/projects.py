"""Projects, their members and their history."""

from __future__ import annotations

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from backend.app import schemas as S
from backend.app.core.exceptions import Conflict, NotFound
from backend.app.database import transaction
from backend.app.dependencies import CurrentUser
from backend.app.models import AuditLog, Job, Project, ProjectMember, User
from backend.app.repositories.lookup import newest, project_for, role_of
from backend.app.schemas import build
from backend.app.services import audit, jobs, overview
from shared.enums import ProjectRole

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", status_code=201)
def create(body: S.ProjectIn, user: CurrentUser) -> S.ProjectOut:
    """Start a project. Whoever makes it becomes its owner."""
    with transaction() as db:
        project = Project(name=body.name, type=body.type, allow_ai=body.allow_ai, created_by=user.id)
        db.add(project)
        db.flush()
        db.add(ProjectMember(project_id=project.id, user_id=user.id, role=ProjectRole.OWNER))
        audit.record(db, "project.created", user_id=user.id, project_id=project.id, name=body.name)
        db.refresh(project)
        return build.project(project, ProjectRole.OWNER)


@router.get("")
def list_all(user: CurrentUser, status: str = "ACTIVE") -> list[S.ProjectCard]:
    """Projects you belong to, last changed first."""
    with transaction() as db:
        rows = db.execute(
            select(Project, ProjectMember.role).join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == user.id, Project.status == status).order_by(Project.updated_at.desc()).limit(200)
        )  # fmt: skip
        out = []
        for project, role in rows:
            steps = overview.steps(db, project.id)
            now = overview.current(steps)
            work = newest(db, Job, Job.project_id == project.id, Job.status.in_(jobs.OPEN))
            out.append(
                S.ProjectCard(
                    **build.project(project, role).model_dump(), current_step=now.key, current_note=now.note,
                    done_steps=sum(s.state == "DONE" for s in steps), total_steps=len(steps),
                    open_job=build.job(work) if work else None,
                )
            )  # fmt: skip
        return out


@router.get("/{project_id}")
def get(project_id: str, user: CurrentUser) -> S.ProjectOut:
    """One project and your role in it."""
    with transaction() as db:
        project = project_for(db, project_id, user)
        return build.project(project, role_of(db, project_id, user.id))


@router.patch("/{project_id}")
def update(project_id: str, body: S.ProjectPatch, user: CurrentUser) -> S.ProjectOut:
    """Rename or archive a project, or allow AI in it. Owners only."""
    given = body.model_dump(exclude_unset=True)
    with transaction() as db:
        project = project_for(db, project_id, user, ProjectRole.OWNER)
        for name, value in given.items():
            if value is not None or name == "type":
                setattr(project, name, value)
        audit.record(db, "project.updated", user_id=user.id, project_id=project.id, **given)
        db.flush()
        db.refresh(project)
        return build.project(project, ProjectRole.OWNER)


@router.get("/{project_id}/steps")
def steps(project_id: str, user: CurrentUser) -> list[S.Step]:
    """How far the project is, step by step."""
    with transaction() as db:
        project_for(db, project_id, user)
        return overview.steps(db, project_id)


@router.get("/{project_id}/activity")
def activity(project_id: str, user: CurrentUser, limit: int = Query(50, ge=1, le=200), before: int | None = None) -> list[S.ActivityOut]:
    """Who did what and when, newest first."""
    with transaction() as db:
        project_for(db, project_id, user)
        query = select(AuditLog, User.name).outerjoin(User, User.id == AuditLog.user_id).where(AuditLog.project_id == project_id)
        if before:
            query = query.where(AuditLog.id < before)
        return [
            S.ActivityOut(id=a.id, action=a.action, user=name, entity_type=a.entity_type, entity_id=a.entity_id,
                          detail=a.detail, timestamp=a.timestamp)
            for a, name in db.execute(query.order_by(AuditLog.id.desc()).limit(limit))
        ]  # fmt: skip


@router.get("/{project_id}/members")
def members(project_id: str, user: CurrentUser) -> list[S.MemberOut]:
    """Everyone in the project and their roles."""
    with transaction() as db:
        project_for(db, project_id, user)
        return _members(db, project_id)


@router.put("/{project_id}/members")
def set_member(project_id: str, body: S.MemberIn, user: CurrentUser) -> list[S.MemberOut]:
    """Add someone who has an account, or change their role. Owners only."""
    with transaction() as db:
        project_for(db, project_id, user, ProjectRole.OWNER)
        person = db.scalars(select(User).where(func.lower(User.email) == body.email.lower())).first()
        if person is None:
            raise NotFound("Nobody has an account with that email address yet.")
        member = db.get(ProjectMember, (project_id, person.id))
        if member and member.role == ProjectRole.OWNER and body.role != ProjectRole.OWNER:
            _keep_an_owner(db, project_id)
        if member:
            member.role = body.role
        else:
            db.add(ProjectMember(project_id=project_id, user_id=person.id, role=body.role))
        audit.record(db, "member.set", user_id=user.id, project_id=project_id, entity_type="user", entity_id=person.id,
                     role=body.role)  # fmt: skip
        db.flush()
        return _members(db, project_id)


@router.delete("/{project_id}/members/{user_id}")
def remove_member(project_id: str, user_id: str, user: CurrentUser) -> list[S.MemberOut]:
    """Take someone out of the project. One owner always remains."""
    with transaction() as db:
        project_for(db, project_id, user, ProjectRole.OWNER)
        member = db.get(ProjectMember, (project_id, user_id))
        if member is None:
            raise NotFound("That person is not in this project.")
        if member.role == ProjectRole.OWNER:
            _keep_an_owner(db, project_id)
        db.delete(member)
        audit.record(db, "member.removed", user_id=user.id, project_id=project_id, entity_type="user", entity_id=user_id)
        db.flush()
        return _members(db, project_id)


def _members(db, project_id: str) -> list[S.MemberOut]:
    rows = db.execute(
        select(User.id, User.name, User.email, ProjectMember.role).join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id).order_by(User.name)
    )  # fmt: skip
    return [S.MemberOut(user_id=i, name=n, email=e, role=r) for i, n, e, r in rows]


def _keep_an_owner(db, project_id: str) -> None:
    owners = db.scalar(
        select(func.count()).select_from(ProjectMember).where(ProjectMember.project_id == project_id, ProjectMember.role == ProjectRole.OWNER)
    )
    if owners <= 1:
        raise Conflict("A project needs at least one owner.")

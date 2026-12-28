"""Review and correct the reconstructed building: geometry, orientation, heights and site."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from architecture_engine.classification import classify as classify_building
from architecture_engine.multifloor.heights import apply_heights, suggestions
from architecture_engine.orientation import apply_to_facades
from architecture_engine.orientation import confirm as confirm_orientation
from backend.app import schemas as S
from backend.app.core.exceptions import AppError
from backend.app.database import transaction
from backend.app.dependencies import CurrentUser
from backend.app.models import BuildingVersion
from backend.app.repositories.lookup import project_for, row_for
from backend.app.schemas import build
from backend.app.services import jobs, versions
from drawing_engine.reconstruction.edits import EditRefused, apply_edits
from shared.contracts.building import UABM, BuildingInfo, SiteInformation
from shared.contracts.edits import HeightInput
from shared.contracts.orientation import OrientationConfirmation
from shared.enums import ProjectRole

router = APIRouter(tags=["building"])
EDITOR = ProjectRole.EDITOR


@router.get("/projects/{project_id}/buildings")
def list_all(project_id: str, user: CurrentUser) -> list[S.BuildingOut]:
    """Newest first."""
    with transaction() as db:
        project_for(db, project_id, user)
        rows = db.scalars(select(BuildingVersion).where(BuildingVersion.project_id == project_id).order_by(BuildingVersion.version.desc()))
        return [build.building(b) for b in rows]


@router.get("/buildings/{building_id}")
def get(building_id: str, user: CurrentUser) -> S.BuildingDetail:
    """One building version with its facades, open points and what may be done next."""
    with transaction() as db:
        return build.building_detail(row_for(db, BuildingVersion, building_id, user))


@router.get("/buildings/{building_id}/geometry")
def geometry(building_id: str, user: CurrentUser) -> UABM:
    """The whole building model (UABM) of one version."""
    with transaction() as db:
        return versions.load(row_for(db, BuildingVersion, building_id, user))


@router.post("/buildings/{building_id}/classify")
def classify(building_id: str, user: CurrentUser) -> BuildingInfo:
    """Work out the outline, wings and complexity again from the geometry. Nothing is saved."""
    with transaction() as db:
        return classify_building(versions.load(row_for(db, BuildingVersion, building_id, user)))


@router.post("/buildings/{building_id}/edits")
def edit(building_id: str, body: S.EditsIn, user: CurrentUser) -> S.BuildingDetail:
    """Correct walls, openings and rooms. All edits apply, or none does."""
    with transaction() as db:
        version = row_for(db, BuildingVersion, building_id, user, EDITOR)
        try:
            changed = apply_edits(versions.load(version), body.edits, user.name)
        except EditRefused as exc:
            raise AppError(str(exc), "EDIT_REFUSED") from exc
        saved = versions.change(db, version, changed, user, "building.edited",
                                edits=[e.model_dump(mode="json", exclude_none=True) for e in body.edits])  # fmt: skip
        return _detail(db, saved)


@router.get("/buildings/{building_id}/height-suggestions")
def height_suggestions(building_id: str, user: CurrentUser) -> HeightInput:
    """Common values to start from. They count only after a person sends them back."""
    with transaction() as db:
        return suggestions(versions.load(row_for(db, BuildingVersion, building_id, user)))


@router.put("/buildings/{building_id}/heights")
def set_heights(building_id: str, body: HeightInput, user: CurrentUser) -> S.BuildingDetail:
    """Confirm floor heights, sills and heads. Saves a new version."""
    with transaction() as db:
        version = row_for(db, BuildingVersion, building_id, user, EDITOR)
        try:
            changed = apply_heights(versions.load(version), body, user.name)
        except ValueError as exc:
            raise AppError(str(exc), "HEIGHTS_REFUSED") from exc
        saved = versions.change(db, version, changed, user, "building.heights", heights=body.model_dump(mode="json", exclude_none=True))
        return _detail(db, saved)


@router.put("/buildings/{building_id}/site")
def set_site(building_id: str, body: S.SiteIn, user: CurrentUser) -> S.BuildingDetail:
    """Set the building type and what is known about the site. Saves a new version."""
    with transaction() as db:
        version = row_for(db, BuildingVersion, building_id, user, EDITOR)
        u = versions.load(version)
        u.site = SiteInformation(**body.model_dump(exclude={"building_type"}))
        if body.building_type is not None:
            u.building.building_type = body.building_type
        return _detail(db, versions.change(db, version, u, user, "building.site"))


@router.get("/orientation/{building_id}")
def orientation(building_id: str, user: CurrentUser) -> S.OrientationOut:
    """North, front, and the evidence for them."""
    with transaction() as db:
        version = row_for(db, BuildingVersion, building_id, user)
        return S.OrientationOut(building_id=version.id, status=version.status, record=versions.load(version).orientation)


@router.patch("/orientation/{building_id}/confirm")
def set_orientation(building_id: str, body: OrientationConfirmation, user: CurrentUser) -> S.BuildingDetail:
    """Confirm north and the front, or say that north is not known. Saves a new version."""
    with transaction() as db:
        version = row_for(db, BuildingVersion, building_id, user, EDITOR)
        u = versions.load(version)
        if body.front_facade_id and u.facade(body.front_facade_id) is None:
            raise AppError("That facade does not exist.", "UNKNOWN_FACADE")
        u.orientation = confirm_orientation(u.orientation, body, user.name)
        apply_to_facades(u)
        saved = versions.change(db, version, u, user, "building.orientation", given=body.model_dump(mode="json", exclude_none=True))
        return _detail(db, saved)


@router.post("/buildings/{building_id}/approve")
def approve(building_id: str, body: S.DecisionIn, user: CurrentUser) -> S.BuildingDetail:
    """Freeze this version. Design work always starts from an approved version."""
    with transaction() as db:
        version = row_for(db, BuildingVersion, building_id, user, EDITOR)
        versions.approve(db, version, user, body.note)
        waiting = jobs.waiting(db, version.id, "geometry_review")
        if waiting:
            jobs.answered(waiting)
        out = _detail(db, version)
    if waiting:
        jobs.enqueue(waiting.id, {"approved": True})
    return out


def _detail(db, version: BuildingVersion) -> S.BuildingDetail:
    db.flush()
    db.refresh(version)
    return build.building_detail(version)

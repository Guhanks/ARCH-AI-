"""Building versions: drafts, corrections and approval."""

from __future__ import annotations

from geoalchemy2.shape import from_shape
from shapely.geometry import LineString, MultiPolygon, Point
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from architecture_engine.interpret import interpret
from architecture_engine.massing import cover_rectangles
from architecture_engine.multifloor import missing_vertical
from backend.app.core.exceptions import Blocked, Conflict
from backend.app.models import (
    BuildingVersion,
    BuildingWing,
    FacadeSegment,
    Floor,
    Opening,
    OrientationRow,
    Room,
    User,
    Wall,
)
from backend.app.repositories.lookup import next_version
from backend.app.services import audit
from shared.contracts.building import UABM
from shared.contracts.common import Issue
from shared.enums import OrientationStatus, Severity
from shared.plan_geometry import polygons, to_shapely, union_of, wall_line


def load(version: BuildingVersion) -> UABM:
    return UABM.model_validate(version.uabm)


def create_draft(
    db: Session, *, project_id: str, uabm: UABM, user_id: str, reason: str, parent: str | None = None,
    version_id: str | None = None,
) -> BuildingVersion:  # fmt: skip
    number = next_version(db, BuildingVersion, project_id)
    uabm.metadata.revision = number
    version = BuildingVersion(
        project_id=project_id, version=number, parent_version=parent, reason=reason, created_by=user_id,
        uabm=uabm.model_dump(mode="json"), status="DRAFT",
    )  # fmt: skip
    if version_id:
        version.id = version_id
    db.add(version)
    db.flush()
    _write_tables(db, version, uabm)
    audit.record(db, "building.created", user_id=user_id, project_id=project_id, entity_type="building",
                 entity_id=version.id, version=number, reason=reason)  # fmt: skip
    return version


def change(db: Session, version: BuildingVersion, uabm: UABM, user: User, action: str, **detail) -> BuildingVersion:
    """Save a correction. A draft is updated; an approved version gets a new draft as its child."""
    interpret(uabm)
    if version.status != "DRAFT":
        open_draft = db.scalars(
            select(BuildingVersion).where(
                BuildingVersion.project_id == version.project_id, BuildingVersion.status == "DRAFT"
            )
        ).first()
        if open_draft:
            raise Conflict("There is already a newer draft of this building. Continue with that one.")
        return create_draft(db, project_id=version.project_id, uabm=uabm, user_id=user.id, parent=version.id,
                            reason=f"Correction of version {version.version}")  # fmt: skip
    version.uabm = uabm.model_dump(mode="json")
    _write_tables(db, version, uabm)
    audit.record(db, action, user_id=user.id, project_id=version.project_id, entity_type="building",
                 entity_id=version.id, **detail)  # fmt: skip
    return version


def blockers(uabm: UABM) -> list[Issue]:
    """Everything that has to be settled before this building may be used for design."""
    out = [i for i in uabm.issues if i.needs_user and i.severity in (Severity.ERROR, Severity.CRITICAL)]
    out += [
        Issue(code="HEIGHT_UNKNOWN", severity=Severity.ERROR, message=f"{m} is missing.", needs_user=True)
        for m in missing_vertical(uabm)
    ]
    o = uabm.orientation
    stated_unknown = any(a.assumption_id == "A-NORTH" for a in o.assumptions)
    if o.status is OrientationStatus.CONFLICTED:
        out.append(_need("NORTH_CONFLICT", "The north arrows disagree. Set north yourself."))
    elif not o.north_known and not stated_unknown:
        out.append(_need("NORTH_UNKNOWN", "Set north, or say that it is not known."))
    if not o.front_known:
        out.append(_need("FRONT_UNKNOWN", "Say which side is the front."))
    return out


def approve(db: Session, version: BuildingVersion, user: User, note: str) -> BuildingVersion:
    if version.status != "DRAFT":
        raise Conflict("Only a draft can be approved.")
    uabm = load(version)
    open_points = blockers(uabm)
    if open_points:
        raise Blocked("The building cannot be approved yet.", "BUILDING_INCOMPLETE",
                      [i.model_dump(mode="json") for i in open_points])  # fmt: skip
    accepted = []
    for i in uabm.issues:
        if i.needs_user:  # warnings on screen when the reviewer approved
            i.needs_user, i.resolved_by = False, user.name
            accepted.append(i.code)
    for old in db.scalars(
        select(BuildingVersion).where(BuildingVersion.project_id == version.project_id, BuildingVersion.status == "APPROVED")
    ):
        old.status = "SUPERSEDED"
    db.flush()
    version.uabm = uabm.model_dump(mode="json")
    version.status = "APPROVED"
    audit.decide(db, project_id=version.project_id, entity_type="building", entity_id=version.id, reviewer=user.id,
                 decision="APPROVED", note=note or f"Accepted: {', '.join(sorted(set(accepted))) or 'no open points'}")  # fmt: skip
    return version


def _need(code: str, message: str) -> Issue:
    return Issue(code=code, severity=Severity.ERROR, message=message, needs_user=True)


def _write_tables(db: Session, version: BuildingVersion, u: UABM) -> None:
    """Write the queryable copy of the building, replacing the previous copy of this draft."""
    for table in (Floor, OrientationRow, BuildingWing, FacadeSegment):
        db.execute(delete(table).where(table.building_version_id == version.id))
    for f in u.floors:
        level = u.vertical.level(f.floor_id)
        body = union_of(f.footprint)
        floor = Floor(
            building_version_id=version.id, object_id=f.floor_id, name=f.name, floor_level=f.level_index,
            elevation=level.elevation.value if level else None,
            geometry=from_shape(MultiPolygon(polygons(body)), srid=0) if not body.is_empty else None,
        )  # fmt: skip
        db.add(floor)
        db.flush()
        db.add_all(
            Room(floor_id=floor.id, object_id=r.room_id, label=r.label, room_type=r.room_type, area=r.area,
                 geometry=from_shape(to_shapely(r.boundary), srid=0))
            for r in f.rooms
        )  # fmt: skip
        walls = {
            w.wall_id: Wall(floor_id=floor.id, object_id=w.wall_id, type=w.wall_type, thickness=w.thickness,
                            origin_type=w.provenance.origin_type, confidence=w.provenance.confidence,
                            geometry=from_shape(wall_line(w), srid=0))
            for w in f.walls
        }  # fmt: skip
        db.add_all(walls.values())
        db.flush()
        db.add_all(
            Opening(wall_id=walls[o.wall_id].id, object_id=o.opening_id, type=o.opening_type, tag=o.tag, width=o.width,
                    sill=o.sill_height.value, head=o.head_height.value, geometry=from_shape(Point(o.center), srid=0))
            for o in f.openings
        )  # fmt: skip
        for poly in polygons(body):
            for wing in cover_rectangles(poly) or [poly]:
                db.add(BuildingWing(building_version_id=version.id, floor_object_id=f.floor_id,
                                    geometry=from_shape(wing, srid=0)))  # fmt: skip
    o = u.orientation
    db.add(OrientationRow(building_version_id=version.id, north_angle=o.north_angle, front_direction=o.front_direction,
                          source=o.source, status=o.status, front_status=o.front_status))  # fmt: skip
    db.add_all(
        FacadeSegment(building_version_id=version.id, object_id=f.facade_id, side=f.side, orientation=f.compass,
                      outward_angle=f.outward_angle, geometry=from_shape(LineString(f.path), srid=0))
        for f in u.facades
    )  # fmt: skip
    db.flush()

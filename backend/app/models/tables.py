"""All tables: the 24 in section 18 of the specification, plus project members, jobs and exports.

``building_versions.uabm``, ``design_concepts.concept`` and ``geometry_models.manifest``
hold the authoritative documents. The floor, wall, room, opening and facade tables are
written from them in the same transaction, so the geometry can be queried with PostGIS.
"""

from __future__ import annotations

from datetime import datetime

from geoalchemy2 import Geometry
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.models.base import Base, Json, Key, Stamped, ref


# -- people and projects ------------------------------------------------------
class User(Base, Stamped):
    __tablename__ = "users"
    id: Mapped[Key]
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="USER")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Project(Base, Stamped):
    __tablename__ = "projects"
    id: Mapped[Key]
    name: Mapped[str] = mapped_column(String(160))
    type: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")
    allow_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = ref("users.id")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ProjectMember(Base):
    __tablename__ = "project_members"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(20))


class ProjectFile(Base, Stamped):
    """An uploaded original. Never changed after upload."""

    __tablename__ = "project_files"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    path: Mapped[str] = mapped_column(String(300))
    file_name: Mapped[str] = mapped_column(String(255))
    file_type: Mapped[str] = mapped_column(String(20))
    checksum: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[str] = ref("users.id")


class Drawing(Base, Stamped):
    """One drawing to read: a DXF file, an image, or one page of a PDF."""

    __tablename__ = "drawings"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    file_id: Mapped[str] = ref("project_files.id")
    page: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String(255))
    drawing_type: Mapped[str | None] = mapped_column(String(30))
    scale: Mapped[float | None] = mapped_column(Float)
    scale_status: Mapped[str | None] = mapped_column(String(20))
    units: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30), default="UPLOADED")
    included: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str | None] = mapped_column(Text)
    primitives_path: Mapped[str | None] = mapped_column(String(300))
    preview_path: Mapped[str | None] = mapped_column(String(300))
    analysis: Mapped[dict | None] = mapped_column(JSONB)
    confirmation: Mapped[dict | None] = mapped_column(JSONB)
    file: Mapped[ProjectFile] = relationship(lazy="joined")


# -- building -----------------------------------------------------------------
class BuildingVersion(Base, Stamped):
    __tablename__ = "building_versions"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    version: Mapped[int] = mapped_column(Integer)
    parent_version: Mapped[str | None] = ref("building_versions.id", nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="DRAFT")
    reason: Mapped[str] = mapped_column(Text, default="")
    uabm: Mapped[Json]
    created_by: Mapped[str] = ref("users.id")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (UniqueConstraint("project_id", "version"),)


class Floor(Base):
    __tablename__ = "floors"
    id: Mapped[Key]
    building_version_id: Mapped[str] = ref("building_versions.id", cascade=True)
    object_id: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(60))
    floor_level: Mapped[int] = mapped_column(Integer)
    elevation: Mapped[float | None] = mapped_column(Float)
    geometry: Mapped[object | None] = mapped_column(Geometry("MULTIPOLYGON", srid=0))


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[Key]
    floor_id: Mapped[str] = ref("floors.id", cascade=True)
    object_id: Mapped[str] = mapped_column(String(60))
    label: Mapped[str | None] = mapped_column(String(120))
    room_type: Mapped[str | None] = mapped_column(String(60))
    area: Mapped[float] = mapped_column(Float)
    geometry: Mapped[object] = mapped_column(Geometry("POLYGON", srid=0))


class Wall(Base):
    __tablename__ = "walls"
    id: Mapped[Key]
    floor_id: Mapped[str] = ref("floors.id", cascade=True)
    object_id: Mapped[str] = mapped_column(String(60))
    type: Mapped[str] = mapped_column(String(20))
    thickness: Mapped[float] = mapped_column(Float)
    origin_type: Mapped[str] = mapped_column(String(20))
    confidence: Mapped[float | None] = mapped_column(Float)
    geometry: Mapped[object] = mapped_column(Geometry("LINESTRING", srid=0))


class Opening(Base):
    __tablename__ = "openings"
    id: Mapped[Key]
    wall_id: Mapped[str] = ref("walls.id", cascade=True)
    object_id: Mapped[str] = mapped_column(String(60))
    type: Mapped[str] = mapped_column(String(20))
    tag: Mapped[str | None] = mapped_column(String(20))
    width: Mapped[float] = mapped_column(Float)
    sill: Mapped[float | None] = mapped_column(Float)
    head: Mapped[float | None] = mapped_column(Float)
    geometry: Mapped[object] = mapped_column(Geometry("POINT", srid=0))


class OrientationRow(Base, Stamped):
    __tablename__ = "orientation_records"
    id: Mapped[Key]
    building_version_id: Mapped[str] = ref("building_versions.id", cascade=True)
    north_angle: Mapped[float | None] = mapped_column(Float)
    front_direction: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20))
    front_status: Mapped[str] = mapped_column(String(20))


class BuildingWing(Base):
    __tablename__ = "building_wings"
    id: Mapped[Key]
    building_version_id: Mapped[str] = ref("building_versions.id", cascade=True)
    floor_object_id: Mapped[str] = mapped_column(String(60))
    geometry: Mapped[object] = mapped_column(Geometry("POLYGON", srid=0))


class FacadeSegment(Base):
    __tablename__ = "facade_segments"
    id: Mapped[Key]
    building_version_id: Mapped[str] = ref("building_versions.id", cascade=True)
    object_id: Mapped[str] = mapped_column(String(60))
    side: Mapped[str | None] = mapped_column(String(20))
    orientation: Mapped[str | None] = mapped_column(String(4))
    outward_angle: Mapped[float] = mapped_column(Float)
    geometry: Mapped[object] = mapped_column(Geometry("LINESTRING", srid=0))


# -- design -------------------------------------------------------------------
class DesignConcept(Base, Stamped):
    __tablename__ = "design_concepts"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    building_version_id: Mapped[str] = ref("building_versions.id")
    parent_id: Mapped[str | None] = ref("design_concepts.id", nullable=True)
    version: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(160))
    style: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="PROPOSED")
    outcome: Mapped[str | None] = mapped_column(String(30))
    generator: Mapped[str] = mapped_column(String(20))
    generator_model: Mapped[str | None] = mapped_column(String(80))
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    concept: Mapped[Json]
    created_by: Mapped[str] = ref("users.id")
    __table_args__ = (UniqueConstraint("project_id", "version"),)


class FacadeComponentRow(Base):
    __tablename__ = "facade_components"
    id: Mapped[Key]
    concept_id: Mapped[str] = ref("design_concepts.id", cascade=True)
    object_id: Mapped[str] = mapped_column(String(80))
    component_type: Mapped[str] = mapped_column(String(30))
    source_id: Mapped[str] = mapped_column(String(80))
    geometry_spec: Mapped[Json]


class AdaptabilityReport(Base, Stamped):
    __tablename__ = "adaptability_reports"
    id: Mapped[Key]
    concept_id: Mapped[str] = ref("design_concepts.id", cascade=True)
    status: Mapped[str] = mapped_column(String(30))
    score: Mapped[float] = mapped_column(Float)
    findings: Mapped[Json]


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[Key]
    concept_id: Mapped[str] = ref("design_concepts.id", cascade=True)
    object_id: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(120))
    properties: Mapped[Json]


# -- 3D model -----------------------------------------------------------------
class GeometryModel(Base, Stamped):
    __tablename__ = "geometry_models"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    concept_id: Mapped[str] = ref("design_concepts.id")
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="BUILT")
    artifact_path: Mapped[str] = mapped_column(String(300))
    checksum: Mapped[str] = mapped_column(String(64))
    manifest: Mapped[Json]
    created_by: Mapped[str] = ref("users.id")
    __table_args__ = (UniqueConstraint("project_id", "version"),)


class ModelComponent(Base):
    __tablename__ = "model_components"
    id: Mapped[Key]
    geometry_model_id: Mapped[str] = ref("geometry_models.id", cascade=True)
    object_id: Mapped[str] = mapped_column(String(80))
    source_id: Mapped[str | None] = mapped_column(String(80))
    component_type: Mapped[str] = mapped_column(String(30))
    origin_type: Mapped[str] = mapped_column(String(20))
    material_id: Mapped[str] = mapped_column(String(60))
    geometry_hash: Mapped[str] = mapped_column(String(64))


class ComplianceReport(Base, Stamped):
    __tablename__ = "compliance_reports"
    id: Mapped[Key]
    geometry_model_id: Mapped[str] = ref("geometry_models.id", cascade=True)
    status: Mapped[str] = mapped_column(String(30))
    findings: Mapped[Json]


class RenderJob(Base, Stamped):
    __tablename__ = "render_jobs"
    id: Mapped[Key]
    geometry_model_id: Mapped[str] = ref("geometry_models.id")
    status: Mapped[str] = mapped_column(String(20), default="QUEUED")
    request: Mapped[Json]
    result: Mapped[dict | None] = mapped_column(JSONB)
    created_by: Mapped[str] = ref("users.id")


class RenderAsset(Base):
    __tablename__ = "render_assets"
    id: Mapped[Key]
    render_job_id: Mapped[str] = ref("render_jobs.id", cascade=True)
    path: Mapped[str] = mapped_column(String(300))
    view_type: Mapped[str] = mapped_column(String(30))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)


class Export(Base, Stamped):
    __tablename__ = "exports"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    geometry_model_id: Mapped[str] = ref("geometry_models.id")
    status: Mapped[str] = mapped_column(String(20), default="QUEUED")
    formats: Mapped[list] = mapped_column(JSONB)
    path: Mapped[str | None] = mapped_column(String(300))
    size: Mapped[int | None] = mapped_column(Integer)
    checksum: Mapped[str | None] = mapped_column(String(64))
    manifest: Mapped[dict | None] = mapped_column(JSONB)
    created_by: Mapped[str] = ref("users.id")


# -- revisions, approvals, work -----------------------------------------------
class Revision(Base, Stamped):
    __tablename__ = "revisions"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    parent_version: Mapped[str] = ref("design_concepts.id")
    result_version: Mapped[str | None] = ref("design_concepts.id", nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="CHANGE")
    change_request: Mapped[str] = mapped_column(Text)
    plan: Mapped[dict | None] = mapped_column(JSONB)
    impact: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default="QUEUED")
    created_by: Mapped[str] = ref("users.id")


class ApprovalRecord(Base, Stamped):
    __tablename__ = "approval_records"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[str] = mapped_column(String(36), index=True)
    reviewer: Mapped[str] = ref("users.id")
    decision: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = ref("users.id", nullable=True)
    project_id: Mapped[str | None] = ref("projects.id", nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str | None] = mapped_column(String(30))
    entity_id: Mapped[str | None] = mapped_column(String(36))
    detail: Mapped[Json]
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


class Job(Base, Stamped):
    __tablename__ = "jobs"
    id: Mapped[Key]
    project_id: Mapped[str] = ref("projects.id")
    workflow: Mapped[str] = mapped_column(String(30))
    subject_id: Mapped[str | None] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(20), default="QUEUED", index=True)
    current_agent: Mapped[str | None] = mapped_column(String(60))
    waiting_for: Mapped[str | None] = mapped_column(String(60))
    completed_stages: Mapped[list] = mapped_column(JSONB, default=list)
    pending_stages: Mapped[list] = mapped_column(JSONB, default=list)
    issues: Mapped[list] = mapped_column(JSONB, default=list)
    trace: Mapped[list] = mapped_column(JSONB, default=list)
    request: Mapped[Json]
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = ref("users.id")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

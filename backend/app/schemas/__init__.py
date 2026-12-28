"""Requests and responses of the HTTP API. Domain documents use the shared contracts directly."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from shared.contracts.building import UABM, SiteInformation
from shared.contracts.common import Issue
from shared.contracts.concept import DesignPreferences, ExteriorConcept
from shared.contracts.drawing import DrawingAnalysis, DrawingConfirmation
from shared.contracts.edits import GeometryEdit
from shared.contracts.export import ExportFormat, ExportManifest, LightName, RevisionChange, RevisionImpact, ViewName
from shared.contracts.model import ModelManifest
from shared.contracts.orientation import FrontHint, OrientationRecord
from shared.contracts.validation import GateReport, ModelValidationReport, VisualReport
from shared.enums import JobStatus, ProjectRole, RenderQuality


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True, json_schema_serialization_defaults_required=True)


# -- accounts -------------------------------------------------------------------
class Register(In):
    email: EmailStr
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=10, max_length=200)


class Login(In):
    email: EmailStr
    password: str = Field(max_length=200)


class UserOut(Out):
    id: str
    email: str
    name: str


class TokenOut(Out):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserOut


# -- projects -------------------------------------------------------------------
class ProjectIn(In):
    name: str = Field(min_length=1, max_length=160)
    type: str | None = Field(None, max_length=60)
    allow_ai: bool = Field(False, description="Building facts may be sent to the configured AI service")


class ProjectPatch(In):
    name: str | None = Field(None, min_length=1, max_length=160)
    type: str | None = Field(None, max_length=60)
    status: Literal["ACTIVE", "ARCHIVED"] | None = None
    allow_ai: bool | None = None


class ProjectOut(Out):
    id: str
    name: str
    type: str | None
    status: str
    allow_ai: bool
    role: ProjectRole
    created_at: datetime
    updated_at: datetime


class Step(Out):
    """One step of the work, for the navigation."""

    key: str
    state: Literal["LOCKED", "TODO", "WORKING", "ATTENTION", "DONE"]
    note: str = ""


class ProjectCard(ProjectOut):
    current_step: str
    current_note: str
    done_steps: int
    total_steps: int
    open_job: JobOut | None = None


class MemberIn(In):
    email: EmailStr
    role: ProjectRole


class MemberOut(Out):
    user_id: str
    name: str
    email: str
    role: ProjectRole


class ActivityOut(Out):
    id: int
    action: str
    user: str | None
    entity_type: str | None
    entity_id: str | None
    detail: dict[str, Any]
    timestamp: datetime


# -- jobs -----------------------------------------------------------------------
class JobOut(Out):
    job_id: str
    project_id: str
    workflow: str
    subject_id: str | None
    status: JobStatus
    current_agent: str | None
    waiting_for: str | None
    progress: int
    completed_stages: list[str]
    pending_stages: list[str]
    issues: list[Issue]
    trace: list[dict[str, Any]]
    error: str | None
    attempts: int
    can_retry: bool
    created_at: datetime
    updated_at: datetime


# -- drawings -------------------------------------------------------------------
class DrawingOut(Out):
    id: str
    project_id: str
    title: str
    file_name: str
    file_type: str
    size: int
    checksum: str
    page: int
    drawing_type: str | None
    scale: float | None
    scale_status: str | None
    units: str | None
    status: str
    included: bool
    error: str | None
    open_points: list[Issue]
    created_at: datetime


class DrawingDetail(DrawingOut):
    analysis: DrawingAnalysis | None
    confirmation: DrawingConfirmation


class DrawingPreview(Out):
    layers: list[str]
    lines: list[list[float]]
    arcs: list[list[float]]
    texts: list[list[float | str]]
    truncated: bool


class DrawingPatch(In):
    included: bool | None = None
    title: str | None = Field(None, min_length=1, max_length=255)


class UploadOut(Out):
    drawings: list[DrawingOut]
    jobs: list[JobOut]


# -- buildings --------------------------------------------------------------------
class BuildingOut(Out):
    id: str
    project_id: str
    version: int
    status: str
    parent_version: str | None
    reason: str
    shape: str | None
    storeys: int
    blockers: list[Issue]
    created_at: datetime
    updated_at: datetime


class BuildingDetail(BuildingOut):
    uabm: UABM
    front_hint: FrontHint | None = Field(None, description="Suggested while the front is not confirmed")


class EditsIn(In):
    edits: list[GeometryEdit] = Field(min_length=1, max_length=200)


class SiteIn(SiteInformation):
    building_type: str | None = Field(None, max_length=60)


class DecisionIn(In):
    note: str = Field("", max_length=2000)


class OrientationOut(Out):
    building_id: str
    status: str
    record: OrientationRecord


# -- concepts ---------------------------------------------------------------------
class ConceptsIn(In):
    building_id: str
    preferences: DesignPreferences = Field(default_factory=DesignPreferences)


class ConceptOut(Out):
    id: str
    project_id: str
    building_version_id: str
    building_version: int
    building_current: bool = Field(description="False when a newer building version was approved since")
    parent_id: str | None
    version: int
    name: str
    style: str
    status: str
    outcome: str | None
    generator: str
    generator_model: str | None
    colors: list[str]
    design_intent: str
    created_at: datetime


class ConceptDetail(ConceptOut):
    concept: ExteriorConcept
    report: GateReport | None


class ApproveConcept(DecisionIn):
    accepted_assumptions: list[str] = Field(default_factory=list)


# -- models -------------------------------------------------------------------------
class ModelIn(In):
    concept_id: str


class ModelOut(Out):
    id: str
    project_id: str
    concept_id: str
    concept_name: str
    version: int
    status: str
    components: int
    checksum: str
    created_at: datetime


class ModelDetail(ModelOut):
    manifest: ModelManifest
    validation: ModelValidationReport | None


class RenderIn(In):
    views: list[ViewName] = Field(min_length=1)
    quality: RenderQuality = RenderQuality.DRAFT
    lighting: LightName = "DAY"
    surroundings: bool = Field(True, description="Plants and a photographed sky in the perspective views")


class RenderAssetOut(Out):
    id: str
    view_type: str
    width: int
    height: int


class RenderOut(Out):
    id: str
    model_id: str
    model_version: int
    status: str
    quality: str
    lighting: str
    views: list[str]
    assets: list[RenderAssetOut]
    visual: VisualReport | None
    sun: dict[str, Any] | None
    seconds: dict[str, float]
    job_id: str | None
    created_at: datetime


class ExportIn(In):
    formats: list[ExportFormat] = Field(min_length=1)


class ExportOut(Out):
    id: str
    model_id: str
    model_version: int
    status: str
    formats: list[str]
    size: int | None
    checksum: str | None
    manifest: ExportManifest | None
    job_id: str | None
    created_at: datetime


# -- revisions -----------------------------------------------------------------------
class RevisionIn(In):
    concept_id: str
    text: str = Field("", max_length=2000)
    changes: list[RevisionChange] = Field(default_factory=list, max_length=50)


class RollbackIn(In):
    concept_id: str = Field(description="The version in use now")
    target_id: str = Field(description="The earlier version to go back to")


class RevisionOut(Out):
    id: str
    project_id: str
    parent_id: str
    parent_number: int
    result_id: str | None
    result_number: int | None
    kind: str
    change_request: str
    status: str
    summary: list[str]
    not_understood: list[str]
    refused: list[str]
    impact: RevisionImpact | None
    job: JobOut | None
    created_at: datetime


class SystemOut(Out):
    ai_available: bool
    ai_design_model: str | None
    allow_registration: bool
    max_upload_mb: int
    formats: list[str]


class HealthOut(Out):
    status: Literal["ok", "degraded"]
    checks: dict[str, bool]


ProjectCard.model_rebuild()

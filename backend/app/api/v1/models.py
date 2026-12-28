"""Build, validate, render and export 3D models."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import Response
from sqlalchemy import select

from ai_engine.agents.compliance.agent import ComplianceAgent
from ai_engine.agents.compliance.contract import Input as ComplianceInput
from backend.app import schemas as S
from backend.app.core.exceptions import AppError, Conflict, NotFound
from backend.app.database import transaction
from backend.app.dependencies import CurrentUser
from backend.app.models import DesignConcept, Export, GeometryModel, Job, RenderAsset, RenderJob
from backend.app.repositories.lookup import newest, project_for, row_for
from backend.app.schemas import build
from backend.app.services import audit, concepts, jobs, models3d, storage
from export_engine.delivery_manager import download_name
from shared.contracts.export import RenderRequest
from shared.contracts.model import ModelManifest
from shared.contracts.validation import ModelValidationReport
from shared.enums import JobStatus, ProjectRole

router = APIRouter(tags=["3D models"])
EDITOR = ProjectRole.EDITOR


@router.post("/models/generate", status_code=202)
def generate(body: S.ModelIn, user: CurrentUser) -> S.JobOut:
    """Build the 3D model of an approved design and measure it against the drawing."""
    with transaction() as db:
        concept = row_for(db, DesignConcept, body.concept_id, user, EDITOR)
        if concept.status != "APPROVED":
            raise Conflict("Approve the concept before building it in 3D.", "CONCEPT_NOT_APPROVED")
        if concepts.building_of(db, concept)[0].status != "APPROVED":
            raise Conflict("The building has changed since this concept was made. Generate concepts for the new version.")
        busy = newest(db, Job, Job.subject_id == concept.id, Job.workflow == "model",
                      Job.status.in_((JobStatus.QUEUED, JobStatus.RUNNING)))  # fmt: skip
        if busy and not build.can_retry(busy):
            raise Conflict("This model is being built already.")
        job = jobs.create(db, project_id=concept.project_id, workflow="model", user_id=user.id, subject_id=concept.id)
        db.refresh(job)
        out = build.job(job)
    jobs.enqueue(out.job_id)
    return out


@router.get("/projects/{project_id}/models")
def list_all(project_id: str, user: CurrentUser) -> list[S.ModelOut]:
    """Newest first."""
    with transaction() as db:
        project_for(db, project_id, user)
        rows = db.scalars(select(GeometryModel).where(GeometryModel.project_id == project_id).order_by(GeometryModel.version.desc()))
        return [build.model(db, m) for m in rows]


@router.get("/models/{model_id}")
def get(model_id: str, user: CurrentUser) -> S.ModelDetail:
    """One model: its parts, materials and validation reports."""
    with transaction() as db:
        return build.model_detail(db, row_for(db, GeometryModel, model_id, user))


@router.get("/models/{model_id}/glb")
def glb(model_id: str, user: CurrentUser) -> Response:
    """The model file that was validated."""
    with transaction() as db:
        row = row_for(db, GeometryModel, model_id, user)
    return Response(storage.get(row.artifact_path), media_type="model/gltf-binary",
                    headers={"ETag": f'"{row.checksum}"', "Cache-Control": "private, max-age=31536000, immutable"})  # fmt: skip


@router.post("/models/{model_id}/validate")
def validate(model_id: str, user: CurrentUser) -> ModelValidationReport:
    """Measure the stored file again and keep the report."""
    with transaction() as db:
        row = row_for(db, GeometryModel, model_id, user, EDITOR)
        uabm, concept, _ = models3d.context(db, row)
    result = ComplianceAgent().run(
        ComplianceInput(glb=storage.get(row.artifact_path), uabm=uabm, concept=concept, manifest=ModelManifest.model_validate(row.manifest))
    )
    if not result.ok:
        raise AppError(result.issues[0].message, result.issues[0].code)
    with transaction() as db:
        models3d.save_validation(db, db.get(GeometryModel, model_id), result.output)
        audit.record(db, "model.validated", user_id=user.id, project_id=row.project_id, entity_type="model",
                     entity_id=model_id, passed=result.output.passed)  # fmt: skip
    return result.output


# -- renders ---------------------------------------------------------------------
@router.post("/models/{model_id}/render", status_code=202)
def render(model_id: str, body: S.RenderIn, user: CurrentUser) -> S.RenderOut:
    """Render views of a validated model."""
    with transaction() as db:
        model = row_for(db, GeometryModel, model_id, user, EDITOR)
        out = start_render(db, model, body.model_dump(mode="json"), user.id)
    jobs.enqueue(out.job_id)
    return out


def start_render(db, model: GeometryModel, request: dict, user_id: str) -> S.RenderOut:
    models3d.require_validated(model)
    asked = RenderRequest.model_validate({**request, "model_id": model.id, "views": list(dict.fromkeys(request["views"]))})
    row = RenderJob(geometry_model_id=model.id, request=asked.model_dump(mode="json"), created_by=user_id)
    db.add(row)
    db.flush()
    jobs.create(db, project_id=model.project_id, workflow="render", user_id=user_id, subject_id=row.id)
    audit.record(db, "render.requested", user_id=user_id, project_id=model.project_id, entity_type="render",
                 entity_id=row.id, views=asked.views, quality=asked.quality)  # fmt: skip
    db.refresh(row)
    return build.render(db, row)


@router.get("/projects/{project_id}/renders")
def renders(project_id: str, user: CurrentUser) -> list[S.RenderOut]:
    """Newest first."""
    with transaction() as db:
        project_for(db, project_id, user)
        rows = db.scalars(
            select(RenderJob).join(GeometryModel, GeometryModel.id == RenderJob.geometry_model_id)
            .where(GeometryModel.project_id == project_id).order_by(RenderJob.created_at.desc()).limit(100)
        )  # fmt: skip
        return [build.render(db, r) for r in rows]


@router.get("/renders/{asset_id}/image")
def image(asset_id: str, user: CurrentUser) -> Response:
    """One rendered image."""
    with transaction() as db:
        asset = db.get(RenderAsset, asset_id)
        if asset is None:
            raise NotFound("That image does not exist, or you do not have access to it.")
        row_for(db, GeometryModel, db.get(RenderJob, asset.render_job_id).geometry_model_id, user)
    return Response(storage.get(asset.path), media_type="image/png",
                    headers={"Cache-Control": "private, max-age=31536000, immutable"})  # fmt: skip


# -- exports ---------------------------------------------------------------------
@router.post("/models/{model_id}/export", status_code=202)
def export(model_id: str, body: S.ExportIn, user: CurrentUser) -> S.ExportOut:
    """Start a package. Asking for it is the person's approval to release the model."""
    with transaction() as db:
        model = row_for(db, GeometryModel, model_id, user, EDITOR)
        out = start_export(db, model, list(dict.fromkeys(body.formats)), user.id)
    jobs.enqueue(out.job_id)
    return out


def start_export(db, model: GeometryModel, formats: list[str], user_id: str) -> S.ExportOut:
    models3d.require_validated(model)
    if "BLEND" in formats:
        done = models3d.latest_render(db, model.id)
        if not done or not (done.result or {}).get("blend_key"):
            raise Conflict("The Blender file is made while rendering. Render at least one view first.", "RENDER_FIRST")
    row = Export(project_id=model.project_id, geometry_model_id=model.id, formats=formats, created_by=user_id)
    db.add(row)
    db.flush()
    jobs.create(db, project_id=model.project_id, workflow="export", user_id=user_id, subject_id=row.id)
    audit.decide(db, project_id=model.project_id, entity_type="export", entity_id=row.id, reviewer=user_id, decision="APPROVED")
    db.refresh(row)
    return build.export(db, row)


@router.get("/projects/{project_id}/exports")
def exports(project_id: str, user: CurrentUser) -> list[S.ExportOut]:
    """Newest first."""
    with transaction() as db:
        project_for(db, project_id, user)
        rows = db.scalars(select(Export).where(Export.project_id == project_id).order_by(Export.created_at.desc()).limit(100))
        return [build.export(db, e) for e in rows]


@router.get("/exports/{export_id}/download")
def download(export_id: str, user: CurrentUser) -> Response:
    """The finished package as a ZIP file."""
    with transaction() as db:
        row = row_for(db, Export, export_id, user)
        if row.status != "SUCCEEDED":
            raise Conflict("This package is not ready.")
        project = project_for(db, row.project_id, user)
        name = download_name(project.name, db.get(GeometryModel, row.geometry_model_id).version)
        audit.record(db, "export.downloaded", user_id=user.id, project_id=row.project_id, entity_type="export", entity_id=row.id)
    return Response(storage.get(row.path), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})  # fmt: skip

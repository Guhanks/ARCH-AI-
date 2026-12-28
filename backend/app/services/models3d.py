"""Finished models, their validation, renders and exports."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import Conflict
from backend.app.models import (
    BuildingVersion,
    ComplianceReport,
    DesignConcept,
    GeometryModel,
    ModelComponent,
    Project,
    ProjectFile,
    RenderAsset,
    RenderJob,
)
from backend.app.repositories.lookup import newest, next_version
from backend.app.services import audit, storage
from backend.app.services.concepts import latest_report
from export_engine.model_packager import Bundle
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.model import ModelManifest
from shared.contracts.validation import GateReport, ModelValidationReport


def glb_key(project_id: str, model_id: str) -> str:
    return f"projects/{project_id}/models/{model_id}.glb"


def store(db: Session, concept: DesignConcept, manifest: ModelManifest, checksum: str, user_id: str) -> GeometryModel:
    row = db.get(GeometryModel, manifest.model_id)
    if row:
        return row
    version = next_version(db, GeometryModel, concept.project_id)
    manifest = manifest.model_copy(update={"version": version, "glb_sha256": checksum})
    row = GeometryModel(
        id=manifest.model_id, project_id=concept.project_id, concept_id=concept.id, version=version, status="BUILT",
        artifact_path=glb_key(concept.project_id, manifest.model_id), checksum=checksum,
        manifest=manifest.model_dump(mode="json"), created_by=user_id,
    )  # fmt: skip
    db.add(row)
    db.flush()
    db.add_all(
        ModelComponent(geometry_model_id=row.id, object_id=c.component_id, source_id=c.source_id,
                       component_type=c.component_type, origin_type=c.origin_type, material_id=c.material_id,
                       geometry_hash=c.geometry_hash)
        for c in manifest.components
    )  # fmt: skip
    audit.record(db, "model.built", user_id=user_id, project_id=row.project_id, entity_type="model", entity_id=row.id,
                 version=version, components=len(manifest.components))  # fmt: skip
    return row


def save_validation(db: Session, row: GeometryModel, report: ModelValidationReport) -> None:
    db.add(ComplianceReport(geometry_model_id=row.id, status="PASSED" if report.passed else "FAILED",
                            findings=report.model_dump(mode="json")))  # fmt: skip
    row.status = "VALIDATED" if report.passed else "REJECTED"


def validation(db: Session, model_id: str) -> ModelValidationReport | None:
    row = newest(db, ComplianceReport, ComplianceReport.geometry_model_id == model_id)
    return ModelValidationReport.model_validate(row.findings) if row else None


def context(db: Session, row: GeometryModel) -> tuple[UABM, ExteriorConcept, DesignConcept]:
    concept = db.get(DesignConcept, row.concept_id)
    version = db.get(BuildingVersion, concept.building_version_id)
    return UABM.model_validate(version.uabm), ExteriorConcept.model_validate(concept.concept), concept


def require_validated(row: GeometryModel) -> None:
    if row.status != "VALIDATED":
        raise Conflict("Only a model that passed validation can be used for this.")


def latest_render(db: Session, model_id: str) -> RenderJob | None:
    return newest(db, RenderJob, RenderJob.geometry_model_id == model_id, RenderJob.status == "SUCCEEDED")


def bundle(db: Session, row: GeometryModel, export_id: str, created: str) -> Bundle:
    """Collect what is stored about a model, using the newest good image of every view."""
    uabm, concept, concept_row = context(db, row)
    project = db.get(Project, row.project_id)
    done = list(
        db.scalars(
            select(RenderJob).where(RenderJob.geometry_model_id == row.id, RenderJob.status == "SUCCEEDED")
            .order_by(RenderJob.created_at.desc())
        )
    )  # fmt: skip
    renders: dict[str, bytes] = {}
    blend = readback = None
    for job in done:
        for asset in db.scalars(select(RenderAsset).where(RenderAsset.render_job_id == job.id)):
            if asset.view_type not in renders:
                renders[asset.view_type] = storage.get(asset.path)
        if blend is None and (job.result or {}).get("blend_key"):
            blend, readback = storage.get(job.result["blend_key"]), storage.get(job.result["blend_readback_key"])
    gate = latest_report(db, concept_row.id)
    files = db.scalars(select(ProjectFile).where(ProjectFile.project_id == row.project_id))
    return Bundle(
        export_id=export_id, project_name=project.name, created=created, uabm=uabm, concept=concept,
        model=ModelManifest.model_validate(row.manifest), glb=storage.get(row.artifact_path),
        gate=GateReport.model_validate(gate.findings), validation=validation(db, row.id), renders=renders,
        visual_passed=True if done else None, blend=blend, blend_readback=readback,
        sources=[{"file": f.file_name, "sha256": f.checksum} for f in files],
    )  # fmt: skip

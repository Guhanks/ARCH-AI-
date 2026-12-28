"""Turn database rows into API responses."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from architecture_engine.orientation.front import likely_front
from backend.app import schemas as S
from backend.app.models import (
    BuildingVersion,
    DesignConcept,
    Drawing,
    Export,
    GeometryModel,
    Job,
    Project,
    RenderAsset,
    RenderJob,
    Revision,
)
from backend.app.repositories.lookup import newest
from backend.app.services import concepts, drawings, jobs, models3d, versions
from shared.contracts.drawing import DrawingConfirmation
from shared.enums import JobStatus

#: A job without news for this long has lost its worker.
SILENT = {"render": timedelta(hours=3)}
SILENT_DEFAULT = timedelta(minutes=20)


def can_retry(j: Job) -> bool:
    if j.workflow == "revision":
        return False  # the request is sent again instead
    if j.status == JobStatus.FAILED:
        return True
    quiet = datetime.now(UTC) - j.updated_at > SILENT.get(j.workflow, SILENT_DEFAULT)
    return j.status in (JobStatus.QUEUED, JobStatus.RUNNING) and quiet


def job(j: Job) -> S.JobOut:
    return S.JobOut(
        job_id=j.id, project_id=j.project_id, workflow=j.workflow, subject_id=j.subject_id, status=j.status,
        current_agent=j.current_agent, waiting_for=j.waiting_for, progress=jobs.progress(j),
        completed_stages=j.completed_stages, pending_stages=j.pending_stages, issues=j.issues, trace=j.trace,
        error=j.error, attempts=j.attempts, can_retry=can_retry(j), created_at=j.created_at, updated_at=j.updated_at,
    )  # fmt: skip


def job_of(db: Session, subject_id: str) -> Job | None:
    return newest(db, Job, Job.subject_id == subject_id)


def project(p: Project, role: str) -> S.ProjectOut:
    return S.ProjectOut(id=p.id, name=p.name, type=p.type, status=p.status, allow_ai=p.allow_ai, role=role,
                        created_at=p.created_at, updated_at=p.updated_at)  # fmt: skip


def _drawing(d: Drawing) -> dict:
    given = DrawingConfirmation.model_validate(d.confirmation or {})
    analysis = drawings.confirmed_analysis(d) if d.analysis else None
    return {
        "id": d.id, "project_id": d.project_id, "title": d.title, "file_name": d.file.file_name,
        "file_type": d.file.file_type, "size": d.file.size, "checksum": d.file.checksum, "page": d.page,
        "drawing_type": d.drawing_type, "scale": d.scale, "scale_status": d.scale_status, "units": d.units,
        "status": d.status, "included": d.included, "error": d.error, "created_at": d.created_at,
        "open_points": drawings.open_points(analysis, given) if analysis else [],
        "analysis": analysis, "confirmation": given,
    }  # fmt: skip


def drawing(d: Drawing) -> S.DrawingOut:
    return S.DrawingOut.model_validate(_drawing(d))


def drawing_detail(d: Drawing) -> S.DrawingDetail:
    return S.DrawingDetail.model_validate(_drawing(d))


def _building(b: BuildingVersion) -> dict:
    u = versions.load(b)
    return {
        "id": b.id, "project_id": b.project_id, "version": b.version, "status": b.status, "reason": b.reason,
        "parent_version": b.parent_version, "shape": u.building.shape, "storeys": len(u.floors),
        "blockers": versions.blockers(u) if b.status == "DRAFT" else [], "created_at": b.created_at,
        "updated_at": b.updated_at, "uabm": u,
    }  # fmt: skip


def building(b: BuildingVersion) -> S.BuildingOut:
    return S.BuildingOut.model_validate(_building(b))


def building_detail(b: BuildingVersion) -> S.BuildingDetail:
    out = _building(b)
    if not out["uabm"].orientation.front_known:
        out["front_hint"] = likely_front(out["uabm"])
    return S.BuildingDetail.model_validate(out)


def _concept(db: Session, c: DesignConcept) -> dict:
    version = db.get(BuildingVersion, c.building_version_id)
    doc = concepts.load(c)
    used = [t.material_id for t in doc.facade_treatments]
    top = sorted(set(used), key=used.count, reverse=True)
    colors = list(dict.fromkeys([doc.material(m).base_color for m in top] + [m.base_color for m in doc.materials]))[:5]
    return {
        "id": c.id, "project_id": c.project_id, "building_version_id": c.building_version_id,
        "building_version": version.version, "building_current": version.status == "APPROVED", "parent_id": c.parent_id,
        "version": c.version, "name": c.name, "style": c.style, "status": c.status, "outcome": c.outcome,
        "generator": c.generator, "generator_model": c.generator_model, "colors": colors,
        "design_intent": doc.design_intent, "created_at": c.created_at, "concept": doc,
    }  # fmt: skip


def concept(db: Session, c: DesignConcept) -> S.ConceptOut:
    return S.ConceptOut.model_validate(_concept(db, c))


def concept_detail(db: Session, c: DesignConcept) -> S.ConceptDetail:
    report = concepts.latest_report(db, c.id)
    return S.ConceptDetail.model_validate({**_concept(db, c), "report": report.findings if report else None})


def _model(db: Session, m: GeometryModel) -> dict:
    c = db.get(DesignConcept, m.concept_id)
    return {
        "id": m.id, "project_id": m.project_id, "concept_id": m.concept_id, "concept_name": f"{c.name} (v{c.version})",
        "version": m.version, "status": m.status, "components": len(m.manifest["components"]), "checksum": m.checksum,
        "created_at": m.created_at, "manifest": m.manifest,
    }  # fmt: skip


def model(db: Session, m: GeometryModel) -> S.ModelOut:
    return S.ModelOut.model_validate(_model(db, m))


def model_detail(db: Session, m: GeometryModel) -> S.ModelDetail:
    return S.ModelDetail.model_validate({**_model(db, m), "validation": models3d.validation(db, m.id)})


def render(db: Session, r: RenderJob) -> S.RenderOut:
    assets = db.scalars(select(RenderAsset).where(RenderAsset.render_job_id == r.id))
    work, result = job_of(db, r.id), r.result or {}
    return S.RenderOut(
        id=r.id, model_id=r.geometry_model_id, model_version=db.get(GeometryModel, r.geometry_model_id).version,
        status=r.status, quality=r.request["quality"], lighting=r.request["lighting"], views=r.request["views"],
        assets=[S.RenderAssetOut.model_validate(a) for a in assets], visual=result.get("visual"), sun=result.get("sun"),
        seconds=result.get("seconds", {}), job_id=work.id if work else None, created_at=r.created_at,
    )  # fmt: skip


def export(db: Session, e: Export) -> S.ExportOut:
    work = job_of(db, e.id)
    return S.ExportOut(
        id=e.id, model_id=e.geometry_model_id, model_version=db.get(GeometryModel, e.geometry_model_id).version,
        status=e.status, formats=e.formats, size=e.size, checksum=e.checksum, manifest=e.manifest,
        job_id=work.id if work else None, created_at=e.created_at,
    )  # fmt: skip


def revision(db: Session, r: Revision) -> S.RevisionOut:
    plan, work = r.plan or {}, job_of(db, r.id)
    result = db.get(DesignConcept, r.result_version) if r.result_version else None
    return S.RevisionOut(
        id=r.id, project_id=r.project_id, parent_id=r.parent_version,
        parent_number=db.get(DesignConcept, r.parent_version).version, result_id=r.result_version,
        result_number=result.version if result else None, kind=r.kind, change_request=r.change_request, status=r.status,
        summary=plan.get("summary", []), not_understood=plan.get("not_understood", []), refused=plan.get("refused", []),
        impact=r.impact, job=job(work) if work else None, created_at=r.created_at,
    )  # fmt: skip

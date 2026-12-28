"""Uploads, reading drawings and applying what the reviewer confirmed."""

from __future__ import annotations

import gzip
import hashlib
import uuid
from pathlib import PurePath

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_engine.agents.drawing_intelligence.agent import DrawingIntelligenceAgent
from ai_engine.agents.drawing_intelligence.contract import Input as ReadInput
from ai_engine.llm.registry import assistant
from backend.app.core.config import get_settings
from backend.app.core.exceptions import AppError, Blocked, Conflict
from backend.app.models import Drawing, Project, ProjectFile, User
from backend.app.services import audit, storage
from drawing_engine.detection.elements import guessed_wall_layers
from drawing_engine.ingestion import UnsupportedFile, classify, page_count, read_dxf, read_image, read_pdf, render_page
from drawing_engine.ingestion.pdf import NoVectorContent
from drawing_engine.reconstruction.building import Sheet
from drawing_engine.reconstruction.scale import from_calibration, from_user
from shared.contracts.common import AgentResult, Issue
from shared.contracts.drawing import DrawingAnalysis, DrawingConfirmation, DrawingPrimitives
from shared.enums import DrawingType, LayerRole, ScaleStatus, Severity


def store_upload(db: Session, project: Project, user: User, file_name: str, data: bytes) -> list[Drawing]:
    """Keep the original as it is and list the drawings in it: one per file, or one per PDF page."""
    limit = get_settings().max_upload_mb
    if len(data) > limit * 1024 * 1024:
        raise AppError(f"The file is larger than {limit} MB.", "FILE_TOO_LARGE")
    clean = PurePath(file_name.replace("\\", "/")).name[:200] or "drawing"
    try:
        kind = classify(data, clean)
        pages = page_count(data) if kind.kind == "PDF" else 1
    except UnsupportedFile as exc:
        raise AppError(str(exc), "UNSUPPORTED_FILE") from exc
    if pages > get_settings().max_pdf_pages:
        raise AppError(f"This PDF has {pages} pages. Upload only the drawing sheets you need.", "TOO_MANY_PAGES")
    checksum = hashlib.sha256(data).hexdigest()
    twin = db.scalars(
        select(Drawing).join(ProjectFile).where(
            ProjectFile.project_id == project.id, ProjectFile.checksum == checksum, Drawing.included
        )
    ).first()  # fmt: skip
    if twin:
        raise Conflict(f"This file is already in the project as {twin.file.file_name}.", "DUPLICATE_FILE")
    file = ProjectFile(
        id=str(uuid.uuid4()), project_id=project.id, file_name=clean, file_type=kind.kind, checksum=checksum,
        size=len(data), uploaded_by=user.id, path="",
    )  # fmt: skip
    file.path = f"projects/{project.id}/originals/{file.id}{kind.extension}"
    storage.put(file.path, data, kind.media_type)
    db.add(file)
    db.flush()
    drawings = [
        Drawing(project_id=project.id, file_id=file.id, page=i, title=clean if pages == 1 else f"{clean}, page {i + 1}")
        for i in range(pages)
    ]
    db.add_all(drawings)
    db.flush()
    audit.record(db, "file.uploaded", user_id=user.id, project_id=project.id, entity_type="file", entity_id=file.id,
                 file_name=clean, checksum=checksum, size=len(data), pages=pages)  # fmt: skip
    return drawings


def primitives(drawing: Drawing) -> DrawingPrimitives:
    return DrawingPrimitives.model_validate_json(gzip.decompress(storage.get(drawing.primitives_path)))


def read_file(kind: str, data: bytes, page: int) -> DrawingPrimitives:
    if kind == "DXF":
        return read_dxf(data)
    if kind == "PDF":
        try:
            return read_pdf(data, page)
        except NoVectorContent:  # a scan saved as PDF
            return read_image(render_page(data, page, 200))[0]
    return read_image(data)[0]


def ingest(db: Session, drawing: Drawing, project: Project) -> AgentResult[DrawingAnalysis]:
    """Read the original into linework, once, then describe it."""
    if drawing.primitives_path is None:
        prims = read_file(drawing.file.file_type, storage.get(drawing.file.path), drawing.page)
        if not prims.lines and not prims.arcs:
            raise UnsupportedFile("No linework was found in this drawing.")
        key = f"projects/{drawing.project_id}/linework/{drawing.id}.json.gz"
        storage.put(key, gzip.compress(prims.model_dump_json().encode(), mtime=0), "application/gzip")
        drawing.primitives_path = key
    else:
        prims = primitives(drawing)
    return analyse(db, drawing, project, prims)


def analyse(db: Session, drawing: Drawing, project: Project, prims: DrawingPrimitives) -> AgentResult[DrawingAnalysis]:
    confirmed = DrawingConfirmation.model_validate(drawing.confirmation or {})
    result = DrawingIntelligenceAgent().run(
        ReadInput(drawing_id=drawing.id, primitives=prims, confirmed_roles=confirmed.layer_roles,
                  metres_per_unit=stated_scale(confirmed), assistant=assistant(project.allow_ai))
    )  # fmt: skip
    a = result.output
    drawing.analysis = a.model_dump(mode="json")
    drawing.units = prims.unit_name
    drawing.scale, drawing.scale_status = a.scale.metres_per_unit, a.scale.status
    kinds = {v.drawing_type for v in a.views}
    drawing.drawing_type = kinds.pop() if len(kinds) == 1 else ("MIXED" if kinds else DrawingType.UNKNOWN)
    drawing.status, drawing.error = "NEEDS_REVIEW", None
    return result


def stated_scale(given: DrawingConfirmation) -> float | None:
    """Metres per drawing unit as the reviewer stated or measured it."""
    if given.calibration:
        return from_calibration(given.calibration).metres_per_unit
    return given.metres_per_unit


def confirm(db: Session, drawing: Drawing, project: Project, given: DrawingConfirmation, user: User) -> Drawing:
    """Apply layer roles, scale and view choices. New layer roles or a new scale mean the views are found again."""
    if not drawing.analysis:
        raise Conflict("This drawing has not been read yet.")
    before = DrawingConfirmation.model_validate(drawing.confirmation or {})
    drawing.confirmation = given.model_dump(mode="json")
    used = stated_scale(before) or DrawingAnalysis.model_validate(drawing.analysis).scale.metres_per_unit
    if given.layer_roles != before.layer_roles or (stated_scale(given) or used) != used:
        analyse(db, drawing, project, primitives(drawing))
    analysis = confirmed_analysis(drawing)
    drawing.scale, drawing.scale_status = analysis.scale.metres_per_unit, analysis.scale.status
    problems = open_points(analysis, given)
    drawing.status = "NEEDS_REVIEW" if problems else "CONFIRMED"
    audit.record(db, "drawing.confirmed", user_id=user.id, project_id=drawing.project_id, entity_type="drawing",
                 entity_id=drawing.id, complete=not problems)  # fmt: skip
    return drawing


def confirmed_analysis(drawing: Drawing) -> DrawingAnalysis:
    """The detected analysis with the reviewer's decisions laid over it."""
    a = DrawingAnalysis.model_validate(drawing.analysis)
    given = DrawingConfirmation.model_validate(drawing.confirmation or {})
    if given.calibration:
        a.scale = from_calibration(given.calibration)
    elif given.metres_per_unit:
        a.scale = from_user(given.metres_per_unit)
    chosen = {v.view_id: v for v in given.views}
    for view in a.views:
        pick = chosen.get(view.view_id)
        if pick:
            view.drawing_type = pick.drawing_type
            view.floor_index = pick.floor_index if pick.drawing_type is DrawingType.FLOOR_PLAN else None
            view.confidence = 1.0
    return a


def open_points(a: DrawingAnalysis, given: DrawingConfirmation) -> list[Issue]:
    """What still has to be confirmed before this drawing can be used."""
    out = []

    def need(code: str, message: str) -> None:
        out.append(Issue(code=code, severity=Severity.ERROR, message=message, needs_user=True))

    plans = [v for v in a.views if v.drawing_type is DrawingType.FLOOR_PLAN]
    if plans:
        if a.scale.status is ScaleStatus.UNKNOWN:
            need("SCALE_UNKNOWN", "Enter the scale, or measure a known length.")
        elif a.scale.status is not ScaleStatus.CONFIRMED:
            need("SCALE_UNCONFIRMED", "Confirm the scale.")
        roles = {x.name: x.suggested_role for x in a.layers} | given.layer_roles
        guessed = guessed_wall_layers(a.layers, given.layer_roles)
        if guessed:
            need("WALL_LAYER_UNKNOWN", f"Confirm that the walls are on {guessed}, or choose another layer.")
        elif LayerRole.WALL not in roles.values():
            need("WALL_LAYER_UNKNOWN", "Choose the wall layer.")
        if any(v.floor_index is None for v in plans):
            need("FLOOR_UNKNOWN", "Say which floor each plan shows.")
        floors = [v.floor_index for v in plans if v.floor_index is not None]
        chosen = {v.view_id for v in given.views}
        if len(floors) != len(set(floors)) and not all(v.view_id in chosen for v in plans):
            need("DUPLICATE_FLOOR", "Two plans have the same floor. Correct the floor numbers.")
    if any(v.drawing_type is DrawingType.UNKNOWN for v in a.views):
        need("VIEW_UNCONFIRMED", "Say what each part of the drawing shows.")
    if not a.views:
        need("NO_PLAN_FOUND", "No building linework was found. Choose the wall layer, or leave this drawing out.")
    return out


def sheets(db: Session, project_id: str) -> list[Sheet]:
    """Every included drawing, ready for reconstruction."""
    rows = list(db.scalars(select(Drawing).where(Drawing.project_id == project_id, Drawing.included).order_by(Drawing.created_at, Drawing.page)))
    if not rows:
        raise Conflict("Upload a floor plan first.")
    unread = [d.title for d in rows if d.status in ("UPLOADED", "READING")]
    if unread:
        raise Conflict(f"Still reading: {', '.join(unread)}.")
    pending = [d for d in rows if d.status != "CONFIRMED"]
    if pending:
        raise Blocked("Confirm every drawing first, or leave it out.", "DRAWINGS_UNCONFIRMED",
                      [{"drawing_id": d.id, "title": d.title, "status": d.status} for d in pending])  # fmt: skip
    out = []
    for d in rows:
        given = DrawingConfirmation.model_validate(d.confirmation or {})
        align = {v.view_id: v.align_from for v in given.views if v.align_from}
        out.append(Sheet(confirmed_analysis(d), primitives(d), given.layer_roles, align))
    if not any(v.drawing_type is DrawingType.FLOOR_PLAN for s in out for v in s.analysis.views):
        raise Blocked("None of the drawings is marked as a floor plan.", "NO_FLOOR_PLAN")
    return out


def preview(drawing: Drawing, limit: int = 60_000) -> dict:
    """Light linework for the browser. Coordinates stay in drawing units."""
    p = primitives(drawing)
    names = sorted({x.layer for x in (*p.lines, *p.arcs, *p.texts)})
    index = {n: i for i, n in enumerate(names)}
    return {
        "layers": names,
        "lines": [[index[x.layer], *(round(c, 3) for c in (*x.p0, *x.p1))] for x in p.lines[:limit]],
        "arcs": [[index[x.layer], round(x.center[0], 3), round(x.center[1], 3), round(x.radius, 3), round(x.start_angle, 2),
                  round(x.end_angle, 2)] for x in p.arcs[:limit]],
        "texts": [[index[x.layer], round(x.position[0], 3), round(x.position[1], 3), round(x.height, 3), round(x.rotation, 1),
                   x.text[:80]] for x in p.texts[:5000]],
        "truncated": len(p.lines) > limit or len(p.arcs) > limit,
    }  # fmt: skip

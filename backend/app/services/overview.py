"""Where a project stands: the state of every step, worked out from what is stored."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import BuildingVersion, DesignConcept, Drawing, Export, GeometryModel, Job, RenderJob, Revision
from backend.app.repositories.lookup import newest
from backend.app.schemas import Step
from backend.app.services import jobs, versions

KEYS = ("drawings", "review", "geometry", "orientation", "heights", "concepts", "adaptability", "model", "renders", "export")


def steps(db: Session, project_id: str) -> list[Step]:
    def last(table, *more):
        return newest(db, table, table.project_id == project_id, *more)

    working = {
        j.workflow for j in db.scalars(select(Job).where(Job.project_id == project_id, Job.status.in_(jobs.OPEN[:2])))
    }  # fmt: skip
    out: dict[str, Step] = {k: Step(key=k, state="LOCKED") for k in KEYS}

    def put(key: str, state: str, note: str = "") -> None:
        out[key] = Step(key=key, state=state, note=note)

    rows = list(db.scalars(select(Drawing).where(Drawing.project_id == project_id, Drawing.included)))
    if not rows:
        put("drawings", "TODO", "Upload a floor plan")
        return list(out.values())
    put("drawings", "WORKING" if "analysis" in working else "DONE", f"{len(rows)} drawing{'s' if len(rows) != 1 else ''}")
    failed = [d for d in rows if d.status == "FAILED"]
    if failed:
        put("drawings", "ATTENTION", f"{failed[0].title} could not be read")
    waiting = [d for d in rows if d.status != "CONFIRMED"]
    if waiting:
        put("review", "ATTENTION" if any(d.analysis for d in waiting) else "LOCKED", f"{len(waiting)} to confirm")
        return list(out.values())
    put("review", "DONE")

    building = last(BuildingVersion)
    if building is None:
        put("geometry", "WORKING" if "building" in working else "TODO", "Reconstruct the building")
        return list(out.values())
    approved = building if building.status == "APPROVED" else last(BuildingVersion, BuildingVersion.status == "APPROVED")
    if building.status == "APPROVED":
        for k in ("geometry", "orientation", "heights"):
            put(k, "DONE")
    else:
        codes = {i.code for i in versions.blockers(versions.load(building))}
        turn = {c for c in codes if c.startswith(("NORTH", "FRONT"))}
        high = {c for c in codes if c == "HEIGHT_UNKNOWN"}
        rest = codes - turn - high
        put("geometry", "ATTENTION" if rest or not codes else "DONE",
            f"{len(rest)} to resolve" if rest else ("Ready to approve" if not codes else ""))  # fmt: skip
        put("orientation", "ATTENTION" if turn else "DONE", "Set north and front" if turn else "")
        put("heights", "ATTENTION" if high else "DONE", "Heights are missing" if high else "")
    if approved is None:
        return list(out.values())

    mine = DesignConcept.building_version_id == approved.id
    concept = last(DesignConcept, mine)
    if concept is None:
        put("concepts", "WORKING" if "concept" in working else "TODO", "Generate exteriors")
        return list(out.values())
    chosen = last(DesignConcept, mine, DesignConcept.status == "APPROVED")
    pending = last(Revision, Revision.status == "READY")
    put("concepts", "WORKING" if "concept" in working else ("DONE" if chosen else "ATTENTION"), "" if chosen else "Choose one")
    put("adaptability", "DONE" if chosen or concept.outcome == "APPROVED" else "ATTENTION")
    if pending:
        put("concepts", "ATTENTION", "A change is waiting for your decision")
    if chosen is None:
        return list(out.values())

    model = last(GeometryModel, GeometryModel.concept_id == chosen.id)
    if model is None or model.status != "VALIDATED":
        state = "WORKING" if working & {"model", "revision"} else ("ATTENTION" if model else "TODO")
        put("model", state, "Did not pass validation" if model else "Build in 3D")
        return list(out.values())
    put("model", "DONE")
    render = newest(db, RenderJob, RenderJob.geometry_model_id == model.id, RenderJob.status == "SUCCEEDED")
    put("renders", "WORKING" if "render" in working else ("DONE" if render else "TODO"))
    package = newest(db, Export, Export.geometry_model_id == model.id, Export.status == "SUCCEEDED")
    put("export", "WORKING" if "export" in working else ("DONE" if package else "TODO"))
    return list(out.values())


def current(all_steps: list[Step]) -> Step:
    """The step a person should look at now."""
    for state in ("ATTENTION", "WORKING", "TODO"):
        for s in all_steps:
            if s.state == state:
                return s
    return all_steps[-1]

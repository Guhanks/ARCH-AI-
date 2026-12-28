"""Orientation: north and front, always with evidence."""

from __future__ import annotations

from shared.contracts.building import UABM
from shared.contracts.common import Assumption, Evidence
from shared.contracts.drawing import NorthCandidate
from shared.contracts.orientation import OrientationConfirmation, OrientationRecord
from shared.enums import ApprovalStatus, FacadeSide, OrientationStatus
from shared.plan_geometry import angle_difference

COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def bearing(plan_angle: float, north_angle: float) -> float:
    """Compass bearing (clockwise from north) of a plan direction."""
    return (north_angle - plan_angle) % 360


def compass_label(plan_angle: float, north_angle: float) -> str:
    return COMPASS[round(bearing(plan_angle, north_angle) / 45) % 8]


def from_candidates(candidates: list[NorthCandidate]) -> OrientationRecord:
    """Best available record. A single clear arrow is DERIVED until the user confirms it."""
    if not candidates:
        return OrientationRecord(status=OrientationStatus.UNKNOWN)
    evidence = [c.evidence for c in candidates]
    best = max(candidates, key=lambda c: c.confidence)
    if any(angle_difference(c.angle, best.angle) > 5 for c in candidates):
        return OrientationRecord(
            status=OrientationStatus.CONFLICTED, source="drawing", evidence_refs=evidence
        )
    if best.confidence < 0.7:
        return OrientationRecord(
            status=OrientationStatus.UNKNOWN,
            source="drawing",
            evidence_refs=evidence,
            confidence=best.confidence,
        )
    return OrientationRecord(
        north_angle=best.angle,
        status=OrientationStatus.DERIVED,
        source="north arrow on the drawing",
        evidence_refs=evidence,
        confidence=best.confidence,
    )


def confirm(record: OrientationRecord, given: OrientationConfirmation, user: str) -> OrientationRecord:
    """Apply what the user stated. User statements outrank detection."""
    out = record.model_copy(deep=True)
    note = Evidence(kind="user_confirmation", description=f"Stated by {user}")
    if given.north_unknown:
        out.north_angle = None
        out.status = OrientationStatus.UNKNOWN
        out.source = "user"
        out.evidence_refs.append(note)
        out.assumptions = [
            Assumption(
                assumption_id="A-NORTH",
                statement="North is not known. No sun or compass-based design decision was made.",
                approval_status=ApprovalStatus.APPROVED,
            )
        ]
    elif given.north_angle is not None:
        out.north_angle = given.north_angle % 360
        out.status = OrientationStatus.CONFIRMED
        out.source = "user confirmation"
        out.confidence = 1.0
        out.evidence_refs.append(note)
        out.assumptions = [a for a in out.assumptions if a.assumption_id != "A-NORTH"]
    if given.front_direction is not None:
        out.front_direction = given.front_direction % 360
        out.front_status = OrientationStatus.CONFIRMED
        out.front_facade_id = None
    if given.front_facade_id is not None:
        out.front_facade_id = given.front_facade_id
        out.front_status = OrientationStatus.CONFIRMED
    if given.road_boundary is not None:
        out.road_boundary = given.road_boundary
    return out


def apply_to_facades(uabm: UABM) -> None:
    """Label facades with compass direction and side. Unknown stays None."""
    rec = uabm.orientation
    if rec.front_facade_id:
        facade = uabm.facade(rec.front_facade_id)
        if facade:
            rec.front_direction = facade.outward_angle
    for f in uabm.facades:
        f.compass = compass_label(f.outward_angle, rec.north_angle) if rec.north_known else None
        if f.is_courtyard:
            f.side = FacadeSide.COURTYARD
        elif rec.front_known:
            f.side = side_of(f.outward_angle, rec.front_direction)
        else:
            f.side = None
    if rec.front_known and rec.front_facade_id is None:
        front = [f for f in uabm.facades if f.side is FacadeSide.FRONT]
        if front:
            rec.front_facade_id = max(front, key=lambda f: f.length).facade_id
    normals = {w: f.outward_angle for f in uabm.facades if not f.is_courtyard for w in f.wall_ids}
    for wall in uabm.walls().values():
        known = rec.north_known and wall.wall_id in normals
        wall.orientation = round(bearing(normals[wall.wall_id], rec.north_angle), 2) if known else None


def side_of(outward: float, front: float) -> FacadeSide:
    """LEFT and RIGHT are as seen by someone standing in front, facing the building."""
    d = (outward - front) % 360
    if d <= 45 or d > 315:
        return FacadeSide.FRONT
    if d <= 135:
        return FacadeSide.RIGHT
    if d <= 225:
        return FacadeSide.REAR
    return FacadeSide.LEFT

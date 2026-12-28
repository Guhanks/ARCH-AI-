"""Orientation record (spec section 14.2)."""

from __future__ import annotations

from pydantic import Field

from shared.contracts.common import Assumption, Contract, Evidence
from shared.enums import OrientationStatus
from shared.geometry_types import Point2


class OrientationRecord(Contract):
    north_angle: float | None = Field(
        None, description="Plan angle, degrees counter-clockwise from +X, that points north"
    )
    front_facade_id: str | None = None
    front_direction: float | None = Field(
        None, description="Plan angle of the outward direction the front faces"
    )
    road_boundary: list[Point2] | None = None
    source: str | None = None
    evidence_refs: list[Evidence] = Field(default_factory=list)
    confidence: float | None = Field(None, ge=0, le=1)
    status: OrientationStatus = OrientationStatus.UNKNOWN
    front_status: OrientationStatus = OrientationStatus.UNKNOWN
    assumptions: list[Assumption] = Field(default_factory=list)

    @property
    def north_known(self) -> bool:
        return self.north_angle is not None and self.status in (
            OrientationStatus.CONFIRMED,
            OrientationStatus.DERIVED,
        )

    @property
    def front_known(self) -> bool:
        return self.front_direction is not None and self.front_status in (
            OrientationStatus.CONFIRMED,
            OrientationStatus.DERIVED,
        )


class FrontHint(Contract):
    """The side that looks like the front. Only a suggestion: the user confirms it."""

    facade_id: str
    reasons: list[str]


class OrientationConfirmation(Contract):
    north_angle: float | None = Field(None, ge=0, lt=360)
    front_direction: float | None = Field(None, ge=0, lt=360)
    front_facade_id: str | None = None
    road_boundary: list[Point2] | None = None
    north_unknown: bool = Field(False, description="User states north is not known")

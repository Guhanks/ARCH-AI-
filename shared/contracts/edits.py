"""Corrections a reviewer makes to the reconstructed building."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from shared.constants import MAX_OPENING_WIDTH, MAX_WALL_THICKNESS, MIN_OPENING_WIDTH, MIN_WALL_THICKNESS
from shared.contracts.common import Contract
from shared.enums import OpeningType
from shared.geometry_types import Point2

Thickness = Annotated[float, Field(ge=MIN_WALL_THICKNESS, le=MAX_WALL_THICKNESS)]
Width = Annotated[float, Field(ge=MIN_OPENING_WIDTH, le=MAX_OPENING_WIDTH)]


class AddWall(Contract):
    op: Literal["ADD_WALL"] = "ADD_WALL"
    floor_id: str
    start: Point2
    end: Point2
    thickness: Thickness


class UpdateWall(Contract):
    op: Literal["UPDATE_WALL"] = "UPDATE_WALL"
    wall_id: str
    start: Point2 | None = None
    end: Point2 | None = None
    thickness: Thickness | None = None


class DeleteWall(Contract):
    op: Literal["DELETE_WALL"] = "DELETE_WALL"
    wall_id: str


class MoveCorner(Contract):
    """Move every wall end that meets at one point."""

    op: Literal["MOVE_CORNER"] = "MOVE_CORNER"
    floor_id: str
    at: Point2
    to: Point2


class AddOpening(Contract):
    op: Literal["ADD_OPENING"] = "ADD_OPENING"
    wall_id: str
    center: Point2
    width: Width
    opening_type: OpeningType


class UpdateOpening(Contract):
    op: Literal["UPDATE_OPENING"] = "UPDATE_OPENING"
    opening_id: str
    opening_type: OpeningType | None = None
    center: Point2 | None = None
    width: Width | None = None
    tag: str | None = Field(None, max_length=20)


class DeleteOpening(Contract):
    op: Literal["DELETE_OPENING"] = "DELETE_OPENING"
    opening_id: str


class LabelSpace(Contract):
    op: Literal["LABEL_SPACE"] = "LABEL_SPACE"
    space_id: str = Field(description="Room or void")
    label: str = Field(min_length=1, max_length=60)


class MarkVoid(Contract):
    op: Literal["MARK_VOID"] = "MARK_VOID"
    room_id: str
    open_to_sky: bool = True


class ConfirmIssue(Contract):
    """The reviewer looked at a warning and accepts what was detected."""

    op: Literal["CONFIRM_ISSUE"] = "CONFIRM_ISSUE"
    code: str
    element_ids: list[str] = Field(default_factory=list)


GeometryEdit = Annotated[
    AddWall | UpdateWall | DeleteWall | MoveCorner | AddOpening | UpdateOpening | DeleteOpening | LabelSpace | MarkVoid
    | ConfirmIssue,
    Field(discriminator="op"),
]  # fmt: skip


class LevelInput(Contract):
    floor_id: str
    elevation: float | None = Field(None, ge=-20, le=300)
    floor_to_floor: float | None = Field(None, ge=2.0, le=12.0)


class OpeningHeight(Contract):
    opening_id: str
    sill: float = Field(ge=0, le=10)
    head: float = Field(gt=0, le=12)


class HeightInput(Contract):
    """Vertical values stated by the user. Missing values stay unknown."""

    levels: list[LevelInput] = Field(default_factory=list)
    slab_thickness: float | None = Field(None, ge=0.08, le=0.6)
    plinth_height: float | None = Field(None, ge=0, le=3)
    parapet_height: float | None = Field(None, ge=0, le=2)
    window_sill: float | None = Field(None, ge=0, le=5)
    window_head: float | None = Field(None, gt=0, le=10)
    door_head: float | None = Field(None, gt=0, le=10)
    ventilator_sill: float | None = Field(None, ge=0, le=10)
    ventilator_head: float | None = Field(None, gt=0, le=12)
    openings: list[OpeningHeight] = Field(default_factory=list)
    replace: bool = Field(False, description="Also overwrite heights read from a schedule")

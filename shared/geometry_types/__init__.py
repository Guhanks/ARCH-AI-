"""Plain geometry value types used inside contracts. No heavy dependencies."""

from __future__ import annotations

import math
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

Point2 = Annotated[tuple[float, float], Field(description="X, Y in metres")]


class Geo(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class Polygon2(Geo):
    """A polygon with optional holes. Rings are open (first point not repeated)."""

    exterior: list[Point2]
    holes: list[list[Point2]] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Polygon2:
        for ring in (self.exterior, *self.holes):
            if len(ring) < 3:
                raise ValueError("a polygon ring needs at least 3 points")
        return self


class ArcGeometry(Geo):
    """Counter-clockwise arc from start_angle to end_angle, degrees."""

    center: Point2
    radius: float = Field(gt=0)
    start_angle: float
    end_angle: float

    @property
    def sweep(self) -> float:
        return (self.end_angle - self.start_angle) % 360 or 360.0

    def points(self, max_sagitta: float = 0.002) -> list[Point2]:
        """Tessellate so that no chord strays more than ``max_sagitta`` metres."""
        ratio = max(-1.0, min(1.0, 1 - max_sagitta / self.radius))
        step = max(2 * math.degrees(math.acos(ratio)), 0.5)
        count = max(2, math.ceil(self.sweep / step))
        out = []
        for i in range(count + 1):
            a = math.radians(self.start_angle + self.sweep * i / count)
            out.append(
                (self.center[0] + self.radius * math.cos(a), self.center[1] + self.radius * math.sin(a))
            )
        return out


class Transform2D(Geo):
    """Source-to-metres transform: rotate/scale by ``scale`` then translate.

    ``source_unit`` stays with the matrix so the original drawing coordinates can
    always be recovered with :meth:`inverse`.
    """

    scale: float = Field(gt=0, description="metres per source unit")
    origin: Point2 = Field((0.0, 0.0), description="source point mapped to (0, 0)")
    source_unit: str = "unknown"

    def apply(self, p: Point2) -> Point2:
        return ((p[0] - self.origin[0]) * self.scale, (p[1] - self.origin[1]) * self.scale)

    def inverse(self, p: Point2) -> Point2:
        return (p[0] / self.scale + self.origin[0], p[1] / self.scale + self.origin[1])

    def matrix(self) -> list[list[float]]:
        s, (ox, oy) = self.scale, self.origin
        return [[s, 0.0, -ox * s], [0.0, s, -oy * s], [0.0, 0.0, 1.0]]

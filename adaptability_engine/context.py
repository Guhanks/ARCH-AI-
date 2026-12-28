"""Everything a rule may look at. Rules read this and never write to it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Protocol

from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from shared.constants import SOURCE_TOLERANCE_FACTOR, Tolerance
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.validation import ComponentMeasurement
from shared.plan_geometry import union_of


@dataclass(frozen=True)
class Tolerances:
    area_ratio: float
    boundary: float
    position: float
    size: float
    level: float
    angle: float
    overlap: float

    @classmethod
    def for_source(cls, kind: str) -> Tolerances:
        """Tolerances depend on how exact the source drawing is."""
        k = SOURCE_TOLERANCE_FACTOR.get(kind, max(SOURCE_TOLERANCE_FACTOR.values()))
        return cls(
            Tolerance.FOOTPRINT_AREA_RATIO * k,
            Tolerance.FOOTPRINT_BOUNDARY * k,
            Tolerance.OPENING_POSITION * k,
            Tolerance.OPENING_SIZE * k,
            Tolerance.LEVEL,
            Tolerance.ANGLE_DEGREES,
            Tolerance.OVERLAP_VOLUME,
        )


class ModelProbe(Protocol):
    """Read-only access to a finished model file. Implemented by validation_engine."""

    components: Sequence[ComponentMeasurement]
    north_angle: float | None
    front_direction: float | None

    def section(self, z: float, types: Sequence[str]) -> BaseGeometry:
        """Plan area cut through components of the given types at height ``z``."""

    def component_section(self, component_id: str, z: float) -> BaseGeometry: ...

    def overlaps(self) -> list[tuple[str, str, float]]:
        """Pairs of components sharing volume, in cubic metres."""


@dataclass
class Context:
    uabm: UABM
    concept: ExteriorConcept
    tol: Tolerances
    model: ModelProbe | None = None
    notes: dict[str, float] = field(default_factory=dict)

    @cached_property
    def footprints(self) -> dict[str, BaseGeometry]:
        return {f.floor_id: union_of(f.footprint) for f in self.uabm.floors}

    @cached_property
    def spans(self) -> dict[str, tuple[float, float]]:
        """Floor level and top for floors whose heights are confirmed."""
        out = {}
        for f in self.uabm.floors:
            level = self.uabm.vertical.level(f.floor_id)
            if level and level.elevation.usable and level.floor_to_floor.usable:
                base = level.elevation.value
                out[f.floor_id] = (base, base + level.floor_to_floor.value)
        return out

    @cached_property
    def solid_spans(self) -> dict[str, tuple[float, float]]:
        """Like ``spans``, but floors with nothing beneath them reach the ground."""
        out = {}
        for fid, (base, top) in self.spans.items():
            own = self.footprints[fid]
            under = [self.footprints[o] for o, (b, _) in self.spans.items() if b < base - 0.02 and o != fid]
            held = unary_union(under).intersection(own).area if under else 0.0
            out[fid] = (base if held >= 0.05 * own.area else float("-inf"), top)
        return out

    @cached_property
    def heights_known(self) -> bool:
        return len(self.spans) == len(self.uabm.floors) and self.uabm.vertical.slab_thickness.usable

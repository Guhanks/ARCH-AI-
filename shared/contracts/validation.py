"""AACS and model-validation reports."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from shared.contracts.common import Contract
from shared.enums import GateOutcome, Severity

CheckStatus = Literal["PASS", "FAIL", "INSUFFICIENT", "NOT_APPLICABLE"]
Category = Literal["FOOTPRINT", "OPENINGS", "FLOORS", "FACADE", "ORIENTATION", "ROOF", "COLLISION"]


class Finding(Contract):
    code: str
    severity: Severity
    message: str
    correctable: bool = True
    element_ids: list[str] = Field(default_factory=list)
    expected: Any = None
    actual: Any = None
    tolerance: float | None = None


class CheckResult(Contract):
    check_id: str
    title: str
    category: Category
    mandatory: bool = True
    status: CheckStatus
    score: float = Field(ge=0, le=1)
    findings: list[Finding] = Field(default_factory=list)
    measurements: dict[str, float] = Field(default_factory=dict)


class GateReport(Contract):
    """Result of one AACS gate. ``score`` is diagnostic and never decides the outcome."""

    report_id: str
    gate: Literal["CONCEPT", "MODEL"]
    subject_id: str
    building_version: int
    outcome: GateOutcome
    score: float = Field(ge=0, le=100)
    grade: str
    checks: list[CheckResult]
    tolerances: dict[str, float] = Field(default_factory=dict)
    engine_version: str = "1.0"

    @property
    def failed(self) -> list[CheckResult]:
        return [c for c in self.checks if c.status == "FAIL"]


class ComponentMeasurement(Contract):
    """Facts measured from an exported mesh, not copied from the build specification."""

    component_id: str
    component_type: str
    source_id: str | None = None
    origin_type: str | None = None
    material_id: str | None = None
    bounds_min: tuple[float, float, float]
    bounds_max: tuple[float, float, float]
    volume: float
    watertight: bool
    winding_consistent: bool
    triangle_count: int


class VisualFinding(Contract):
    code: str
    severity: Severity
    message: str
    view: str


class VisualReport(Contract):
    passed: bool
    findings: list[VisualFinding] = Field(default_factory=list)
    measurements: dict[str, dict[str, float]] = Field(default_factory=dict)


class ModelValidationReport(Contract):
    """Everything known about a finished model. ``passed`` is what later stages obey."""

    report_id: str
    model_id: str
    passed: bool
    gate: GateReport
    integrity: list[Finding] = Field(default_factory=list)
    structural: list[Finding] = Field(
        default_factory=list, description="Points a structural engineer must review. Never a safety claim."
    )
    component_count: int = 0
    glb_sha256: str

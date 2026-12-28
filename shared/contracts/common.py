"""Building blocks reused by every contract."""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from shared.enums import ApprovalStatus, OriginType, Severity

CONTRACT_VERSION = "2.0"


class Contract(BaseModel):
    """Base for all contracts: unknown fields are errors, not silently dropped."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True, json_schema_serialization_defaults_required=True)


class Provenance(Contract):
    """Where an object came from. Required on every architectural object."""

    origin_type: OriginType
    source_drawing_id: str | None = None
    source_element_ids: list[str] = Field(default_factory=list)
    confidence: float | None = Field(
        None, ge=0, le=1, description="Detection confidence. Not a substitute for validation."
    )
    approval_status: ApprovalStatus = ApprovalStatus.NOT_REQUIRED
    version: int = 1
    note: str | None = None


class Quantity(Contract):
    """A length that may be unknown. ``value`` stays None until somebody supplies it."""

    value: float | None = None
    origin_type: OriginType | None = None
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    source: str | None = None

    @property
    def usable(self) -> bool:
        """True when the value may drive geometry."""
        if self.value is None or self.origin_type is None:
            return False
        if self.origin_type is OriginType.PROPOSED:
            return self.approval_status is ApprovalStatus.APPROVED
        return self.approval_status is not ApprovalStatus.REJECTED

    @classmethod
    def confirmed(cls, value: float, source: str) -> Quantity:
        return cls(
            value=value,
            origin_type=OriginType.CONFIRMED,
            approval_status=ApprovalStatus.APPROVED,
            source=source,
        )

    @classmethod
    def proposed(cls, value: float, source: str) -> Quantity:
        return cls(value=value, origin_type=OriginType.PROPOSED, source=source)


class Issue(Contract):
    code: str
    severity: Severity
    message: str
    element_ids: list[str] = Field(default_factory=list)
    needs_user: bool = Field(False, description="True when only the user can resolve it")
    resolved_by: str | None = Field(None, description="Reviewer who checked this and accepted it")


class Assumption(Contract):
    assumption_id: str
    statement: str
    critical: bool = False
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    element_ids: list[str] = Field(default_factory=list)


class Evidence(Contract):
    kind: str
    description: str
    source_drawing_id: str | None = None
    element_ids: list[str] = Field(default_factory=list)


T = TypeVar("T")


class AgentResult(Contract, Generic[T]):
    """What every agent returns: its output plus how it got there."""

    agent: str
    agent_version: str = "1.0"
    contract_version: str = CONTRACT_VERSION
    ok: bool = True
    output: T | None = None
    input_refs: dict[str, Any] = Field(default_factory=dict)
    evidence: list[Evidence] = Field(default_factory=list)
    assumptions: list[Assumption] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)
    confidence: float | None = Field(None, ge=0, le=1)
    generator: str = "deterministic"
    prompt_version: str | None = None
    duration_ms: int | None = None

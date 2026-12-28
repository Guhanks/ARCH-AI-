"""Small helpers for building check results."""

from __future__ import annotations

from typing import Any

from shared.contracts.validation import CheckResult, Finding
from shared.enums import Severity

TITLES = {
    "OPENINGS": ("Every door and window is kept", "OPENINGS"),
    "FACADE_MAPPING": ("Every external wall and facade element is matched", "FACADE"),
    "FOOTPRINT": ("The outline matches the plan", "FOOTPRINT"),
    "LEVELS": ("Floors and heights match", "FLOORS"),
    "VOIDS": ("Courtyards and voids stay open", "FOOTPRINT"),
    "ROOF": ("The roof fits the building", "ROOF"),
    "COLLISIONS": ("Nothing overlaps or is broken", "COLLISION"),
    "ORIENTATION": ("Front, sides and north agree", "ORIENTATION"),
    "PROVENANCE": ("Every part says where it came from", "FACADE"),
    "ASSUMPTIONS": ("Assumptions are approved or listed", "FLOORS"),
}


def fail(code: str, message: str, ids=(), expected: Any = None, actual: Any = None, tol: float | None = None,
         critical: bool = False) -> Finding:  # fmt: skip
    """``critical`` marks a broken constraint that no small correction can excuse."""
    return Finding(
        code=code,
        severity=Severity.CRITICAL if critical else Severity.ERROR,
        message=message,
        correctable=not critical,
        element_ids=[i for i in ids if i],
        expected=expected,
        actual=actual,
        tolerance=tol,
    )


def note(code: str, message: str, ids=(), severity: Severity = Severity.WARNING) -> Finding:
    return Finding(code=code, severity=severity, message=message, element_ids=list(ids))


def result(check_id: str, findings: list[Finding], total: int = 1, measurements=None) -> CheckResult:
    """FAIL if any finding is an error. The score is the share of items without one."""
    bad = [f for f in findings if f.severity in (Severity.ERROR, Severity.CRITICAL)]
    title, category = TITLES[check_id]
    return CheckResult(
        check_id=check_id,
        title=title,
        category=category,
        status="FAIL" if bad else "PASS",
        score=max(0.0, 1 - len(bad) / max(total, len(bad), 1)) if bad else 1.0,
        findings=findings,
        measurements=measurements or {},
    )


def insufficient(check_id: str, code: str, message: str, ids=()) -> CheckResult:
    title, category = TITLES[check_id]
    return CheckResult(
        check_id=check_id,
        title=title,
        category=category,
        status="INSUFFICIENT",
        score=0.0,
        findings=[note(code, message, ids)],
    )

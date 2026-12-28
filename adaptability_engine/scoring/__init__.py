"""Diagnostic score. It never decides an outcome."""

from __future__ import annotations

from shared.contracts.validation import CheckResult

WEIGHTS = {
    "FOOTPRINT": 20,
    "OPENINGS": 20,
    "FLOORS": 15,
    "FACADE": 15,
    "ORIENTATION": 10,
    "ROOF": 10,
    "COLLISION": 10,
}


def score(checks: list[CheckResult]) -> float:
    total = 0.0
    for category, weight in WEIGHTS.items():
        own = [c.score for c in checks if c.category == category]
        total += weight * (sum(own) / len(own) if own else 0.0)
    return round(total, 1)


def grade(value: float) -> str:
    if value >= 95:
        return "Excellent"
    if value >= 85:
        return "Good"
    if value >= 70:
        return "Needs improvement"
    return "Poor"

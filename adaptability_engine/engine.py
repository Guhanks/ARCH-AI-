"""Architectural Adaptability and Compliance System (AACS).

Two gates share the same ten mandatory checks:

* gate 1 compares a proposed concept with the reviewed building;
* gate 2 measures the finished model file and compares that.

This package imports nothing from the design, geometry-building or AI packages.
``tests/unit/test_boundaries.py`` fails the build if that ever changes.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import asdict

from adaptability_engine.conflict_detection import missing_evidence
from adaptability_engine.context import Context, ModelProbe, Tolerances
from adaptability_engine.rules import courtyards, facade, floors, footprint, openings, orientation, projections, roof
from adaptability_engine.rules import provenance as prov
from adaptability_engine.rules.base import insufficient
from adaptability_engine.scoring import grade, score
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept
from shared.contracts.validation import CheckResult, GateReport
from shared.enums import GateOutcome, Severity

ENGINE_VERSION = "1.1"
Rule = Callable[[Context], CheckResult]

CONCEPT_RULES: dict[str, Rule] = {
    "OPENINGS": openings.check_concept,
    "FACADE_MAPPING": facade.check_concept,
    "FOOTPRINT": footprint.check_concept,
    "LEVELS": floors.check_concept,
    "VOIDS": courtyards.check_concept,
    "ROOF": roof.check_concept,
    "COLLISIONS": projections.check_concept,
    "ORIENTATION": orientation.check_concept,
    "PROVENANCE": prov.check_concept,
    "ASSUMPTIONS": prov.assumptions_in_concept,
}
MODEL_RULES: dict[str, Rule] = {
    "OPENINGS": openings.check_model,
    "FACADE_MAPPING": facade.check_model,
    "FOOTPRINT": footprint.check_model,
    "LEVELS": floors.check_model,
    "VOIDS": courtyards.check_model,
    "ROOF": roof.check_model,
    "COLLISIONS": projections.check_model,
    "ORIENTATION": orientation.check_model,
    "PROVENANCE": prov.check_model,
    "ASSUMPTIONS": prov.assumptions_in_model,
}


def check_concept(uabm: UABM, concept: ExteriorConcept, building_version: int) -> GateReport:
    ctx = Context(uabm, concept, Tolerances.for_source(uabm.metadata.source_kind))
    return _run("CONCEPT", concept.concept_id, building_version, ctx, CONCEPT_RULES)


def check_model(
    uabm: UABM, concept: ExteriorConcept, model: ModelProbe, model_id: str, building_version: int
) -> GateReport:
    ctx = Context(uabm, concept, Tolerances.for_source(uabm.metadata.source_kind), model)
    return _run("MODEL", model_id, building_version, ctx, MODEL_RULES)


def _run(gate, subject: str, version: int, ctx: Context, rules: dict[str, Rule]) -> GateReport:
    evidence = missing_evidence(ctx.uabm)
    if ctx.concept.building_version != version:
        checks = [insufficient("PROVENANCE", "STALE_DESIGN", "The building changed after this design was made.")]
        blocked = True
    elif evidence or ctx.concept.status == "NEEDS_INFORMATION" or (gate == "MODEL" and not ctx.heights_known):
        issues = evidence or ctx.concept.unresolved_questions
        checks = [insufficient("LEVELS", i.code, i.message, i.element_ids) for i in issues] or [
            insufficient("LEVELS", "HEIGHTS_UNKNOWN", "Floor heights are missing.")
        ]
        blocked = True
    else:
        checks, blocked = [], False
        for check_id, rule in rules.items():
            try:
                checks.append(rule(ctx))
            except Exception as exc:  # a check that cannot run must never count as a pass
                checks.append(insufficient(check_id, "CHECK_ERROR", f"This check could not run: {exc}"))
    value = 0.0 if blocked else score(checks)
    return GateReport(
        report_id=f"RPT-{uuid.uuid4().hex[:12]}",
        gate=gate,
        subject_id=subject,
        building_version=version,
        outcome=decide(checks, complete=not blocked and len(checks) == len(rules)),
        score=value,
        grade=grade(value),
        checks=checks,
        tolerances=asdict(ctx.tol),
        engine_version=ENGINE_VERSION,
    )


def decide(checks: list[CheckResult], complete: bool) -> GateOutcome:
    """The outcome depends only on check statuses, never on the score."""
    failed = [c for c in checks if c.status == "FAIL"]
    if any(f.severity is Severity.CRITICAL and not f.correctable for c in failed for f in c.findings):
        return GateOutcome.REJECTED
    if not complete or any(c.status == "INSUFFICIENT" for c in checks):
        return GateOutcome.INSUFFICIENT_INFORMATION
    if failed:
        return GateOutcome.NEEDS_REVISION
    return GateOutcome.APPROVED

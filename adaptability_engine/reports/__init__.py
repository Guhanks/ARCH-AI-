"""Plain-text summary of a gate report, used in logs and PDF reports."""

from __future__ import annotations

from shared.contracts.validation import GateReport
from shared.enums import GateOutcome

MEANING = {
    GateOutcome.APPROVED: "All mandatory checks passed.",
    GateOutcome.NEEDS_REVISION: "Some checks failed. The design can be corrected.",
    GateOutcome.REJECTED: "The design breaks a confirmed constraint. A new design is needed.",
    GateOutcome.INSUFFICIENT_INFORMATION: "Information is missing, so the design cannot be judged.",
}


def summary(report: GateReport) -> list[str]:
    lines = [f"{report.outcome.replace('_', ' ')}: {MEANING[report.outcome]}"]
    for c in report.checks:
        lines.append(f"{c.status:<14}{c.title}")
        lines += [f"    {f.message}" for f in c.findings]
    return lines

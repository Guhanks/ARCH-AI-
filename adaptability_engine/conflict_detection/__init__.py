"""Gather every reason a design cannot be judged, before any rule runs."""

from __future__ import annotations

from shared.contracts.building import UABM
from shared.contracts.common import Issue
from shared.enums import OrientationStatus, ScaleStatus, Severity


def missing_evidence(uabm: UABM) -> list[Issue]:
    out = []
    if uabm.scale_status in (ScaleStatus.UNKNOWN, ScaleStatus.CONFLICTED):
        out.append(_issue("SCALE_UNRESOLVED", "The drawing scale is not confirmed."))
    if uabm.orientation.status is OrientationStatus.CONFLICTED:
        out.append(_issue("ORIENTATION_CONFLICTED", "The drawings disagree about direction."))
    out += [i for i in uabm.issues if i.needs_user and i.severity in (Severity.ERROR, Severity.CRITICAL)]
    return out


def _issue(code: str, message: str) -> Issue:
    return Issue(code=code, severity=Severity.ERROR, message=message, needs_user=True)

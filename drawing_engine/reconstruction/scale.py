"""Establish metres per drawing unit from evidence, never from a guess.

CONFIRMED needs two independent sources to agree (declared units or plot scale,
plus dimension labels) or an explicit user statement. One source alone is
DERIVED and must be confirmed by the user. Disagreement is CONFLICTED.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter

from shapely import STRtree
from shapely.geometry import Point

from drawing_engine.detection.text_rules import parse_length, parse_plot_scale
from shared.contracts.common import Issue
from shared.contracts.drawing import (
    Calibration,
    DrawingPrimitives,
    ScaleEvidence,
    ScaleRecord,
)
from shared.enums import ScaleStatus, Severity

AGREE = 0.01
POINT_METRES = 0.0254 / 72


def from_calibration(cal: Calibration) -> ScaleRecord:
    drawn = math.dist(cal.p0, cal.p1)
    if drawn <= 0:
        raise ValueError("Pick two different points to calibrate the scale.")
    factor = cal.distance_m / drawn
    return ScaleRecord(
        status=ScaleStatus.CONFIRMED,
        metres_per_unit=factor,
        source="user calibration",
        evidence=[
            ScaleEvidence(
                method="calibration",
                metres_per_unit=factor,
                detail=f"{drawn:.3f} units = {cal.distance_m:.3f} m",
            )
        ],
    )


def from_user(metres_per_unit: float) -> ScaleRecord:
    return ScaleRecord(
        status=ScaleStatus.CONFIRMED, metres_per_unit=metres_per_unit, source="user"
    )


def detect_scale(prims: DrawingPrimitives) -> tuple[ScaleRecord, list[Issue]]:
    declared = _declared(prims)
    labels = _label_ratios(prims, declared.metres_per_unit if declared else None)
    issues: list[Issue] = []
    if not labels:
        return _single_source(prims, declared), issues

    best, votes = _consensus([r for r, _, _ in labels])
    share = votes / len(labels)
    evidence = ScaleEvidence(
        method="dimension labels",
        metres_per_unit=best,
        detail=f"{votes} of {len(labels)} dimension labels agree",
    )
    odd = [(i, lab) for r, i, lab in labels if abs(r / best - 1) > AGREE]
    if odd and prims.source_kind == "DXF":
        shown = ", ".join(lab for _, lab in odd[:5])
        issues.append(
            Issue(
                code="CONFLICTING_DIMENSIONS",
                severity=Severity.ERROR,
                message=f"{len(odd)} dimension label(s) do not match the drawn length: {shown}. "
                "Confirm the scale and check these dimensions.",
                element_ids=[i for i, _ in odd],
                needs_user=True,
            )
        )
        status = ScaleStatus.CONFLICTED
    elif declared is None:
        enough = votes >= 3 and share >= 0.6
        return (
            ScaleRecord(
                status=ScaleStatus.DERIVED if enough else ScaleStatus.UNKNOWN,
                metres_per_unit=best if enough else None,
                source="dimension labels" if enough else None,
                evidence=[evidence] if enough else [],
                suggestions=[] if enough else [evidence],
            ),
            issues,
        )
    elif abs(declared.metres_per_unit / best - 1) <= AGREE and votes >= 2 and share >= 0.6:
        status = ScaleStatus.CONFIRMED
    elif abs(declared.metres_per_unit / best - 1) <= AGREE:
        status = ScaleStatus.DERIVED
    else:
        status = ScaleStatus.CONFLICTED
        issues.append(
            Issue(
                code="SCALE_CONFLICT",
                severity=Severity.ERROR,
                message=f"{declared.detail} gives {declared.metres_per_unit:.6g} m per unit, but the "
                f"dimension labels give {best:.6g}. Choose the correct scale.",
                needs_user=True,
            )
        )
    found = [e for e in (declared, evidence) if e]
    if status is ScaleStatus.CONFLICTED:
        return ScaleRecord(status=status, evidence=found, suggestions=found), issues
    return (
        ScaleRecord(
            status=status,
            metres_per_unit=declared.metres_per_unit,
            source=f"{declared.method} + dimension labels",
            evidence=found,
        ),
        issues,
    )


def _declared(prims: DrawingPrimitives) -> ScaleEvidence | None:
    if prims.metres_per_unit:
        return ScaleEvidence(
            method="declared units",
            metres_per_unit=prims.metres_per_unit,
            detail=f"File units: {prims.unit_name}",
        )
    if prims.source_kind == "PDF_VECTOR":
        found = Counter(s for t in prims.texts if (s := parse_plot_scale(t.text)))
        if len(found) == 1:
            ratio = next(iter(found))
            return ScaleEvidence(
                method="plot scale",
                metres_per_unit=POINT_METRES * ratio,
                detail=f"Sheet note 1:{ratio:g}",
            )
    return None


def _single_source(prims: DrawingPrimitives, declared: ScaleEvidence | None) -> ScaleRecord:
    if declared is None:
        return ScaleRecord(status=ScaleStatus.UNKNOWN)
    xs = [c for line in prims.lines for c in (line.p0[0], line.p1[0])]
    extent = (max(xs) - min(xs)) * declared.metres_per_unit if xs else 0
    if not 2 <= extent <= 2000:
        return ScaleRecord(status=ScaleStatus.UNKNOWN, suggestions=[declared])
    return ScaleRecord(
        status=ScaleStatus.DERIVED,
        metres_per_unit=declared.metres_per_unit,
        source=declared.method,
        evidence=[declared],
    )


def _label_ratios(prims: DrawingPrimitives, hint: float | None) -> list[tuple[float, str, str]]:
    """(metres per unit, element id, label) for every dimension whose label is a length."""
    out = []
    for d in prims.dimensions:
        parsed = parse_length(d.label) if d.label else None
        if parsed and d.measured > 0 and parsed[0] > 0:
            out.append((parsed[0] / d.measured, d.id, d.label))
    if out or prims.source_kind != "PDF_VECTOR":
        return out
    return _pdf_label_ratios(prims, hint)


def _pdf_label_ratios(prims: DrawingPrimitives, hint: float | None) -> list[tuple[float, str, str]]:
    """In a PDF, pair each length label with the dimension line beside it, or with the ticks either side."""
    lines = [ln for ln in prims.lines if math.dist(ln.p0, ln.p1) > 5]
    ticks = _Ticks(prims)
    if not lines:
        return []
    mids = [((ln.p0[0] + ln.p1[0]) / 2, (ln.p0[1] + ln.p1[1]) / 2) for ln in lines]
    tree = STRtree([Point(m) for m in mids])
    raw: list[tuple[list[float], str, str]] = []
    for t in prims.texts:
        parsed = parse_length(t.text)
        if not parsed or not 0.3 <= parsed[0] <= 100:
            continue
        ratios = []
        for idx in tree.query(Point(t.position).buffer(t.height * 2.5)):
            ln = lines[idx]
            ang = math.degrees(math.atan2(ln.p1[1] - ln.p0[1], ln.p1[0] - ln.p0[0]))
            if abs((ang - t.rotation + 90) % 180 - 90) < 2:
                ratios.append(parsed[0] / math.dist(ln.p0, ln.p1))
        ratios += [parsed[0] / span for span in ticks.spans(t)]
        if ratios:
            raw.append((ratios, t.id, t.text))
    if not raw:
        return []
    centre = hint or _consensus([r for ratios, _, _ in raw for r in ratios])[0]
    out = []
    for ratios, tid, label in raw:
        out.append((min(ratios, key=lambda r: abs(r / centre - 1)), tid, label))
    # Room numbers and other stray numerals never match; keep only the consistent part
    # when it is a clear majority, otherwise report everything so nothing is hidden.
    good = [o for o in out if abs(o[0] / centre - 1) <= AGREE]
    return good if len(good) >= 3 and len(good) >= 0.5 * len(out) else out


class _Ticks:
    """Short 45 degree strokes that end a dimension line. The line itself is often broken
    around its text, or missing, so the distance is measured from tick to tick."""

    def __init__(self, prims: DrawingPrimitives) -> None:
        tallest = max((t.height for t in prims.texts if parse_length(t.text)), default=0.0)
        self.items = []
        for ln in prims.lines:
            length = math.dist(ln.p0, ln.p1)
            if 0 < length <= 2.5 * tallest:
                angle = math.degrees(math.atan2(ln.p1[1] - ln.p0[1], ln.p1[0] - ln.p0[0]))
                self.items.append((((ln.p0[0] + ln.p1[0]) / 2, (ln.p0[1] + ln.p1[1]) / 2), angle, length))

    def spans(self, text) -> list[float]:
        """Distances between the nearest ticks left and right of a label, one per possible line."""
        a = math.radians(text.rotation)
        ux, uy = math.cos(a), math.sin(a)
        rows: dict[int, list[float]] = {}
        for (x, y), angle, length in self.items:
            off = abs((angle - text.rotation + 90) % 180 - 90)
            if abs(off - 45) > 10 or not 0.3 * text.height <= length <= 2.5 * text.height:
                continue
            dx, dy = x - text.position[0], y - text.position[1]
            across = dy * ux - dx * uy
            if abs(across) <= 1.6 * text.height:
                rows.setdefault(round(across / (0.3 * text.height)), []).append(dx * ux + dy * uy)
        out = []
        for row in rows.values():
            before = [s for s in row if s < 0]
            after = [s for s in row if s > 0]
            if before and after:
                out.append(min(after) - max(before))
        return [s for s in out if s > 0]


def _consensus(ratios: list[float]) -> tuple[float, int]:
    """Ratio supported by the most labels, with its vote count."""
    best: list[float] = []
    for r in ratios:
        near = [q for q in ratios if abs(q / r - 1) <= AGREE]
        if len(near) > len(best):
            best = near
    return statistics.median(best), len(best)

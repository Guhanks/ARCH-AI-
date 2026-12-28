"""PDF report for the client file: what was confirmed, what is proposed, and what was checked."""

from __future__ import annotations

import io
from collections import Counter
from xml.sax.saxutils import escape

from PIL import Image as Picture
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from adaptability_engine.reports import MEANING
from shared.contracts.building import UABM
from shared.contracts.common import Quantity
from shared.contracts.concept import ExteriorConcept
from shared.contracts.model import ModelManifest
from shared.contracts.validation import GateReport, ModelValidationReport
from shared.plan_geometry import union_of

LIMITS = (
    "This report covers geometry only. It is not a structural design, a code-compliance check or a permit document. "
    "A licensed architect and a structural engineer must review the design before construction."
)
AROUND = (
    "The boundary wall, gate, paving, garden and road are there to show the house in its street. They are not on the plan "
    "and must be measured on site. Plants, sky, curtains and lamp light appear in the pictures only."
)
_TITLES = {
    "street": "View from the street",
    "front": "Front elevation", "rear": "Rear elevation", "left": "Left elevation", "right": "Right elevation",
    "perspective_front": "Front perspective", "perspective_rear": "Rear perspective", "aerial": "Aerial view",
}  # fmt: skip
INK, LINE, SOFT = colors.HexColor("#22272B"), colors.HexColor("#C9CDD1"), colors.HexColor("#F3F4F5")
STATUS = {"PASS": "#2E7D4F", "FAIL": "#B3372B", "INSUFFICIENT": "#A66A00", "NOT_APPLICABLE": "#6B7278"}

_base = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_base["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=11, textColor=colors.HexColor("#5A6268"))
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8.5, leading=11)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=20, leading=25, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=13, leading=17, spaceBefore=12, spaceAfter=5, keepWithNext=1)


def _p(text: object, style=BODY) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _table(rows: list[list], widths: list[float], header: bool = True) -> Table:
    cells = [[c if hasattr(c, "wrap") else _p(c, CELL) for c in row] for row in rows]
    t = Table(cells, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0, hAlign="LEFT")
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 4), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]  # fmt: skip
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), SOFT))
    t.setStyle(TableStyle(style))
    return t


def _height(q: Quantity) -> list[str]:
    if q.value is None:
        return ["Not given", "Unknown"]
    return [f"{q.value:.3f} m", (q.origin_type or "UNKNOWN").capitalize() + (f" ({q.source})" if q.source else "")]


def build_pdf(
    uabm: UABM, concept: ExteriorConcept, model: ModelManifest, gate: GateReport, checked: ModelValidationReport,
    renders: dict[str, bytes], project_name: str, created: str, visual_passed: bool | None = None,
) -> bytes:  # fmt: skip
    out = io.BytesIO()
    doc = SimpleDocTemplate(
        out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Exterior design report: {project_name}", author="AI Exterior Architect",
    )  # fmt: skip
    story: list = [
        _p(project_name, H1),
        _p(f"{concept.name}. Building version {model.building_version}, model version {model.version}. {created}.", SMALL),
        Spacer(1, 6),
        _p(concept.design_intent),
    ]
    hero = next((renders[v] for v in ("street", "perspective_front", "front", "aerial") if v in renders), None)
    if hero:
        story += [Spacer(1, 6), _image(hero, 174)]
    story += [Spacer(1, 6), _p(LIMITS, SMALL)]

    b = uabm.building
    area = sum(union_of(f.footprint).area for f in uabm.floors)
    count = Counter(o.opening_type.value for o in uabm.openings().values() if not o.same_as)
    o = uabm.orientation
    story += [
        _p("Confirmed building", H2),
        _table(
            [
                ["Item", "Value"],
                ["Shape", (b.shape or "Unknown").replace("_", " ").capitalize()],
                ["Floors", ", ".join(f.name for f in uabm.ordered_floors())],
                ["Total floor area (outer faces)", f"{area:.1f} m²"],
                ["Walls", len(uabm.walls())],
                ["Openings", ", ".join(f"{v} {k.lower()}{'s' if v != 1 else ''}" for k, v in sorted(count.items()))],
                ["Scale", uabm.scale_status.value.capitalize()],
                ["North", f"{o.status.value.capitalize()}" + (f", {o.source}" if o.source else "")],
                ["Front", o.front_status.value.capitalize()],
            ],
            [60, 114],
        ),
        _p("Heights", H2),
        _table(
            [["Item", "Value", "Where it came from"]]
            + [[f"{uabm.floor(lv.floor_id).name}: level", *_height(lv.elevation)] for lv in uabm.vertical.levels]
            + [[f"{uabm.floor(lv.floor_id).name}: floor to floor", *_height(lv.floor_to_floor)] for lv in uabm.vertical.levels]
            + [["Slab thickness", *_height(uabm.vertical.slab_thickness)], ["Plinth", *_height(uabm.vertical.plinth_height)]],
            [70, 34, 70],
        ),
    ]  # fmt: skip

    proposed = Counter(
        x.component_type.value.replace("_", " ").capitalize()
        for x in [*concept.components, *(e for e in concept.elements if e.group != "SETTING")]
    )
    how = "Generated by AI: " + (concept.generator.model or "") if concept.generator.kind == "AI" else "Rule-based design"
    story += [_p("Proposed design", H2), _p(f"{how}. These parts are suggestions. The drawings do not show them.")]
    story += [
        _table([["Addition", "Number"]] + [[k, v] for k, v in sorted(proposed.items())], [80, 30]) if proposed else _p("None."),
        Spacer(1, 6),
        *([_p(AROUND)] if any(e.group == "SETTING" for e in concept.elements) else []),
        *[_p(f"- {r}") for r in concept.rationale],
    ]
    if concept.assumptions:
        story += [
            _p("Assumptions", H2),
            _table([["Assumption", "Status"]] + [[a.statement, a.approval_status.value.capitalize()] for a in concept.assumptions],
                   [134, 40]),
        ]  # fmt: skip

    story += [_p("Adaptability check of the finished model", H2)]
    story += [_p(f"{checked.gate.outcome.replace('_', ' ').capitalize()}. {MEANING[checked.gate.outcome]} "
                 f"The concept check before modelling: {gate.outcome.replace('_', ' ').lower()}.")]  # fmt: skip
    rows = [["Check", "Result", "Detail"]]
    for c in checked.gate.checks:
        mark = Paragraph(f'<font color="{STATUS[c.status]}"><b>{c.status.replace("_", " ").capitalize()}</b></font>', CELL)
        rows.append([c.title, mark, "; ".join(f.message for f in c.findings) or "No findings"])
    story += [Spacer(1, 4), _table(rows, [62, 28, 84])]
    solid = "All components are closed solids." if not checked.integrity else "; ".join(f.message for f in checked.integrity)
    story += [Spacer(1, 4), _p(f"{checked.component_count} separate components were measured in the model file. {solid}")]
    if visual_passed is not None:
        story += [_p("Every render matches the model outline." if visual_passed else "Some renders did not pass the image check.")]

    story += [_p("For the structural engineer", H2)]
    story += [_p(f"- {f.message}") for f in checked.structural] or [_p("No unusual spans or projections were flagged. "
                                                                      "This is not a structural check.")]  # fmt: skip
    if uabm.issues:
        notes = [i for i in uabm.issues if i.severity != "INFO"]
        if notes:
            story += [_p("Notes from the drawing", H2), *[_p(f"- {i.message}") for i in notes]]

    if renders:
        story.append(PageBreak())
        story.append(_p("Views", H2))
        for view, data in renders.items():
            story.append(KeepTogether([_image(data, 150), _p(_TITLES.get(view, view), SMALL), Spacer(1, 6)]))
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out.getvalue()


def _image(data: bytes, width_mm: float) -> Image:
    pic = Picture.open(io.BytesIO(data)).convert("RGB")
    pic.thumbnail((1600, 1600))
    small = io.BytesIO()
    pic.save(small, "JPEG", quality=88)
    small.seek(0)
    return Image(small, width=width_mm * mm, height=width_mm * mm * pic.height / pic.width)


def _footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#6B7278"))
    canvas.drawString(18 * mm, 9 * mm, "Geometry only. Not a structural, code or permit document.")
    canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {doc.page}")
    canvas.restoreState()

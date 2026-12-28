"""Proposes an exterior. A model may choose parameters; rules place every part."""

from __future__ import annotations

import json
from dataclasses import replace

from ai_engine.agents.base import Agent
from ai_engine.agents.exterior_design.contract import DesignBrief, Finish, Input, Output
from ai_engine.agents.exterior_design.designer import design
from ai_engine.agents.exterior_design.styles import STYLES, Style
from ai_engine.llm.providers import ProviderError
from ai_engine.llm.structured_output import ask
from shared.contracts.building import UABM
from shared.contracts.common import AgentResult, Issue
from shared.contracts.concept import GeneratorInfo, MaterialSpec
from shared.enums import GeneratorKind, RoofType, Severity

PROMPT_VERSION = "exterior-1"


class ExteriorDesignAgent(Agent[Input, Output]):
    number, name, title = 7, "exterior_design", "Exterior Design"
    uses_model = True

    def work(self, data: Input) -> AgentResult[Output]:
        custom, info, notes, reasons = None, None, [], []
        if data.assistant:
            try:
                brief = self._brief(data)
                custom, reasons = _style(brief, STYLES[data.style]), brief.rationale
                info = GeneratorInfo(kind=GeneratorKind.AI, model=data.assistant.design_model, prompt_version=PROMPT_VERSION)
            except ProviderError as exc:
                notes.append(Issue(code="AI_UNAVAILABLE", severity=Severity.INFO,
                                   message=f"{exc} The rule-based designer was used instead."))  # fmt: skip
        concept = design(data.uabm, data.building_version, data.concept_id, data.style, data.preferences, custom, info)
        concept.rationale = [r[:300] for r in reasons] + concept.rationale
        return self.result(
            concept, assumptions=concept.assumptions, issues=concept.unresolved_questions + notes,
            generator=info.model if info else "rule-based", prompt_version=info.prompt_version if info else None,
            input_refs={"building_version": data.building_version},
        )  # fmt: skip

    def _brief(self, data: Input) -> DesignBrief:
        request = {
            "style": data.style.value,
            "preferences": data.preferences.model_dump(mode="json", exclude_none=True, exclude={"styles"}),
            "building": describe(data.uabm),
        }
        return ask(
            data.assistant.provider, model=data.assistant.design_model, system=self.prompt(),
            prompt=json.dumps(request, indent=1), answer=DesignBrief,
        )  # fmt: skip


def describe(uabm: UABM) -> dict:
    """What a model is told: outline facts only. No names, files, drawings or coordinates."""
    openings = uabm.openings()
    return {
        "shape": uabm.building.shape,
        "storeys": len(uabm.floors),
        "has_courtyard": uabm.building.has_courtyard,
        "facades": [
            {
                "side": f.side, "faces": f.compass, "floor": uabm.floor(f.floor_id).level_index,
                "length_m": round(f.length, 1), "windows": sum(openings[o].opening_type == "WINDOW" for o in f.opening_ids),
                "doors": sum(openings[o].opening_type == "DOOR" for o in f.opening_ids),
            }
            for f in uabm.facades if not f.is_courtyard
        ],
    }  # fmt: skip


def _style(b: DesignBrief, base: Style) -> Style:
    def finish(f: Finish, spec: MaterialSpec) -> MaterialSpec:
        metal = f.texture == "METAL"
        return spec.model_copy(
            update={"name": f.name, "base_color": f.color, "texture": f.texture, "metallic": 0.6 if metal else 0.0,
                    "roughness": 0.4 if metal else spec.roughness}
        )  # fmt: skip

    return replace(
        base, title=b.name, intent=b.intent, primary=finish(b.main_wall, base.primary),
        secondary=finish(b.second_wall, base.secondary), accent=finish(b.accent, base.accent),
        trim=finish(b.trim, base.trim), frame=finish(b.window_frames, base.frame), door=finish(b.doors, base.door),
        roof=finish(b.roof, base.roof), roof_type=RoofType(b.roof_type), parapet=b.parapet_height,
        sunshade_depth=b.sunshade_depth, band_projection=b.floor_band_projection, portal=b.entrance == "PORTAL",
        canopy_depth=1.0 if b.entrance == "CANOPY" else 0.0, feature_bay=b.feature_bay, fins=b.vertical_fins,
        screen=b.timber_screen, base_course=b.base_course_height,
    )  # fmt: skip

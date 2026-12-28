"""Turns a request into structured edits and applies them to a copy of the design."""

from __future__ import annotations

import json

from ai_engine.agents.base import Agent, AgentStopped, stop
from ai_engine.agents.revision_management.contract import Input, Output, PlanDraft
from ai_engine.llm.providers import ProviderError
from ai_engine.llm.structured_output import ask
from revision_engine.intent_parser import parse
from revision_engine.model_modifier import CannotApply, apply
from revision_engine.modification_planner import describe, order
from shared.contracts.common import AgentResult, Issue
from shared.contracts.export import RevisionChange, RevisionPlan
from shared.enums import Severity

PROMPT_VERSION = "revision-1"


class RevisionManagementAgent(Agent[Input, Output]):
    number, name, title = 14, "revision_management", "Revision Management"
    uses_model = True

    def work(self, data: Input) -> AgentResult[Output]:
        notes: list[Issue] = []
        plan = RevisionPlan(request=data.text or "Changes made in the editor", changes=list(data.changes))
        if data.text:
            read = parse(data.text, data.concept, data.uabm)
            # Rules decide what is off limits. A model is only asked about what the rules did not understand.
            if data.assistant and read.not_understood:
                try:
                    draft = self._ask(data, read.not_understood)
                    read.changes += [RevisionChange.model_validate(c.model_dump(exclude_none=True)) for c in draft.changes]
                    read.not_understood = draft.not_understood
                    read.generator = data.assistant.parse_model
                except (ProviderError, ValueError) as exc:
                    notes.append(Issue(code="AI_UNAVAILABLE", severity=Severity.INFO, message=f"{exc}"[:300]))
            plan = read.model_copy(update={"changes": plan.changes + read.changes})
        plan = order(plan)
        if not plan.changes:
            raise AgentStopped(
                [Issue(code="REVISION_REFUSED", severity=Severity.ERROR, message=m, needs_user=True) for m in plan.refused]
                + [Issue(code="REVISION_UNCLEAR", severity=Severity.ERROR, needs_user=True,
                         message=f"{m} This was not understood. Try naming a part and what should change, "
                         'for example "paint the front white".') for m in plan.not_understood]
                or [Issue(code="REVISION_EMPTY", severity=Severity.ERROR, message="Say what should change.", needs_user=True)]
            )  # fmt: skip
        try:
            summary = [describe(c, data.uabm, data.concept) for c in plan.changes]
            concept = apply(data.uabm, data.concept, plan, data.new_concept_id)
        except CannotApply as exc:
            raise stop("REVISION_IMPOSSIBLE", str(exc)) from exc
        for m in plan.refused:
            notes.append(Issue(code="REVISION_REFUSED", severity=Severity.WARNING, message=m))
        for m in plan.not_understood:
            notes.append(Issue(code="REVISION_UNCLEAR", severity=Severity.WARNING, message=f"Not understood: {m}"))
        return self.result(
            Output(plan=plan, summary=summary, concept=concept), issues=notes, generator=plan.generator,
            prompt_version=PROMPT_VERSION if plan.generator != "RULE_BASED" else None,
            input_refs={"parent_concept_id": data.concept.concept_id},
        )  # fmt: skip

    def _ask(self, data: Input, sentences: list[str]) -> PlanDraft:
        context = {
            "request": sentences,
            "style": data.concept.style.value,
            "materials": [{"material_id": m.material_id, "name": m.name, "color": m.base_color} for m in data.concept.materials],
            "component_types": sorted({k.component_type.value for k in data.concept.components}),
            "element_groups": sorted({e.group for e in data.concept.elements}),
            "floors": [f.floor_id for f in data.uabm.floors],
        }
        return ask(
            data.assistant.provider, model=data.assistant.parse_model, system=self.prompt(),
            prompt=json.dumps(context, indent=1), answer=PlanDraft,
        )  # fmt: skip

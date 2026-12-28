"""Reads a drawing's linework and says what it seems to contain. It confirms nothing."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ai_engine.agents.base import Agent
from ai_engine.agents.drawing_intelligence.contract import Input, Output
from ai_engine.llm.providers import ProviderError
from ai_engine.llm.structured_output import ask
from drawing_engine.analysis import analyse
from shared.contracts.common import AgentResult, Issue
from shared.enums import LayerRole, Severity

PROMPT_VERSION = "layers-1"


class LayerGuess(BaseModel):
    name: str
    role: Literal["WALL", "DOOR", "WINDOW", "COLUMN", "STAIR", "TEXT", "DIMENSION", "NORTH", "SITE", "ROAD", "VOID",
                  "HATCH", "FURNITURE", "GRID", "IGNORE", "UNKNOWN"]  # fmt: skip


class LayerGuesses(BaseModel):
    layers: list[LayerGuess] = Field(max_length=200)


class DrawingIntelligenceAgent(Agent[Input, Output]):
    number, name, title = 1, "drawing_intelligence", "Drawing Intelligence"
    uses_model = True

    def work(self, data: Input) -> AgentResult[Output]:
        analysis = analyse(data.drawing_id, data.primitives, data.confirmed_roles, data.metres_per_unit)
        generator, version, notes = "deterministic", None, []
        unknown = [x for x in analysis.layers if x.suggested_role is LayerRole.UNKNOWN and x.name not in data.confirmed_roles]
        if data.assistant and unknown:
            try:
                guesses = self._name_layers(data, [x.name for x in unknown])
                if guesses:
                    analysis = analyse(
                        data.drawing_id, data.primitives, {**guesses, **data.confirmed_roles}, data.metres_per_unit
                    )
                    for layer in analysis.layers:
                        if layer.name in guesses:
                            layer.suggested_role = guesses[layer.name]
                            layer.confidence, layer.reason = 0.5, "suggested by AI from the layer name"
                    generator, version = data.assistant.parse_model, PROMPT_VERSION
            except ProviderError as exc:
                notes.append(Issue(code="AI_UNAVAILABLE", severity=Severity.INFO,
                                   message=f"{exc} Layer names were matched by rules only."))  # fmt: skip
        return self.result(
            analysis, issues=analysis.issues + notes, generator=generator, prompt_version=version,
            input_refs={"drawing_id": data.drawing_id},
        )  # fmt: skip

    def _name_layers(self, data: Input, names: list[str]) -> dict[str, LayerRole]:
        """Only layer names are sent, never linework or room names."""
        answer = ask(
            data.assistant.provider, model=data.assistant.parse_model, system=self.prompt(),
            prompt="CAD layer names:\n" + "\n".join(f"- {n}" for n in names[:200]), answer=LayerGuesses,
        )  # fmt: skip
        return {g.name: LayerRole(g.role) for g in answer.layers if g.name in names and g.role != "UNKNOWN"}

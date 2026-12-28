"""Shared behaviour of all agents: typed input, typed output, and a record of how it went."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, ClassVar, Generic, TypeVar

from pydantic import BaseModel, ConfigDict

from shared.contracts.common import AgentResult, Issue
from shared.enums import Severity


class AgentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)


I = TypeVar("I", bound=AgentInput)  # noqa: E741
O = TypeVar("O")  # noqa: E741


class AgentStopped(ValueError):
    """The agent needs something from the user before it can go on."""

    def __init__(self, issues: list[Issue]) -> None:
        super().__init__("; ".join(i.message for i in issues))
        self.issues = issues


def stop(code: str, message: str) -> AgentStopped:
    return AgentStopped([Issue(code=code, severity=Severity.ERROR, message=message, needs_user=True)])


class Agent(Generic[I, O]):
    """Subclasses set the class fields and implement :meth:`work`."""

    number: ClassVar[int]
    name: ClassVar[str]
    title: ClassVar[str]
    uses_model: ClassVar[bool] = False
    version: ClassVar[str] = "1.0"

    def work(self, data: I) -> AgentResult[O]:
        raise NotImplementedError

    def run(self, data: I) -> AgentResult[O]:
        started = time.perf_counter()
        try:
            result = self.work(data)
        except AgentStopped as exc:
            result = AgentResult(agent=self.name, ok=False, issues=exc.issues)
        result.duration_ms = round((time.perf_counter() - started) * 1000)
        return result

    def result(self, output: O, **extra: Any) -> AgentResult[O]:
        # Outputs were validated when they were built. model_construct avoids copying large models again.
        return AgentResult.model_construct(
            agent=self.name, agent_version=self.version, contract_version="2.0", ok=True, output=output,
            input_refs=extra.pop("input_refs", {}), evidence=extra.pop("evidence", []),
            assumptions=extra.pop("assumptions", []), issues=extra.pop("issues", []),
            confidence=extra.pop("confidence", None), generator=extra.pop("generator", "deterministic"),
            prompt_version=extra.pop("prompt_version", None), duration_ms=None,
        )  # fmt: skip

    @classmethod
    def prompt(cls) -> str:
        return (Path(__file__).parent / cls.name / "prompt.md").read_text(encoding="utf-8")

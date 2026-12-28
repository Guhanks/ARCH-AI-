"""Which model does which job, and whether a project may use one at all."""

from __future__ import annotations

from dataclasses import dataclass

from ai_engine.llm.providers import GeminiProvider, Provider


@dataclass(frozen=True)
class Assistant:
    """A provider plus the model chosen for each kind of task."""

    provider: Provider
    design_model: str
    parse_model: str


def assistant(project_allows_ai: bool) -> Assistant | None:
    """None means: use the rules. That is the case without a key, or without the owner's permission."""
    from backend.app.core.config import get_settings

    s = get_settings()
    if not (project_allows_ai and s.ai_available):
        return None
    return Assistant(
        GeminiProvider(s.gemini_api_key.get_secret_value()), s.gemini_design_model, s.gemini_parse_model
    )

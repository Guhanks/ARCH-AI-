"""Ask a model for JSON and accept it only if our own schema does."""

from __future__ import annotations

import json
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from ai_engine.llm.providers import Provider, ProviderError
from ai_engine.llm.retry_policy import ATTEMPTS

T = TypeVar("T", bound=BaseModel)
_KEEP = {"type", "properties", "required", "items", "enum", "description", "minimum", "maximum", "maxItems", "minItems"}


def schema_for(model: type[BaseModel]) -> dict[str, Any]:
    """A flat schema: no references, no unions, only widely supported keywords.

    The answer is validated against the full model afterwards, so nothing is lost by
    leaving a rule out here.
    """
    full = model.model_json_schema()
    return _tidy(full, full.get("$defs", {}))


def _tidy(node: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    if "$ref" in node:
        return _tidy({**defs[node["$ref"].rsplit("/", 1)[1]], **{k: v for k, v in node.items() if k == "description"}}, defs)
    if "anyOf" in node:
        choices = [c for c in node["anyOf"] if c.get("type") != "null"]
        return _tidy({**choices[0], **{k: v for k, v in node.items() if k == "description"}}, defs)
    if "const" in node:
        return {"type": "string", "enum": [node["const"]]}
    out = {k: v for k, v in node.items() if k in _KEEP}
    if "properties" in out:
        out["properties"] = {k: _tidy(v, defs) for k, v in out["properties"].items()}
    if "items" in out:
        out["items"] = _tidy(out["items"], defs)
    return out


def ask(provider: Provider, *, model: str, system: str, prompt: str, answer: type[T]) -> T:
    """Raises :class:`ProviderError` when no valid answer was obtained."""
    schema, problem, text = schema_for(answer), "", prompt
    for _ in range(ATTEMPTS):
        try:
            raw = provider.complete(model=model, system=system, prompt=text, schema=schema)
            return answer.model_validate(_without_nulls(json.loads(raw)))
        except ProviderError as exc:
            if not exc.retry:
                raise
            problem = str(exc)
        except (json.JSONDecodeError, ValidationError) as exc:
            problem = _short(exc)
            text = f"{prompt}\n\nYour last answer was not valid: {problem}\nAnswer again with JSON that follows the schema."
    raise ProviderError(f"The model gave no usable answer: {problem}")


def _without_nulls(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _without_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [_without_nulls(v) for v in value]
    return value


def _short(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5])
    return "it was not JSON"

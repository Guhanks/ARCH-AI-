"""Prove that the Gemini key and both model names in .env work.

    python -m scripts.check_gemini

Makes one very small request per model. Nothing from any project is sent. The key is never printed.
"""

from __future__ import annotations

import sys
import time

from pydantic import BaseModel

from ai_engine.llm.providers import GeminiProvider, Provider, ProviderError
from ai_engine.llm.structured_output import ask


class Answer(BaseModel):
    roof: str
    storeys: int


SYSTEM = "You answer with JSON only."
PROMPT = "A house has a flat roof and two storeys. Return the roof type as one lower-case word, and the number of storeys."


def check(provider: Provider, models: dict[str, str], say=print) -> bool:
    good = True
    for job, model in models.items():
        began = time.perf_counter()
        try:
            answer = ask(provider, model=model, system=SYSTEM, prompt=PROMPT, answer=Answer)
        except ProviderError as exc:
            say(f"FAILED  {job}: {model}: {exc}")
            good = False
            continue
        right = answer.storeys == 2 and "flat" in answer.roof.lower()
        good &= right
        took = time.perf_counter() - began
        say(f"{'OK    ' if right else 'WRONG '}  {job}: {model}: {answer.model_dump()} in {took:.1f} s")
    return good


def main() -> int:
    from backend.app.core.config import get_settings

    s = get_settings()
    if not s.ai_available:
        print("No key yet. Put GEMINI_API_KEY=... in .env, then run this again. Until then the built-in rules do the work.")
        return 2
    models = {"designs": s.gemini_design_model, "reading change requests": s.gemini_parse_model}
    if not check(GeminiProvider(s.gemini_api_key.get_secret_value(), timeout_s=60), models):
        return 1
    print("Gemini works. Restart the workers, then allow AI in a project's settings to use it there.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

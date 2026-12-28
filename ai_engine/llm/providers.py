"""Model providers. Only this file knows about a vendor's SDK."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


class ProviderError(RuntimeError):
    """The model could not be used. ``retry`` says whether trying again may help."""

    def __init__(self, message: str, retry: bool = False) -> None:
        super().__init__(message)
        self.retry = retry


@runtime_checkable
class Provider(Protocol):
    name: str

    def complete(self, *, model: str, system: str, prompt: str, schema: dict[str, Any]) -> str:
        """Return JSON text that should match ``schema``."""
        ...


class GeminiProvider:
    """Google Gemini through the official ``google-genai`` package.

    Not yet tried against the live service: that needs a key. ``scripts/check_gemini.py``
    makes one small call to prove a key and both model names.
    """

    name = "gemini"

    def __init__(self, api_key: str, timeout_s: int = 90, base_url: str | None = None) -> None:
        from google import genai
        from google.genai import types

        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_s * 1000, base_url=base_url))

    def complete(self, *, model: str, system: str, prompt: str, schema: dict[str, Any]) -> str:
        try:
            answer = self._client.interactions.create(
                model=model,
                system_instruction=system,
                input=prompt,
                response_format={"type": "text", "mime_type": "application/json", "schema": schema},
            )
        except Exception as exc:  # the SDK raises several unrelated error families
            code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
            if isinstance(code, int):
                # The SDK has already retried temporary errors by itself.
                raise ProviderError(_plain(code)) from exc
            raise ProviderError(f"Gemini could not be reached ({type(exc).__name__}).", retry=True) from exc
        if not answer.output_text:
            raise ProviderError("Gemini returned no answer.", retry=True)
        return answer.output_text


def _plain(code: int | None) -> str:
    return {
        400: "Gemini rejected the request.",
        401: "The Gemini key is not valid.",
        403: "The Gemini key is not allowed to use this model.",
        404: "That Gemini model name does not exist.",
        429: "The Gemini usage limit was reached.",
    }.get(code or 0, f"Gemini answered with error {code}.")

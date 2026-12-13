"""Async Gemini REST Structured Outputs Client with deterministic offline fallback."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ai_trading_manager.schemas.agents import LlmMode

T = TypeVar("T", bound=BaseModel)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_TIMEOUT_SECONDS = 20.0


def _sanitize_schema_node(node: Any, defs: dict[str, Any]) -> Any:
    """Recursively inline $defs/$ref and strip keys rejected by Gemini responseSchema."""
    if isinstance(node, list):
        return [_sanitize_schema_node(item, defs) for item in node]
    if not isinstance(node, dict):
        return node

    if "$ref" in node:
        ref_key = str(node["$ref"]).rsplit("/", 1)[-1]
        resolved = defs.get(ref_key, {})
        return _sanitize_schema_node(resolved, defs)

    if "anyOf" in node and isinstance(node["anyOf"], list):
        non_null = [
            opt
            for opt in node["anyOf"]
            if not (isinstance(opt, dict) and opt.get("type") == "null")
        ]
        if non_null:
            sanitized = _sanitize_schema_node(non_null[0], defs)
            if isinstance(sanitized, dict) and len(non_null) < len(node["anyOf"]):
                sanitized["nullable"] = True
            return sanitized

    cleaned: dict[str, Any] = {}
    ignored_keys = {"$defs", "$schema", "title", "additionalProperties", "default"}
    for key, val in node.items():
        if key in ignored_keys:
            continue
        cleaned[key] = _sanitize_schema_node(val, defs)
    return cleaned


def _sanitize_schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Produce a Gemini-compatible OpenAPI JSON schema from a Pydantic v2 model schema."""
    defs = schema.get("$defs", {})
    result = _sanitize_schema_node(schema, defs if isinstance(defs, dict) else {})
    return result if isinstance(result, dict) else {}


class GeminiStructuredClient:
    """Async Gemini API adapter enforcing Pydantic v2 structured JSON outputs."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-2.5-flash",
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._transport = transport
        self._timeout = timeout_seconds
        self.recorded_prompts: list[tuple[str, str]] = []

    @property
    def mode(self) -> LlmMode:
        """Return whether live Gemini credentials are configured."""
        return "gemini" if self._api_key else "offline_mock"

    async def generate_structured(
        self,
        agent_name: str,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        fallback_factory: Callable[[], T],
    ) -> tuple[T, LlmMode]:
        """Call Gemini REST generateContent with JSON schema or return offline mock."""
        self.recorded_prompts.append((agent_name, user_prompt))

        if not self._api_key:
            return fallback_factory(), "offline_mock"

        url = f"{GEMINI_API_BASE}/{self._model}:generateContent"
        response_schema = _sanitize_schema_for_gemini(response_model.model_json_schema())
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseSchema": response_schema,
            },
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = await client.post(url, json=body, headers=headers)
                response.raise_for_status()
                payload = response.json()

            raw_text = payload["candidates"][0]["content"]["parts"][0]["text"]
            validated = response_model.model_validate_json(raw_text)
            return validated, "gemini"
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, ValidationError):
            return fallback_factory(), "offline_mock"

"""Async Gemini REST Structured Outputs Client with deterministic offline fallback."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ai_trading_manager.schemas.agents import LlmMode

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_TIMEOUT_SECONDS = 45.0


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
        if key == "properties" and isinstance(val, dict):
            # Preserve exact object property names (e.g., a field literally named "title").
            cleaned["properties"] = {
                prop_name: _sanitize_schema_node(prop_schema, defs)
                for prop_name, prop_schema in val.items()
            }
            continue
        if key in ignored_keys:
            continue
        cleaned[key] = _sanitize_schema_node(val, defs)
    return cleaned


def _sanitize_schema_for_gemini(schema: dict[str, Any]) -> dict[str, Any]:
    """Produce a Gemini-compatible OpenAPI JSON schema from a Pydantic v2 model schema."""
    defs = schema.get("$defs", {})
    result = _sanitize_schema_node(schema, defs if isinstance(defs, dict) else {})
    return result if isinstance(result, dict) else {}


def _strip_json_fences(raw_text: str) -> str:
    """Strip accidental markdown code fences around JSON output."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            return "\n".join(lines[1:-1]).strip()
    return text


class GeminiStructuredClient:
    """Async Gemini API adapter enforcing Pydantic v2 structured JSON outputs."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-3.5-flash-lite",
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
            validated = response_model.model_validate_json(_strip_json_fences(raw_text))
            return validated, "gemini"
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Gemini HTTP %s in %s (model=%s): %s — falling back to offline_mock.",
                exc.response.status_code,
                agent_name,
                self._model,
                exc.response.text[:300],
            )
            return fallback_factory(), "offline_mock"
        except (
            httpx.HTTPError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            ValidationError,
        ) as exc:
            logger.warning(
                "Gemini structured generation failed in %s (model=%s, %s: %s) "
                "— falling back to offline_mock.",
                agent_name,
                self._model,
                type(exc).__name__,
                exc,
            )
            return fallback_factory(), "offline_mock"

    async def generate_grounded_news_digest(
        self,
        trading_date: str,
        spot_price: str,
        calendar_context: str = "",
    ) -> str | None:
        """Step 1 grounding call using Google Search (plain text only, no responseSchema)."""
        if not self._api_key:
            return None

        system_prompt = (
            "You are a concise macroeconomic & commodities news researcher for Gold (XAU/USD). "
            "Summarize today's breaking catalysts covering spot gold, Federal Reserve / FOMC, "
            "US inflation/employment releases, Treasury yields, and major geopolitical drivers "
            "in 4-6 factual bullet points."
        )
        cal_section = f"Upcoming USD Calendar:\n{calendar_context}\n" if calendar_context else ""
        user_prompt = (
            f"Trading Date: {trading_date} | Spot XAU/USD: {spot_price}\n"
            f"{cal_section}"
            "Search live financial news for today's top XAU/USD, Fed, US CPI/NFP, and USD "
            "macro catalysts and return a concise plain-text bullet digest."
        )
        self.recorded_prompts.append(("agents/news_grounding", user_prompt))

        url = f"{GEMINI_API_BASE}/{self._model}:generateContent"
        # Gemini rejects google_search when combined with responseSchema / JSON MIME.
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {"temperature": 0.2},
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

            parts = payload["candidates"][0]["content"]["parts"]
            text_chunks = [
                str(part["text"]).strip()
                for part in parts
                if isinstance(part, dict) and part.get("text")
            ]
            digest = "\n".join(chunk for chunk in text_chunks if chunk).strip()
            return digest or None
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Gemini live news grounding HTTP %s (model=%s): %s; proceeding without web digest.",
                exc.response.status_code,
                self._model,
                exc.response.text[:300],
            )
            return None
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            logger.warning(
                "Gemini live news grounding failed (%s: %s); proceeding without web digest.",
                type(exc).__name__,
                exc,
            )
            return None

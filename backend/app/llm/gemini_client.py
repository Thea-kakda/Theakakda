"""Thin, typed wrapper around the official Google Gen AI Python SDK.

Only this module talks to Gemini. It keeps the API key server-side, uses the
documented ``client.aio.models.generate_content`` call, applies an outbound
timeout, and converts provider failures into a small set of internal errors the
service layer can map to HTTP responses. Nothing here re-raises raw SDK
exceptions or leaks credentials/messages.
"""
from __future__ import annotations

import asyncio
from typing import Optional

from google import genai
from google.genai import types

from app.core.config import settings


class GeminiError(Exception):
    """Base class for provider problems (never surfaced verbatim to clients)."""


class NotConfiguredError(GeminiError):
    """No API key is configured on the server."""


class TimeoutError_(GeminiError):
    """The provider call exceeded the configured outbound timeout."""


class ProviderError(GeminiError):
    """The provider returned an error or an unusable response."""


class EmptyResponseError(GeminiError):
    """The provider responded successfully but produced no text."""


_client: Optional[genai.Client] = None


def get_client() -> genai.Client:
    """Lazily build a single client from server-side settings."""
    global _client
    if not settings.configured:
        raise NotConfiguredError("GEMINI_API_KEY is not configured on the server.")
    if _client is None:
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


async def generate(prompt: str, system_instruction: str) -> str:
    """Send one turn to Gemini and return the text reply.

    ``prompt`` is the trusted context plus the visitor's UNTRUSTED message, already
    assembled by the service. The visitor's original Unicode is preserved (no
    pre-translation). Raises a :class:`GeminiError` subclass on any failure.
    """
    client = get_client()
    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=settings.temperature,
        max_output_tokens=settings.max_output_tokens,
    )
    try:
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=config,
            ),
            timeout=settings.outbound_timeout,
        )
    except asyncio.TimeoutError as exc:
        raise TimeoutError_("Gemini request timed out.") from exc
    except NotConfiguredError:
        raise
    except Exception as exc:  # SDK/network error -> classified, details not leaked
        raise ProviderError("Gemini request failed.") from exc

    text = _extract_text(response)
    if not text or not text.strip():
        raise EmptyResponseError("Gemini returned an empty response.")
    return text.strip()


def _extract_text(response) -> str:
    """Best-effort text extraction that tolerates blocked/absent candidates."""
    # The SDK exposes a convenience `.text`; fall back to the candidate parts.
    try:
        direct = getattr(response, "text", None)
        if direct:
            return direct
    except Exception:
        pass
    try:
        parts = response.candidates[0].content.parts
        return "".join(getattr(p, "text", "") or "" for p in parts)
    except (AttributeError, IndexError, TypeError):
        return ""

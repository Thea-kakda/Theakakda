"""Telegram Bot API delivery for the contact form.

Only this module talks to Telegram. The bot token and target chat id stay
server-side (read from ``backend/.env``); the browser never sees either. We use
the documented ``sendMessage`` HTTP method through an async ``httpx`` client with
an outbound timeout, and convert failures into a small set of internal errors so
the route can return safe responses without leaking upstream details.
"""
from __future__ import annotations

import asyncio

import httpx

from app.core.config import settings


class TelegramError(Exception):
    """Base class for delivery problems (never surfaced verbatim to clients)."""


class NotConfiguredError(TelegramError):
    """Bot token or chat id is not configured on the server."""


class TimeoutError_(TelegramError):
    """The Telegram request exceeded the configured outbound timeout."""


class ProviderError(TelegramError):
    """Telegram returned an error response or an unusable status."""


def _endpoint() -> str:
    return f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"


# Telegram's sendMessage hard limit for a text message.
_TELEGRAM_MAX_LEN = 4096
_SITE_NAME = "Thea Kakda — Portfolio"


def format_message(name: str, email: str, message: str) -> str:
    """Compose the plain-text notification delivered to the owner's chat.

    All form values are treated as untrusted text; we never set parse_mode, so
    nothing is reinterpreted as Telegram markup (avoids format injection).
    """
    text = (
        f"\U0001F4E9 New message via {_SITE_NAME}\n\n"
        f"Name: {name}\n"
        f"Email: {email}\n\n"
        f"{message}"
    )
    if len(text) > _TELEGRAM_MAX_LEN:
        text = text[: _TELEGRAM_MAX_LEN - 1] + "\u2026"
    return text


async def send(text: str) -> None:
    """Deliver ``text`` to the configured chat. Raises a ``TelegramError`` subclass.

    Unicode (including Khmer) is passed through unchanged; ``sendMessage`` is
    called without ``parse_mode`` so the visitor's raw text is never reinterpreted
    as markup.
    """
    if not settings.telegram_configured:
        raise NotConfiguredError("Telegram delivery is not configured on the server.")

    payload = {"chat_id": settings.telegram_chat_id, "text": text}
    try:
        async with httpx.AsyncClient(timeout=settings.outbound_timeout) as client:
            response = await asyncio.wait_for(
                client.post(_endpoint(), json=payload),
                timeout=settings.outbound_timeout,
            )
    except asyncio.TimeoutError as exc:
        raise TimeoutError_("Telegram request timed out.") from exc
    except httpx.HTTPError as exc:  # network / transport error -> classified
        raise ProviderError("Telegram request failed.") from exc

    # Telegram returns {"ok": true/false}. Do not log or echo the body further.
    try:
        data = response.json()
    except ValueError:
        raise ProviderError("Telegram returned an unparseable response.") from None

    if response.status_code != 200 or not data.get("ok"):
        raise ProviderError("Telegram rejected the message.")

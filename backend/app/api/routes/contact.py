"""Contact route: POST /api/contact.

Forwards a validated contact-form message to the owner via Telegram. The bot
token and chat id live only on the server; the client just sends name/email/
message. Applies per-client rate limiting (forms are a common spam vector),
enforces fixed input limits with correct status codes, and maps internal
delivery errors to safe, non-technical JSON responses (never leaking config,
tokens, or upstream bodies).
"""
from __future__ import annotations

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core import rate_limit
from app.core.config import settings
from app.notify import telegram
from app.schemas.contact import ContactRequest, ContactResponse

router = APIRouter()

# Client/server limit contract (kept identical to js/contact.js).
MAX_NAME = 100
MAX_EMAIL = 254
MAX_MESSAGE = 3000
# Hard cap on the JSON body we are willing to parse (bytes).
MAX_BODY_BYTES = 16_384


def _err(code: str, message: str, status_code: int) -> JSONResponse:
    """Consistent, safe error shape: { ok:false, code, error } (no secrets)."""
    return JSONResponse(status_code=status_code, content={"ok": False, "code": code, "error": message})


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    ip = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    # Namespace separately from chat so the two limits don't share a bucket.
    return f"contact:{ip}"


@router.post(
    "/api/contact",
    response_model=ContactResponse,
    responses={
        400: {"description": "Invalid input"},
        413: {"description": "Input too long"},
        429: {"description": "Rate limited"},
        502: {"description": "Delivery failed"},
        503: {"description": "Contact not configured"},
        504: {"description": "Delivery timed out"},
    },
)
async def contact(payload: ContactRequest, request: Request):
    # Reject oversized bodies before doing any further work.
    try:
        declared = int(request.headers.get("content-length") or 0)
    except ValueError:
        declared = 0
    if declared and declared > MAX_BODY_BYTES:
        return _err("too_long", "Your submission is too large.", status.HTTP_413_CONTENT_TOO_LARGE)

    # Configuration gate: never reveal which variable is missing.
    if not settings.telegram_configured:
        return _err("not_configured", "Contact form is not configured on the server.", status.HTTP_503_SERVICE_UNAVAILABLE)

    if not rate_limit.allow(_client_key(request)):
        return _err("rate_limited", "Too many messages. Please slow down.", status.HTTP_429_TOO_MANY_REQUESTS)

    # Enforce the input limits here so we can distinguish 400 (invalid) from 413 (too long).
    name, email, message = payload.name, payload.email, payload.message
    if not name or not message or len(email) < 3:
        return _err("invalid_input", "Please complete all required fields.", status.HTTP_400_BAD_REQUEST)
    if len(name) > MAX_NAME or len(email) > MAX_EMAIL or len(message) > MAX_MESSAGE:
        return _err("too_long", "One of the fields exceeds the allowed length.", status.HTTP_413_CONTENT_TOO_LARGE)

    text = telegram.format_message(name, email, message)
    try:
        await telegram.send(text)
    except telegram.NotConfiguredError:
        return _err("not_configured", "Contact form is not configured on the server.", status.HTTP_503_SERVICE_UNAVAILABLE)
    except telegram.TimeoutError_:
        return _err("delivery_timeout", "Sorry, your message couldn't be sent right now. Please try again.", status.HTTP_504_GATEWAY_TIMEOUT)
    except telegram.TelegramError:
        # Do not surface upstream error bodies or details.
        return _err("delivery_failed", "Sorry, your message couldn't be sent right now. Please try again.", status.HTTP_502_BAD_GATEWAY)

    return ContactResponse(ok=True)

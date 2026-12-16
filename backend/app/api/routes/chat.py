"""Chat route: POST /api/assistant/chat (plus a health probe).

The endpoint validates via schema, applies per-client rate limiting, calls the
LLM service, and maps internal provider errors to safe HTTP responses. It never
accepts a client-supplied system prompt or trusted context, and never logs or
returns secrets.
"""
from __future__ import annotations

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core import rate_limit
from app.core.config import settings
from app.llm import service
from app.llm.gemini_client import (
    EmptyResponseError,
    GeminiError,
    NotConfiguredError,
    ProviderError,
    TimeoutError_,
)
from app.schemas.chat import ChatRequest, ChatResponse

router = APIRouter()

# Assistant-facing messages are server-side bilingual but returned as a single
# language chosen by the client UI through the `lang` hint; the generic error
# text is intentionally short and non-technical.
_ERR_UNAVAILABLE = "Sorry, I couldn't get a response right now. Please try again."


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.get("/api/assistant/health")
async def health() -> dict:
    return {
        "status": "ok",
        "configured": settings.configured,
        "model": settings.gemini_model if settings.configured else None,
    }


@router.post(
    "/api/assistant/chat",
    response_model=ChatResponse,
    responses={
        400: {"description": "Invalid message"},
        413: {"description": "Message too long"},
        429: {"description": "Rate limited"},
        502: {"description": "Assistant unavailable"},
        503: {"description": "Assistant not configured"},
        504: {"description": "Assistant timed out"},
    },
)
async def chat(payload: ChatRequest, request: Request):
    if not settings.configured:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"ok": False, "error": "Assistant is not configured on the server."},
        )

    if not rate_limit.allow(_client_key(request)):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"ok": False, "error": "Too many requests. Please slow down."},
        )

    try:
        history_dicts = [{"role": t.role, "text": t.text} for t in payload.history]
        result = await service.answer(payload.message, payload.lang, history=history_dicts)
    except NotConfiguredError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"ok": False, "error": "Assistant is not configured on the server."},
        )
    except TimeoutError_:
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={"ok": False, "error": _ERR_UNAVAILABLE},
        )
    except (ProviderError, EmptyResponseError, GeminiError):
        # Do not surface upstream error bodies or exception details.
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"ok": False, "error": _ERR_UNAVAILABLE},
        )

    return ChatResponse(ok=True, reply=result["reply"], lang=result["lang"])

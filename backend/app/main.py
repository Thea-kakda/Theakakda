"""FastAPI application entrypoint.

Wires the chat router, restrictive CORS, a consistent JSON error shape for
validation failures, and (optionally) same-origin serving of the static
front-end so the portfolio and API can share one origin in dev and small
deployments.

Run (from backend/):
    uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import chat as chat_routes
from app.api.routes import contact as contact_routes
from app.core.config import settings

app = FastAPI(
    title="Thea Kakda Portfolio Assistant",
    description="Gemini-backed, bilingual (Khmer/English) portfolio assistant.",
    version="1.0.0",
)

# --- CORS: only the explicitly allowed origins may call the API -------------
_allowed = sorted(settings.allowed_origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed,           # empty list => no cross-origin allowed
    allow_credentials=False,
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)

# --- Routers ----------------------------------------------------------------
app.include_router(chat_routes.router)
app.include_router(contact_routes.router)


@app.exception_handler(RequestValidationError)
async def _validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return a single, clean JSON error instead of echoing field details."""
    msg = "The submitted information is invalid. Please check the fields and try again."
    # Surface the most specific validator message when available.
    for err in exc.errors():
        loc = err.get("loc") or ()
        if loc and loc[0] == "body" and err.get("msg"):
            msg = err["msg"].lstrip("Value error, ").strip() or msg
            break
    return JSONResponse(status_code=400, content={"ok": False, "code": "invalid_input", "error": msg})


@app.get("/api/health")
async def health() -> dict:
    """Alias of the assistant health probe for convenience."""
    return await chat_routes.health()


# --- Optional: serve the static front-end from the same origin --------------
def _mount_static() -> None:
    if not settings.enable_static:
        return
    root = settings.static_root
    if not os.path.isdir(root):
        return
    # Mount ONLY known, safe asset subdirectories (never backend/ or .env).
    for sub in ("css", "js", "assets", "data"):
        target = os.path.join(root, sub)
        if os.path.isdir(target):
            app.mount(f"/{sub}", StaticFiles(directory=target), name=sub)

    index = os.path.join(root, "index.html")
    if os.path.isfile(index):
        @app.get("/", include_in_schema=False)
        async def _index() -> FileResponse:
            return FileResponse(index)


_mount_static()

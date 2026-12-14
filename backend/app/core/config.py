"""Server-side configuration.

All secrets and tuning come from environment variables (optionally loaded from
``backend/.env``). Values are read once at import into a ``Settings`` instance so
the rest of the codebase has a single, typed source of configuration. Tests may
mutate fields on this object to simulate an unconfigured server.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

# backend/ is three levels up from this file (app/core/config.py).
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_REPO_ROOT = os.path.dirname(_BACKEND_DIR)

try:  # Load .env without overriding explicitly set process env vars.
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BACKEND_DIR, ".env"), override=False)
except ImportError:  # pragma: no cover - python-dotenv is a declared dependency
    pass


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _origins() -> set[str]:
    raw = os.environ.get("ALLOWED_ORIGINS", "")
    return {o.strip() for o in raw.split(",") if o.strip()}


@dataclass
class Settings:
    # Gemini (key never leaves the server).
    gemini_api_key: str = os.environ.get("GEMINI_API_KEY", "").strip()
    # No model is assumed to be valid; override GEMINI_MODEL with a model the
    # account actually has access to. Kept configurable on purpose.
    gemini_model: str = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash").strip()

    # Telegram delivery for the contact form (bot token + target chat never
    # reach the browser). Both are required for the form to deliver messages.
    telegram_bot_token: str = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    telegram_chat_id: str = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    # HTTP / security.
    port: int = _int("PORT", 8000)
    allowed_origins: set[str] = field(default_factory=_origins)
    rate_limit_count: int = _int("RATE_LIMIT_COUNT", 12)
    rate_limit_window: float = _float("RATE_LIMIT_WINDOW", 60.0)

    # Request / generation limits.
    max_input_len: int = _int("MAX_INPUT_LEN", 2000)
    max_output_tokens: int = _int("MAX_OUTPUT_TOKENS", 800)
    temperature: float = _float("TEMPERATURE", 0.3)
    outbound_timeout: float = _float("OUTBOUND_TIMEOUT", 20.0)

    # Optional: let FastAPI also serve the static front-end (same-origin, dev/prod).
    enable_static: bool = os.environ.get("ENABLE_STATIC", "1").strip() not in ("0", "false", "False")
    static_root: str = _REPO_ROOT

    @property
    def configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


settings = Settings()

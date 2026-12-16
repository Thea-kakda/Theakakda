"""Validated request / response models for the assistant chat endpoint.

Validation is intentionally Unicode-safe: Khmer input is measured by characters
(code points), never rejected for containing non-ASCII text.
"""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.core.config import settings

_ALLOWED_LANGS = {"en", "km"}
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

MAX_HISTORY_TURNS = 20        # up to 10 user+assistant exchanges
MAX_HISTORY_TOTAL_CHARS = 12_000


def sanitize_text(value: str) -> str:
    """Strip ASCII control characters (keeping newlines/tabs) and outer whitespace."""
    return _CONTROL_CHARS_RE.sub("", value).strip()


class HistoryTurn(BaseModel):
    role: Literal["user", "assistant", "model"]
    text: str = Field(..., min_length=1, max_length=100_000)

    @field_validator("text")
    @classmethod
    def _validate_turn_text(cls, v: str) -> str:
        cleaned = sanitize_text(v)
        if not cleaned:
            raise ValueError("history message must not be empty")
        if len(cleaned) > settings.max_input_len:
            raise ValueError(f"history message exceeds the maximum length of {settings.max_input_len} characters")
        return cleaned


class ChatRequest(BaseModel):
    # Generous ceiling; the actual limit is enforced in the validator so the
    # number tracks configuration (MAX_INPUT_LEN).
    message: str = Field(..., min_length=1, max_length=100_000, description="Visitor message (Khmer, English, or mixed).")
    lang: Optional[str] = Field(default=None, description="Optional page-language hint ('en' or 'km').")
    history: list[HistoryTurn] = Field(default_factory=list, description="Bounded recent conversation turns.")

    @field_validator("message")
    @classmethod
    def _validate_message(cls, v: str) -> str:
        stripped = sanitize_text(v)
        if not stripped:
            raise ValueError("message must not be empty")
        if len(stripped) > settings.max_input_len:
            raise ValueError(f"message exceeds the maximum length of {settings.max_input_len} characters")
        return stripped

    @field_validator("lang")
    @classmethod
    def _validate_lang(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip().lower()
        return v if v in _ALLOWED_LANGS else None

    @field_validator("history")
    @classmethod
    def _validate_history(cls, v: list[HistoryTurn]) -> list[HistoryTurn]:
        if len(v) > MAX_HISTORY_TURNS:
            raise ValueError(f"conversation history exceeds the maximum of {MAX_HISTORY_TURNS} messages")
        total = sum(len(turn.text) for turn in v)
        if total > MAX_HISTORY_TOTAL_CHARS:
            raise ValueError(f"conversation history exceeds the maximum payload size of {MAX_HISTORY_TOTAL_CHARS} characters")
        return v


class ChatResponse(BaseModel):
    ok: bool = True
    reply: str
    lang: str = "en"


class ErrorResponse(BaseModel):
    ok: bool = False
    error: str

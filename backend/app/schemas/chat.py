"""Validated request / response models for the assistant chat endpoint.

Validation is intentionally Unicode-safe: Khmer input is measured by characters
(code points), never rejected for containing non-ASCII text.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.core.config import settings

_ALLOWED_LANGS = {"en", "km"}


class ChatRequest(BaseModel):
    # Generous ceiling; the actual limit is enforced in the validator so the
    # number tracks configuration (MAX_INPUT_LEN).
    message: str = Field(..., min_length=1, max_length=100_000, description="Visitor message (Khmer, English, or mixed).")
    lang: Optional[str] = Field(default=None, description="Optional page-language hint ('en' or 'km').")

    @field_validator("message")
    @classmethod
    def _validate_message(cls, v: str) -> str:
        stripped = v.strip()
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


class ChatResponse(BaseModel):
    ok: bool = True
    reply: str
    lang: str = "en"


class ErrorResponse(BaseModel):
    ok: bool = False
    error: str

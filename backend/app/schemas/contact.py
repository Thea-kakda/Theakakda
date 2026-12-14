"""Validated request / response models for the contact endpoint.

Validation mirrors the front-end rules and is Unicode-safe: Khmer input is
measured by characters (code points), never rejected for containing non-ASCII
text. Length ceilings are intentionally generous here; the route enforces the
contact-specific limits (name 1-100, email 3-254, message 1-3000) so it can
return the correct status code (400 vs 413) rather than a generic 422/400.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class ContactRequest(BaseModel):
    # Reject any unexpected keys (token/chat_id/etc. must never arrive from a client).
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., max_length=10_000)
    email: str = Field(..., max_length=10_000)
    message: str = Field(..., max_length=1_000_000)

    @field_validator("name", "email", "message")
    @classmethod
    def _strip(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("field must be a string")
        return v.strip()

    @field_validator("email")
    @classmethod
    def _validate_email(cls, v: str) -> str:
        if not _EMAIL_RE.match(v):
            raise ValueError("email is not valid")
        return v


class ContactResponse(BaseModel):
    ok: bool = True

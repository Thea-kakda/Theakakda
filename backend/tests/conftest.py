"""Shared pytest fixtures.

Gemini is ALWAYS mocked here so the routine test run never consumes live API
quota and never needs a real key. These are deterministic tests; they do NOT
prove Khmer fluency (that requires manual evaluation — see README).
"""
from __future__ import annotations

import os
import sys

# Make `import app...` work regardless of pytest's invocation directory.
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Configure a deterministic environment BEFORE the app package is imported.
os.environ.setdefault("GEMINI_API_KEY", "test-key-not-real")
os.environ.setdefault("GEMINI_MODEL", "gemini-test-model")
os.environ.setdefault("ALLOWED_ORIGINS", "http://localhost:8000")
os.environ["ENABLE_STATIC"] = "0"      # don't mount the front-end during tests
os.environ["RATE_LIMIT_COUNT"] = "1000"  # generous default; specific tests lower it
os.environ["MAX_INPUT_LEN"] = "2000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import rate_limit  # noqa: E402
from app.llm import gemini_client  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    rate_limit.reset()
    yield
    rate_limit.reset()


@pytest.fixture()
def client():
    with TestClient(fastapi_app) as c:
        yield c


@pytest.fixture()
def fake_gemini(monkeypatch):
    """Patch the single Gemini entry point.

    Returns a helper to set the canned behaviour. Tests call
    ``fake_gemini(text)`` or ``fake_gemini(exc=SomeError())``.
    """
    state: dict = {"calls": [], "impl": None}

    async def _generate(prompt: str, system_instruction: str, history: list | None = None) -> str:
        state["calls"].append({"prompt": prompt, "system": system_instruction, "history": history})
        impl = state["impl"]
        if isinstance(impl, Exception):
            raise impl
        if callable(impl):
            return impl(prompt, system_instruction)
        return impl  # a string

    monkeypatch.setattr(gemini_client, "generate", _generate)

    def _set(impl):
        state["impl"] = impl

    _set("fallback reply")
    # Expose the recorded calls for assertions.
    _set.calls = state["calls"]  # type: ignore[attr-defined]
    return _set

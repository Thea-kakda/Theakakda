"""Contact endpoint tests (Telegram delivery mocked; no real network)."""
from __future__ import annotations

import pytest

from app.core.config import settings
from app.notify import telegram

CONTACT = "/api/contact"

VALID = {
    "name": "Sokha Chea",
    "email": "sokha@example.com",
    "message": "I would like to discuss a web project with you.",
}


@pytest.fixture()
def telegram_on(monkeypatch):
    """Configure Telegram and stub the single outbound send call."""
    monkeypatch.setattr(settings, "telegram_bot_token", "123:fake-token-secret")
    monkeypatch.setattr(settings, "telegram_chat_id", "42")

    calls: list[str] = []

    async def _send(text: str) -> None:
        calls.append(text)

    monkeypatch.setattr(telegram, "send", _send)
    _send.calls = calls  # type: ignore[attr-defined]
    return _send


# --- Configuration gate -----------------------------------------------------
def test_unconfigured_returns_503(client, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    monkeypatch.setattr(settings, "telegram_chat_id", "")
    r = client.post(CONTACT, json=VALID)
    assert r.status_code == 503
    body = r.json()
    assert body["ok"] is False and body["code"] == "not_configured"


# --- Happy path -------------------------------------------------------------
def test_valid_message_delivers(client, telegram_on):
    r = client.post(CONTACT, json=VALID)
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    assert len(telegram_on.calls) == 1
    sent = telegram_on.calls[0]
    assert "Sokha Chea" in sent and "sokha@example.com" in sent
    assert "web project" in sent


def test_token_never_leaks_in_response(client, telegram_on):
    r = client.post(CONTACT, json=VALID)
    assert "fake-token-secret" not in r.text
    assert settings.telegram_bot_token not in r.text


# --- Validation -------------------------------------------------------------
def test_empty_name_rejected(client, telegram_on):
    r = client.post(CONTACT, json={**VALID, "name": "   "})
    assert r.status_code == 400
    assert r.json()["code"] == "invalid_input"
    assert telegram_on.calls == []


def test_invalid_email_rejected(client, telegram_on):
    r = client.post(CONTACT, json={**VALID, "email": "not-an-email"})
    assert r.status_code == 400
    assert telegram_on.calls == []


def test_empty_message_rejected(client, telegram_on):
    r = client.post(CONTACT, json={**VALID, "message": ""})
    assert r.status_code == 400
    assert telegram_on.calls == []


def test_missing_field_rejected(client, telegram_on):
    payload = dict(VALID)
    del payload["email"]
    r = client.post(CONTACT, json=payload)
    assert r.status_code == 400
    assert telegram_on.calls == []


def test_unexpected_field_rejected(client, telegram_on):
    # A client must never be able to smuggle chat_id / token into the request.
    r = client.post(CONTACT, json={**VALID, "chat_id": "999", "bot_token": "x"})
    assert r.status_code == 400
    assert telegram_on.calls == []


def test_overlong_message_returns_413(client, telegram_on):
    r = client.post(CONTACT, json={**VALID, "message": "a" * 3001})
    assert r.status_code == 413
    assert r.json()["code"] == "too_long"
    assert telegram_on.calls == []


def test_overlong_name_returns_413(client, telegram_on):
    r = client.post(CONTACT, json={**VALID, "name": "a" * 101})
    assert r.status_code == 413
    assert r.json()["code"] == "too_long"


# --- Wrong method -----------------------------------------------------------
def test_get_not_allowed(client):
    assert client.get(CONTACT).status_code == 405


# --- Unicode / Khmer passthrough --------------------------------------------
def test_khmer_message_is_delivered_verbatim(client, telegram_on):
    khmer = "សូមជួបគ្នាពិភាក្សាគម្រោងវែបសាយ។"
    r = client.post(CONTACT, json={**VALID, "message": khmer})
    assert r.status_code == 200
    assert khmer in telegram_on.calls[0]


# --- Delivery failures (never a false success) ------------------------------
def test_provider_error_maps_to_502_without_leaking(client, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "123:secret")
    monkeypatch.setattr(settings, "telegram_chat_id", "42")

    async def _boom(text: str) -> None:
        raise telegram.ProviderError("telegram 401 Unauthorized secret")

    monkeypatch.setattr(telegram, "send", _boom)
    r = client.post(CONTACT, json=VALID)
    assert r.status_code == 502
    assert r.json()["ok"] is False and r.json()["code"] == "delivery_failed"
    assert "secret" not in r.text and "Unauthorized" not in r.text


def test_timeout_maps_to_504(client, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "123:secret")
    monkeypatch.setattr(settings, "telegram_chat_id", "42")

    async def _slow(text: str) -> None:
        raise telegram.TimeoutError_("timed out")

    monkeypatch.setattr(telegram, "send", _slow)
    r = client.post(CONTACT, json=VALID)
    assert r.status_code == 504
    assert r.json()["ok"] is False


# --- Rate limiting ----------------------------------------------------------
def test_rate_limit_returns_429(client, telegram_on, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_count", 2)
    assert client.post(CONTACT, json=VALID).status_code == 200
    assert client.post(CONTACT, json=VALID).status_code == 200
    r = client.post(CONTACT, json=VALID)
    assert r.status_code == 429
    assert r.json()["code"] == "rate_limited"


# --- Telegram message format safeguard --------------------------------------
def test_telegram_message_truncated_to_limit():
    text = telegram.format_message("N", "e@e.com", "x" * 5000)
    assert len(text) <= 4096

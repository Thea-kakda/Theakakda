"""Khmer-language behaviour tests (Gemini mocked).

These verify the plumbing around Khmer: Unicode is accepted, preserved, tagged
correctly, forwarded verbatim to the model as user content, and returned without
corruption. They do NOT assert the model's Khmer is fluent — that needs manual
evaluation with a live key (see README).
"""
from __future__ import annotations

import re

from app.llm import service

CHAT = "/api/assistant/chat"
_KHMER = re.compile(r"[\u1780-\u17ff]")


def test_detect_language_pure_khmer():
    assert service.detect_language("តើ Thea Kakda ជានរណា?") == "km"


def test_detect_language_english():
    assert service.detect_language("What is FastAPI?") == "en"


def test_detect_language_mixed_prefers_khmer_script():
    assert service.detect_language("សូមពន្យល់ពី FastAPI endpoint។") == "km"


def test_khmer_question_accepted_and_tagged(client, fake_gemini):
    khmer_reply = "ជំនាញរួមមាន Spring Boot, Next.js, React និង PostgreSQL។"
    fake_gemini(khmer_reply)
    r = client.post(CHAT, json={"message": "តើអ្នកអភិវឌ្ឍន៍នេះមានជំនាញអ្វីខ្លះ?"})
    assert r.status_code == 200
    body = r.json()
    assert body["lang"] == "km"
    assert body["reply"] == khmer_reply
    assert _KHMER.search(body["reply"])


def test_unicode_preserved_in_response_header_and_body(client, fake_gemini):
    fake_gemini("តើគម្រោង Smart Coffee & Bakery ERP មានមុខងារអ្វីខ្លះ?")
    r = client.post(CHAT, json={"message": "តើគម្រោង Smart Coffee & Bakery ERP មានមុខងារអ្វីខ្លះ?"})
    assert "application/json" in r.headers["content-type"]
    # httpx decodes JSON as text; Khmer must survive round-trip intact.
    assert r.json()["reply"].startswith("តើគម្រោង")


def test_question_forwarded_verbatim_as_user_content(client, fake_gemini):
    fake_gemini("ok")
    q = "តើ Python FastAPI ភ្ជាប់ជាមួយ Gemini API ដូចម្តេច?"
    client.post(CHAT, json={"message": q})
    assert fake_gemini.calls[0]["prompt"] == q  # no pre-translation / rewriting


def test_english_request_tagged_english(client, fake_gemini):
    fake_gemini("FastAPI is a Python web framework.")
    r = client.post(CHAT, json={"message": "What is FastAPI?", "lang": "en"})
    assert r.json()["lang"] == "en"


def test_explicit_km_hint_without_khmer_script_is_respected(client, fake_gemini):
    fake_gemini("ok")
    r = client.post(CHAT, json={"message": "Tell me about the projects", "lang": "km"})
    assert r.json()["lang"] == "km"


def test_unknown_question_returns_model_gap_message(client, fake_gemini):
    fake_gemini("I don't have verified information about that.")
    r = client.post(CHAT, json={"message": "What is the weather in Tokyo?"})
    assert r.status_code == 200
    assert "verified information" in r.json()["reply"]


def test_long_khmer_message_within_limit_is_accepted(client, fake_gemini):
    fake_gemini("ok")
    msg = ("សួស្ដី " * 200).strip()  # lots of Khmer chars but under 2000
    assert len(msg) <= 2000
    r = client.post(CHAT, json={"message": msg})
    assert r.status_code == 200

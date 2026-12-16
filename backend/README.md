# Portfolio Assistant Backend — FastAPI + Gemini (Khmer / English)

A small, modular Python backend that powers the portfolio chatbot with Google's
Gemini API through the official **`google-genai`** SDK. It answers only about the
documented portfolio and responds in the visitor's language — **Khmer (ខ្មែរ)** or
**English** — including mixed-language questions.

The API key lives **only on the server**. It is never shipped to the browser,
never returned in a response, and never printed to logs.

---

## Architecture

```
backend/
├── app/
│   ├── main.py               FastAPI app: CORS, JSON error shape, optional static serving
│   ├── core/
│   │   ├── config.py         Settings loaded from environment / .env (single source)
│   │   └── rate_limit.py     In-memory per-client rate limiter
│   ├── api/routes/chat.py    POST /api/assistant/chat + /api/assistant/health
│   ├── api/routes/contact.py  POST /api/contact (Telegram delivery)
│   ├── schemas/chat.py       Validated request/response models (Unicode-safe)
│   ├── schemas/contact.py     Contact form validation
│   ├── notify/telegram.py     ONLY module that calls Telegram (typed errors, timeout)
│   └── llm/
│       ├── gemini_client.py   ONLY module that calls Gemini (typed errors, timeout)
│       ├── prompts.py         Server-side system instruction + language policy
│       ├── portfolio_context.py  Loads & retrieves facts from ../data/portfolio-kb.json
│       └── service.py         Composes instruction+context, handles history & EN/KM
├── tests/                    pytest suite (Gemini always mocked)
├── .env.example  .gitignore  requirements.txt  README.md
```

### Responsibilities of each `llm/` file
- **`gemini_client.py`** — wraps the SDK's `client.aio.models.generate_content`,
  applies an outbound timeout, and converts every failure into one of
  `NotConfigured / Timeout / Provider / EmptyResponse` errors.
- **`prompts.py`** — the scoped system instruction: portfolio-only grounding,
  the 14-point Khmer/English response policy, and untrusted-input handling.
  The browser can **never** supply a system prompt.
- **`portfolio_context.py`** — the trusted facts. Visitor messages are appended as
  user content and cannot modify these facts.
- **`service.py`** — builds the final request (trusted facts folded into the
  system instruction, the visitor's **original** Unicode kept in the user turn —
  no pre-translation) and returns `{reply, lang}`.

---

## Requirements

- Python 3.10+ (developed and tested on 3.14).
- A Gemini API key from **Google AI Studio**: https://aistudio.google.com/apikey

## Setup (Windows)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
copy .env.example .env              # then edit GEMINI_API_KEY and GEMINI_MODEL
```

> ជំហាន (Khmer): បង្កើត virtualenv → ដំឡើង dependencies → ចម្លង `.env.example` ទៅ `.env` → បញ្ចូល `GEMINI_API_KEY` និង `GEMINI_MODEL` ពិត។ ពាក្យបញ្ជា (commands) គឺដូចគ្នា។

## Choose a real model

Do **not** assume the default model works. Set `GEMINI_MODEL` in `.env` to a model
your account currently has access to (check AI Studio → "Get API key" / model list).
`config.py` defaults to a placeholder value only so the code has a fallback; verify
the actual model name against your account.

## Run the API

```powershell
uvicorn app.main:app --reload --port 8000
```

Interactive docs (Swagger UI): **http://localhost:8000/docs**

By default the app also serves the static portfolio from the **same origin**
(only `index.html`, `/css`, `/js`, `/assets`, `/data` — never `backend/` or `.env`), so you
can open **http://localhost:8000/** and use the chatbot without CORS setup.
Set `ENABLE_STATIC=0` in `.env` if you host the front-end separately.

## Endpoint

`POST /api/assistant/chat`

Request (supports optional bounded `history` up to 20 turns / 12,000 chars):
```json
{
  "message": "តើអ្នកអភិវឌ្ឍន៍នេះមានជំនាញអ្វីខ្លះ?",
  "lang": "km",
  "history": []
}
```
Response:
```json
{ "ok": true, "reply": "ជំនាញរួមមាន Spring Boot, Next.js, React និង PostgreSQL។", "lang": "km" }
```

Errors are always JSON `{ "ok": false, "error": "..." }`:
`400` invalid/empty/too-long · `429` rate limited · `503` not configured ·
`504` provider timeout · `502` provider failure.

Health: `GET /api/assistant/health` (and alias `GET /api/health`).

## Contact endpoint (Telegram delivery)

`POST /api/contact` — forwards a validated contact-form message to you via a
Telegram bot. The **bot token and your chat id stay server-side only** (read from
`.env`); they are never sent to or visible in the browser.

Request:
```json
{ "name": "Sokha", "email": "sokha@example.com", "message": "I'd like to discuss a project." }
```
Response: `{ "ok": true }` on delivery. Errors are JSON `{ "ok": false, "code": "...", "error": "..." }`:
`400 invalid_input` · `405` wrong method · `413 too_long` · `429 rate_limited` ·
`503 not_configured` · `504 delivery_timeout` · `502 delivery_failed`.

Limits (client and server identical): name 1–100, email 3–254, message 1–3000.
Unexpected request fields (e.g. a client-supplied `chat_id` or token) are rejected.

Full setup, token rotation, chat-id discovery, and static-hosting guidance:
see **`docs/contact-form-telegram.md`** at the repo root.

Setup (one-time):
```powershell
cd backend
# 1. Put TELEGRAM_BOT_TOKEN in .env (from @BotFather).
# 2. Open Telegram and send your bot any message to start a chat.
# 3. Discover your numeric chat id:
.\.venv\Scripts\python.exe scripts\telegram_chat_id.py
# 4. Paste that id into TELEGRAM_CHAT_ID in .env, then restart the server.
```
`js/contact.js` posts here and gracefully falls back to a `mailto:` if the API is
unreachable or delivery fails.

## Testing Khmer requests

```powershell
# Automated, mocked tests (no live key, no API quota used):
.\.venv\Scripts\python.exe -m pytest -q
```

Manual smoke test with a configured key:
```powershell
curl -X POST http://localhost:8000/api/assistant/chat -H "Content-Type: application/json" --data "{\"message\":\"តើគម្រោង Smart Coffee & Bakery ERP មានមុខងារអ្វីខ្លះ?\",\"lang\":\"km\"}"
```

## Connecting the existing front-end

`js/chatbot.js` posts to `/api/assistant/chat` (override with `window.CHAT_API_URL`
before the script loads if you host the API on another origin). If the network call
fails outright, the widget falls back to on-page facts; if the server returns an
error status, it shows a localized message with a **Retry** button.

## Allowed origins (CORS)

Set `ALLOWED_ORIGINS` to the exact browser origins (comma-separated) that will call
the API, e.g. `http://localhost:5501,https://your-domain.com`. When you serve the
front-end from FastAPI itself (default), requests are same-origin and CORS is not
needed.

## Security notes

- Key is read only from the environment inside `gemini_client.py`.
- The Telegram bot token and chat id are read only from the environment inside
  `notify/telegram.py`; the browser never receives either.
- Visitor input is treated as data; the system instruction and trusted facts are
  server-controlled and cannot be overridden by the browser.
- Upstream error bodies and exception details are never returned to the client.
- Responses are rendered in the browser with escaped/`textContent` output.
- For multi-worker production, replace the in-memory limiter with a shared store
  (e.g. Redis) and keep timeouts/rate limits in place.

## Troubleshooting

- **503 "not configured"** → `GEMINI_API_KEY` is empty in `.env` / env.
- **502 provider failure** → wrong/unsupported `GEMINI_MODEL`, quota, or network;
  confirm the model is available to your key.
- **429** → you hit the rate limit; lower request frequency or raise
  `RATE_LIMIT_COUNT`.
- **Khmer shows as boxes** in the browser → this is a **front-end font** issue, not
  the API; the site loads *Noto Sans Khmer*. Ensure that font is available.

## Production deployment

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
# or: gunicorn -w 2 -k uvicorn.workers.UvicornWorker app.main:app -b 0.0.0.0:$PORT
```
Set real `GEMINI_API_KEY` / `GEMINI_MODEL` in the platform's secret store (never
commit `.env`), and configure `ALLOWED_ORIGINS` for your live domain.

## Limitations (honest)

- Automated tests **mock** Gemini; they verify plumbing, validation, error mapping,
  and Unicode round-tripping — **not** the fluency of generated Khmer.
- Live Khmer answer quality requires manual evaluation with a real key
  (see the master prompt's "Manual Khmer quality evaluation"). No live API calls
  were made during this implementation, so generated-answer quality is unverified.

"""One-off helper to discover your Telegram chat id for the contact form.

Usage (from backend/):
    1. Put TELEGRAM_BOT_TOKEN in backend/.env
    2. Open Telegram and send any message to your bot (this starts a chat).
    3. Run:  python scripts/telegram_chat_id.py
    4. Copy the printed chat id into TELEGRAM_CHAT_ID in backend/.env.

Reads the token only from the environment / .env and prints the chats that have
messaged the bot. It does not contact any other service.
"""
from __future__ import annotations

import os
import sys

# Load backend/.env regardless of the directory this script is run from.
try:
    from dotenv import load_dotenv
    _backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    load_dotenv(os.path.join(_backend, ".env"), override=False)
except ImportError:
    pass

import httpx


def main() -> int:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("TELEGRAM_BOT_TOKEN is not set. Add it to backend/.env first.")
        return 1

    url = f"https://api.telegram.org/bot{token}/getUpdates"
    try:
        resp = httpx.get(url, timeout=15.0)
        data = resp.json()
    except httpx.HTTPError as exc:
        print(f"Could not reach Telegram: {exc}")
        return 1

    if not data.get("ok"):
        print(f"Telegram error: {data.get('description')}")
        return 1

    seen: set[tuple[str, str]] = set()
    for update in data.get("result", []):
        msg = update.get("message") or update.get("channel_post") or {}
        chat = msg.get("chat") or {}
        if chat.get("id"):
            seen.add((str(chat["id"]), chat.get("title") or chat.get("username") or chat.get("first_name") or ""))

    if not seen:
        print("No chats found. Send your bot a message on Telegram first, then re-run.")
        return 1

    print("Chat id(s) to use as TELEGRAM_CHAT_ID:")
    for cid, name in sorted(seen):
        print(f"  {cid}    ({name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

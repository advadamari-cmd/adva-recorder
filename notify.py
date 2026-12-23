#!/usr/bin/env python3
"""Sends a short note to the owner's Telegram after the nightly run (token never printed). Optional.

(c) 2026 Adva Kedmi Damari. All rights reserved.

Inside an AIOS folder: the CommandOS bot, topic RECORDINGS_TOPIC_ID. Standalone: TELEGRAM_BOT_TOKEN and
TELEGRAM_CHAT_ID in .env. Neither set: prints the text and does nothing else.

    notify.py "text"          or      echo "text" | notify.py
"""
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
AIOS = HERE.parent.parent
sys.path.insert(0, str(HERE / "engine"))
from core import secret, utf8  # noqa: E402


def send(text: str) -> bool:
    text = text[:4000]
    brief = AIOS / "intelligence" / "daily-brief"
    if (brief / "deliver.py").exists():
        sys.path.insert(0, str(brief))
        import deliver
        t = deliver.resolve_target()
        if t:
            payload = {"chat_id": t["chat_id"], "text": text}
            topic = deliver._val("RECORDINGS_TOPIC_ID")
            if topic and topic.isdigit():
                payload["message_thread_id"] = topic
            _, body = deliver._api(t["token"], "sendMessage", payload)
            print("sent" if body.get("ok") else "failed")
            return bool(body.get("ok"))
    token, chat = secret("TELEGRAM_BOT_TOKEN"), secret("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print("no Telegram set up, nothing sent:\n" + text)
        return False
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                 data=json.dumps({"chat_id": chat, "text": text}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        ok = json.loads(urllib.request.urlopen(req, timeout=20).read()).get("ok", False)
    except Exception:
        ok = False
    print("sent" if ok else "failed")
    return ok


if __name__ == "__main__":
    utf8()
    send(" ".join(sys.argv[1:]) if len(sys.argv) > 1 else sys.stdin.read())

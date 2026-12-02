#!/usr/bin/env python3
"""Creates the "🎙️ הקלטות" topic in Adva's private Telegram group, once, and saves RECORDINGS_TOPIC_ID to the root .env.
Uses the CommandOS bot and the same token handling as the morning brief (the token is never printed).

(c) 2026 Adva Kedmi Damari. All rights reserved.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "intelligence/daily-brief"))
import deliver  # noqa: E402

NAME = "🎙️ הקלטות"
INTRO = ("כאן שולחים הקלטות: שיחות, הקלטות קוליות, אודיו או וידאו (עד 20MB).\n"
         "אני שומרת בדרייב, מתמללת, נותנת שם ומסכמת כאן. קובץ גדול יותר: שיתוף לדרייב, לתיקייה תמלול שיחות ← נכנס ← מהטלפון.")

if deliver._val("RECORDINGS_TOPIC_ID"):
    print("RECORDINGS_TOPIC_ID already set")
    sys.exit(0)
t = deliver.resolve_target()
status, body = deliver._api(t["token"], "createForumTopic", {"chat_id": t["chat_id"], "name": NAME})
if not body.get("ok"):
    raise SystemExit(f"createForumTopic failed: {deliver._redact(str(body.get('description')))}")
tid = str(body["result"]["message_thread_id"])
deliver._write_env_value("RECORDINGS_TOPIC_ID", tid)
deliver._api(t["token"], "sendMessage", {"chat_id": t["chat_id"], "message_thread_id": tid, "text": INTRO})
print("topic created, RECORDINGS_TOPIC_ID saved")

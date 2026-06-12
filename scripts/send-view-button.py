#!/usr/bin/env python3
"""
Send a "View" inline keyboard button for an existing artifact to a Telegram chat.

Usage:
  python3 scripts/send-view-button.py <artifact_id> <title> <chat_id> [thread_id]

Configurable via environment:
  ARTIFACT_SERVER_HOST  — defaults to https://artifact-server.YOUR_SUBDOMAIN.workers.dev
  TELEGRAM_BOT_TOKEN    — required (your bot token from @BotFather)

Button type:
  - Groups: uses "url" button (opens in browser — Telegram doesn't allow web_app
    buttons in groups)
  - Private chats: pass --web-app to use a web_app button (opens as Mini App panel)
"""
import sys, os, json, urllib.request, urllib.error, urllib.parse

HOST = os.environ.get("ARTIFACT_SERVER_HOST", "https://artifact-server.YOUR_SUBDOMAIN.workers.dev")

def main():
    if len(sys.argv) < 4:
        print(f"Usage: {sys.argv[0]} <artifact_id> <title> <chat_id> [thread_id] [--web-app]", file=sys.stderr)
        sys.exit(1)

    artifact_id = sys.argv[1]
    title = sys.argv[2]
    chat_id = int(sys.argv[3])
    thread_id = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] != "--web-app" else None
    use_web_app = "--web-app" in sys.argv

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not bot_token:
        print("Error: TELEGRAM_BOT_TOKEN not set", file=sys.stderr)
        sys.exit(1)

    artifact_url = f"{HOST}/api/artifact/{artifact_id}"

    if use_web_app:
        button = {"text": "🔗 Open", "web_app": {"url": artifact_url}}
    else:
        button = {"text": "🔗 View", "url": artifact_url}

    payload = {
        "chat_id": chat_id,
        "text": f"📦 <b>{title}</b>",
        "parse_mode": "HTML",
        "reply_markup": {"inline_keyboard": [[button]]},
    }
    if thread_id:
        payload["message_thread_id"] = thread_id

    # Use form-encoded POST (JSON POST has issues with urllib on Telegram API)
    form_data = [
        ("chat_id", str(chat_id)),
        ("text", payload["text"]),
        ("parse_mode", "HTML"),
        ("reply_markup", json.dumps(payload["reply_markup"], ensure_ascii=False)),
    ]
    if thread_id:
        form_data.append(("message_thread_id", str(thread_id)))

    encoded = urllib.parse.urlencode(form_data).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        data=encoded,
        method="POST",
    )

    try:
        resp = urllib.request.urlopen(req)
        result = json.loads(resp.read())
        if result.get("ok"):
            print(f"✅ Sent button for '{title}' to chat {chat_id}")
        else:
            print(f"❌ Error: {result.get('description', 'unknown')}", file=sys.stderr)
            sys.exit(1)
    except urllib.error.HTTPError as e:
        print(f"❌ HTTP {e.code}: {e.read().decode()}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()

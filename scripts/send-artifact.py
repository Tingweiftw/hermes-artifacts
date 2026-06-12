#!/usr/bin/env python3
"""
Post an HTML file to the Artifact Worker and send a View button to a Telegram chat.

Usage:
  python3 scripts/send-artifact.py /tmp/page.html "My Title" <chat_id> [thread_id] [--public] [--web-app]

Configurable via environment:
  ARTIFACT_SERVER_HOST  — defaults to https://artifact-server.YOUR_SUBDOMAIN.workers.dev
  TELEGRAM_BOT_TOKEN    — required
"""
import sys, os, json, urllib.request, urllib.error, urllib.parse

HOST = os.environ.get("ARTIFACT_SERVER_HOST", "https://artifact-server.YOUR_SUBDOMAIN.workers.dev")

def post_artifact(html, title, is_public):
    """POST HTML to Worker, return (id, title)."""
    payload = json.dumps({"title": title, "html": html, "public": is_public}).encode()
    req = urllib.request.Request(
        f"{HOST}/api/artifact",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        resp = urllib.request.urlopen(req)
        data = json.loads(resp.read())
        return data["id"], data["title"]
    except urllib.error.HTTPError as e:
        print(f"❌ HTTP {e.code}: {e.read().decode()}", file=sys.stderr)
        sys.exit(1)

def send_button(artifact_id, title, chat_id, thread_id, use_web_app, bot_token):
    """Send inline keyboard button to Telegram chat."""
    artifact_url = f"{HOST}/api/artifact/{artifact_id}"
    button = {"text": "🔗 Open", "web_app": {"url": artifact_url}} if use_web_app else {"text": "🔗 View", "url": artifact_url}
    form_data = [
        ("chat_id", str(chat_id)),
        ("text", f"📦 <b>{title}</b>"),
        ("parse_mode", "HTML"),
        ("reply_markup", json.dumps({"inline_keyboard": [[button]]}, ensure_ascii=False)),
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
        if not result.get("ok"):
            print(f"❌ Telegram error: {result.get('description', 'unknown')}", file=sys.stderr)
            sys.exit(1)
    except urllib.error.HTTPError as e:
        print(f"❌ HTTP {e.code}: {e.read().decode()}", file=sys.stderr)
        sys.exit(1)

def main():
    if len(sys.argv) < 4:
        print(f"Usage: {sys.argv[0]} <html_path> <title> <chat_id> [thread_id] [--public] [--web-app]", file=sys.stderr)
        sys.exit(1)

    html_path = sys.argv[1]
    title = sys.argv[2]
    chat_id = int(sys.argv[3])
    # Collect optional flags
    thread_id = None
    is_public = False
    use_web_app = False
    for arg in sys.argv[4:]:
        if arg == "--public":
            is_public = True
        elif arg == "--web-app":
            use_web_app = True
        else:
            try:
                thread_id = int(arg)
            except ValueError:
                print(f"⚠ Unknown argument: {arg}", file=sys.stderr)

    # Read HTML
    if html_path == "-":
        html = sys.stdin.read()
    else:
        with open(html_path, "r") as f:
            html = f.read()

    # Bot token
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not bot_token:
        print("Error: TELEGRAM_BOT_TOKEN not set", file=sys.stderr)
        sys.exit(1)

    # POST artifact
    artifact_id, _ = post_artifact(html, title, is_public)
    print(f"✅ Created: {title} (ID: {artifact_id})")

    # Send button
    send_button(artifact_id, title, chat_id, thread_id, use_web_app, bot_token)
    print(f"✅ Sent button to chat {chat_id}")
    print(f"   URL: {HOST}/api/artifact/{artifact_id}")

if __name__ == "__main__":
    main()

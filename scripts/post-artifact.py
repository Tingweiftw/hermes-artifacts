#!/usr/bin/env python3
"""
Post an HTML file to the Artifact Worker and get back an ID.

Usage:
  python3 scripts/post-artifact.py /tmp/page.html "My Title" [--public]

Configurable via environment:
  ARTIFACT_SERVER_HOST  — defaults to https://artifact-server.YOUR_SUBDOMAIN.workers.dev

Returns the artifact ID on stdout.
"""
import sys, os, json, urllib.request, urllib.error

HOST = os.environ.get("ARTIFACT_SERVER_HOST", "https://artifact-server.YOUR_SUBDOMAIN.workers.dev")

def main():
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <html_path> <title> [--public]", file=sys.stderr)
        sys.exit(1)

    html_path = sys.argv[1]
    title = sys.argv[2]
    is_public = "--public" in sys.argv

    if html_path == "-":
        html = sys.stdin.read()
    else:
        with open(html_path, "r") as f:
            html = f.read()

    payload = json.dumps({"title": title, "html": html, "public": is_public}).encode()
    req = urllib.request.Request(
        f"{HOST}/api/artifact",
        data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "Hermes-Agent/1.0"},
        method="POST",
    )

    try:
        resp = urllib.request.urlopen(req)
        data = json.loads(resp.read())
        print(data["id"])
        return data["id"]
    except urllib.error.HTTPError as e:
        print(f"❌ HTTP {e.code}: Try using curl instead:", file=sys.stderr)
        print(f'  curl -s -X POST {HOST}/api/artifact -H "Content-Type: application/json" -d \'{{"title":"{title}","html":"<html>...</html>","public":{" + str(is_public).lower() + "}}}\'', file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()

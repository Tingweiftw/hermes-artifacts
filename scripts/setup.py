#!/usr/bin/env python3
"""
Setup script for Hermes Telegram Artifacts.
Run once after filling in .env. Does:

  1. Create KV namespace (if KV_NAMESPACE_ID is blank)
  2. Write KV id to wrangler.jsonc
  3. Deploy the Worker
  4. Set TELEGRAM_BOT_TOKEN as a Worker secret
  5. Write ARTIFACT_SERVER_HOST to .env
  6. Print next steps

Usage:
  cp .env.example .env
  # Fill in TELEGRAM_BOT_TOKEN, CLOUDFLARE_API_TOKEN, CF_SUBDOMAIN
  python3 scripts/setup.py
"""
import os, re, subprocess, sys, json, urllib.request, urllib.error

ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
WRANGLER_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "worker", "wrangler.jsonc")
WORKER_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "worker")

def load_env():
    """Load .env file into os.environ."""
    if not os.path.exists(ENV_PATH):
        print(f"❌ .env not found at {ENV_PATH}")
        print("   Copy .env.example to .env and fill in your values first.")
        sys.exit(1)
    with open(ENV_PATH) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.split("#")[0].strip().strip('"').strip("'")
                if val and not val.startswith("*"):
                    os.environ[key] = val

def run(cmd, cwd=None):
    """Run a command and return output."""
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd or WORKER_DIR)
    if result.returncode != 0:
        print(f"   ⚠ Command failed: {' '.join(cmd)}")
        print(f"   STDERR: {result.stderr.strip()}")
    return result.stdout.strip(), result.stderr.strip(), result.returncode

def get_env(key):
    val = os.environ.get(key, "")
    if not val:
        print(f"   ⚠ {key} not set in .env — skipping")
    return val

def update_env(key, value):
    """Set or update a key in .env."""
    with open(ENV_PATH) as f:
        content = f.read()
    pattern = re.compile(rf"^{re.escape(key)}=.*", re.MULTILINE)
    if pattern.search(content):
        content = pattern.sub(f"{key}={value}", content)
    else:
        content += f"\n{key}={value}\n"
    with open(ENV_PATH, "w") as f:
        f.write(content)
    os.environ[key] = value

def main():
    print("=" * 50)
    print("  Hermes Telegram Artifacts — Setup")
    print("=" * 50)
    print()

    load_env()

    step = 1

    # ── Step 1: Check prerequisites ──
    print(f"[{step}/6] Checking prerequisites...")
    token = get_env("TELEGRAM_BOT_TOKEN")
    cf_token = get_env("CLOUDFLARE_API_TOKEN")
    subdomain = get_env("CF_SUBDOMAIN")
    if not token or not cf_token or not subdomain:
        print("   ❌ Missing required values in .env")
        sys.exit(1)
    print(f"   ✓ TELEGRAM_BOT_TOKEN set")
    print(f"   ✓ CLOUDFLARE_API_TOKEN set")
    print(f"   ✓ CF_SUBDOMAIN = {subdomain}")
    step += 1
    print()

    # ── Step 2: Create KV namespace ──
    kv_id = get_env("KV_NAMESPACE_ID")
    if kv_id:
        print(f"[{step}/6] KV namespace already configured: {kv_id}")
    else:
        print(f"[{step}/6] Creating KV namespace 'artifact-store'...")
        out, err, code = run(["npx", "wrangler", "kv", "namespace", "create", "artifact-store"])
        if code == 0:
            # Parse: {"success": true, "result": {"id": "abc123..."}}
            import json
            try:
                data = json.loads(out)
                kv_id = data["result"]["id"]
                update_env("KV_NAMESPACE_ID", kv_id)
                print(f"   ✓ KV namespace created: {kv_id}")
            except (json.JSONDecodeError, KeyError):
                print(f"   ⚠ Could not parse output: {out}")
                print(f"   You'll need to set KV_NAMESPACE_ID manually in .env")
                kv_id = None
        else:
            print(f"   ⚠ Failed: {err}")
            print(f"   You'll need to create KV namespace manually:")
            print(f"     npx wrangler kv namespace create artifact-store")
    step += 1
    print()

    # ── Step 3: Write KV id to wrangler.jsonc ──
    print(f"[{step}/6] Updating wrangler.jsonc with KV namespace ID...")
    if kv_id:
        with open(WRANGLER_PATH) as f:
            wc = f.read()
        wc = re.sub(r'"id": "REPLACE_WITH_YOUR_KV_NAMESPACE_ID"', f'"id": "{kv_id}"', wc)
        with open(WRANGLER_PATH, "w") as f:
            f.write(wc)
        print(f"   ✓ wrangler.jsonc updated")
    else:
        print("   ⚠ Skipping — no KV namespace ID")
    step += 1
    print()

    # ── Step 4: Deploy Worker ──
    print(f"[{step}/6] Deploying Worker...")
    out, err, code = run(["npx", "wrangler", "deploy"])
    if code == 0:
        print(f"   ✓ Worker deployed")
        # Extract URL from output
        url_match = re.search(r"(https://[^\s]+)", out)
        if url_match:
            worker_url = url_match.group(1).rstrip(".")
            update_env("ARTIFACT_SERVER_HOST", worker_url)
            print(f"   ✓ URL: {worker_url}")
    else:
        print(f"   ⚠ Deploy failed: {err}")
        print(f"   You can retry with: cd worker && npx wrangler deploy")
    step += 1
    print()

    # ── Step 5: Set Worker secret ──
    print(f"[{step}/6] Setting TELEGRAM_BOT_TOKEN as Worker secret...")
    token = get_env("TELEGRAM_BOT_TOKEN")
    if token:
        out, err, code = run(["npx", "wrangler", "secret", "put", "TELEGRAM_BOT_TOKEN"], cwd=WORKER_DIR)
        # wrangler reads from stdin in interactive mode, so we pipe the token
        if code != 0:
            # Try with explicit pipe
            import subprocess as sp
            proc = sp.Popen(
                ["npx", "wrangler", "secret", "put", "TELEGRAM_BOT_TOKEN"],
                cwd=WORKER_DIR,
                stdin=sp.PIPE,
                stdout=sp.PIPE,
                stderr=sp.PIPE,
                text=True,
            )
            out2, err2 = proc.communicate(input=token + "\n")
            if proc.returncode == 0:
                print(f"   ✓ Secret set")
            else:
                print(f"   ⚠ Could not auto-set secret. Set it manually:")
                print(f"     cd {WORKER_DIR}")
                print(f"     echo 'YOUR_TOKEN' | npx wrangler secret put TELEGRAM_BOT_TOKEN")
        else:
            print(f"   ✓ Secret set")
    else:
        print(f"   ⚠ TELEGRAM_BOT_TOKEN not set — skipping secret")
    step += 1
    print()

    # ── Step 6: Create example artifacts ──
    print(f"[{step}/6] Creating example artifacts...")
    host = get_env("ARTIFACT_SERVER_HOST")
    if host:
        examples_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")
        public_html_path = os.path.join(examples_dir, "public-artifact.html")
        private_html_path = os.path.join(examples_dir, "private-artifact.html")

        if os.path.exists(public_html_path):
            with open(public_html_path) as f:
                html = f.read()
            payload = json.dumps({"title": "🌐 Public Artifact Example", "html": html, "public": True}).encode()
            req = urllib.request.Request(f"{host}/api/artifact", data=payload, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req)
                data = json.loads(resp.read())
                print(f"   ✓ Public example created: id={data['id']}")
            except urllib.error.HTTPError as e:
                print(f"   ⚠ Failed to create public example: {e.code}")

        if os.path.exists(private_html_path):
            with open(private_html_path) as f:
                html = f.read()
            payload = json.dumps({"title": "🔒 Private Artifact Example", "html": html, "public": False}).encode()
            req = urllib.request.Request(f"{host}/api/artifact", data=payload, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req)
                data = json.loads(resp.read())
                print(f"   ✓ Private example created: id={data['id']}")
            except urllib.error.HTTPError as e:
                print(f"   ⚠ Failed to create private example: {e.code}")
    else:
        print("   ⚠ No host URL — skip creating examples")
    step += 1
    print()

    # ── Step 7: Summary ──
    print(f"[{step}/7] Setup complete!")
    print()
    print("   Next steps:")
    print()
    print("   1. Open @BotFather on Telegram")
    print("      /mybots → YourBot → Mini Apps → Add Mini App")
    url = get_env("ARTIFACT_SERVER_HOST") or f"https://<worker-name>.{subdomain}.workers.dev"
    print(f"      URL: {url}")
    print()
    print("   2. Set the menu button (so users see 'Artifacts' in chat):")
    print("      Bot Settings → Menu Button → Set Web App URL")
    print(f"      URL: {url}/artifacts/all")
    print(f"      Title: Artifacts")
    print()
    print("   3. Try sending a test artifact:")
    print(f"      echo '<h1>Hello</h1>' > /tmp/test.html")
    print(f"      python3 scripts/post-artifact.py /tmp/test.html 'Hello World' --public")
    print()
    print("   4. Send the link to your chat with a View button:")
    print(f"      python3 scripts/send-view-button.py <artifact_id> 'Hello World' YOUR_CHAT_ID")

if __name__ == "__main__":
    main()

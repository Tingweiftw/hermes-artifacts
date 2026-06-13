---
name: hermes-artifacts
description: "Deploy and use a Cloudflare Worker for serving HTML artifacts (charts, calculators, checklists) via Telegram Mini Apps. Zero attack surface on homelab — Worker runs at the edge, NUC makes outbound HTTPS only."
version: 1.0.0
author: TW Fan
tags: [artifacts, telegram, mini-app, cloudflare, workers, cloudflare-workers]
platforms: [linux]
required_commands:
  - npx
required_environment_variables:
  - CLOUDFLARE_API_TOKEN
  - TELEGRAM_BOT_TOKEN
setup_instructions:
  1: "Copy .env.example → .env and fill in TELEGRAM_BOT_TOKEN and CF_SUBDOMAIN"
  2: "Run: python3 scripts/setup.py"
  3: "Open @BotFather → /mybots → YourBot → Mini Apps → Add Mini App → URL from setup output"
  4: "Also set: Bot Settings → Menu Button → Set Web App URL → https://<your-worker>/artifacts/all"
---

# Hermes Artifacts

Deploy a Cloudflare Worker + KV-backed artifact delivery system. Send HTML widgets (charts, calculators, checklists, itineraries) to Telegram with one-tap buttons. Works in groups and DMs.

- **Public by default** — artifacts open in any browser
- **Private toggle** — require Telegram Mini App auth (initData HMAC)
- **Gallery** — browse all artifacts via the bot's menu button
- **Zero attack surface** — Worker runs on Cloudflare edge, no ports on your NUC

## Architecture

```
You (or agent) writes HTML → POST to Worker → Workers KV stores it
                                      ↓
Agent sends View button to chat → tap → opens artifact
                                      ↓
                     Gallery at /artifacts/all for browsing
```

## Quick Start (First-Time Setup)

### Prerequisites

- Cloudflare account (free tier)
- Telegram bot (from @BotFather)
- Node.js + npm installed
- A workers.dev subdomain registered (once per account via Cloudflare dashboard)

### Step 0: Install wrangler (one-time)

```bash
npm install -g wrangler
```

Then get a Cloudflare API token:
1. Go to https://dash.cloudflare.com/profile/api-tokens
2. Create token → "Edit Cloudflare Workers" template
3. Needs: Workers:Edit + Workers KV:Edit permissions
4. Set it in your environment:
   ```bash
   export CLOUDFLARE_API_TOKEN='your_token_here'
   ```
5. Verify:
   ```bash
   npx wrangler whoami
   ```

Also register a workers.dev subdomain (one-time):
1. Go to https://dash.cloudflare.com/sign-up/workers (or Dashboard → Workers → Your subdomain)
2. Choose a subdomain like `your-name` — your Worker will be at `https://<name>-worker.your-name.workers.dev`

### Step 1: Configure

```bash
cp .env.example .env
```

Fill in `.env`:

| Variable | Required | How to get |
|----------|----------|-----------|
| `TELEGRAM_BOT_TOKEN` | Yes | @BotFather → /newbot or /mybots |
| `CF_SUBDOMAIN` | Yes | Cloudflare dashboard → Workers → Your subdomain |

That's it. `CLOUDFLARE_API_TOKEN` is read from your environment (already set).

### Step 2: Deploy

```bash
python3 scripts/setup.py
```

This does everything:
1. Creates KV namespace `artifact-store` on your Cloudflare account
2. Updates `worker/wrangler.jsonc` with the KV namespace ID
3. Deploys the Worker to `https://artifact-server.<your-subdomain>.workers.dev`
4. Sets `TELEGRAM_BOT_TOKEN` as a Worker secret
5. Writes `ARTIFACT_SERVER_HOST` to `.env`
6. Creates example artifacts from `examples/` (1 public, 1 private)

### Step 3: Configure BotFather

After setup completes, open @BotFather:

```text
1. /mybots → YourBot → Mini Apps → Add Mini App
   URL: https://artifact-server.YOUR_SUBDOMAIN.workers.dev

2. Bot Settings → Menu Button → Set Web App URL
   URL: https://artifact-server.YOUR_SUBDOMAIN.workers.dev/artifacts/all
   Title: Artifacts
```

## Daily Usage (Sending Artifacts)

### From the agent (primary flow)

The agent does **Post + Send button** in one sequence. After creating the artifact, the agent **always** sends a **🔗 View** inline button to the current chat — creating an artifact without the View button is like building a house without giving anyone the address.

```bash
# Step 1: POST HTML to Worker → get ID
source .env
ID=$(curl -s -X POST "${ARTIFACT_SERVER_HOST}/api/artifact" \
  -H "Content-Type: application/json" \
  -d "$(jq -n --arg html "$(cat /tmp/artifact.html)" --arg title "My Title" '{html: $html, title: $title, public: true}')" \
  | jq -r '.id')

# Step 2: Send View button to current chat
curl -s -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
  -d "chat_id=${CHAT_ID}" \
  -d "text=📦 <b>My Title</b>" \
  -d "parse_mode=HTML" \
  -d 'reply_markup={"inline_keyboard":[[{"text":"🔗 View","url":"'"${ARTIFACT_SERVER_HOST}"'/api/artifact/'"${ID}"'"}]]}'
```

### Quick: Using the helper scripts

```bash
# Post + send in one command
python3 scripts/send-artifact.py /tmp/my-chart.html "Q4 Dashboard" CHAT_ID [--public]

# Or two-step:
python3 scripts/post-artifact.py /tmp/my-chart.html "Q4 Dashboard"
# Returns: abc123def456

python3 scripts/send-view-button.py abc123def456 "Q4 Dashboard" CHAT_ID
```

### Flags

| Flag | Effect |
|------|--------|
| `--public` | Artifact opens in any browser |
| *(no flag)* | Private — requires Mini App auth to view |
| `--web-app` | Use `web_app` button type (DMs only; opens as Mini App panel) |

### Agent Flow Rule

When the agent creates an artifact, the final delivery must include an inline keyboard button with the artifact URL. The sequence is always:
1. Generate HTML (chart, diagram, table, tool output)
2. POST HTML to Worker API
3. Send message to current chat with **🔗 View** button

## Worker API Reference

| Method | Path | Body | Returns |
|--------|------|------|---------|
| POST | `/api/artifact` | `{html, title, public?}` | `{id, title}` |
| GET | `/api/artifact/<id>` | — | HTML page (public: render; private: gallery link) |
| GET | `/api/artifact/<id>/content` | — | Raw HTML (with auth check for private) |
| GET | `/api/artifacts` | — | `{artifacts: [{id, title, created, public, age}]}` |
| GET | `/artifacts/all` | — | HTML gallery page (Mini App ready) |
| PATCH | `/api/artifact/<id>` | `{public?, html?, title?}` | `{id, public, title}` |
| DELETE | `/api/artifact/<id>` | — | `{deleted: id}` |

## File Structure

```
hermes-artifacts/
├── .env.example           ← Template — copy to .env
├── .gitignore
├── README.md              ← Full docs
├── SKILL.md               ← Hermes skill definition (this file)
├── examples/
│   ├── public-artifact.html  ← Sample public artifact
│   └── private-artifact.html ← Sample private artifact
├── scripts/
│   ├── setup.py           ← One-command deploy (KV + Worker + secrets)
│   ├── post-artifact.py   ← POST HTML to Worker → returns ID
│   ├── send-view-button.py ← Send View button to Telegram chat
│   └── send-artifact.py   ← Combined: POST + send button (for agent use)
├── templates/             ← (coming soon)
└── worker/
    ├── package.json
    ├── wrangler.jsonc
    └── src/index.ts       ← Worker code (all endpoints + gallery)
```

## What's Configurable vs Hardcoded

### Configurable (in `.env`)

| Variable | What it does |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | Your bot token |
| `CF_SUBDOMAIN` | Your workers.dev subdomain |
| `DEFAULT_CHAT_ID` | Default chat for artifact delivery |
| `DEFAULT_THREAD_ID` | Default forum topic thread_id |

### Configurable (in `worker/wrangler.jsonc`)

| Value | Default | Notes |
|-------|---------|-------|
| Worker name | `artifact-server` | Changes the URL |
| KV namespace ID | Auto-filled by setup | — |

### Hardcoded (change in `worker/src/index.ts`)

| What | Where | Change it |
|------|-------|-----------|
| Artifact ID length | `generateId()` — 6 bytes → 12 hex chars | Edit byte count |
| Gallery title | `serveGallery()` → `<h1>Artifacts</h1>` | Edit string |
| Empty state text | `serveGallery()` → `"No artifacts yet."` | Edit string |
| Gallery routes | `/artifacts/all` and `/artifacts` | Edit path strings |

## Tips

- **Public by default** — mark `--public` so direct links work in any browser
- **Private artifacts** — require opening from the Telegram Mini App (gallery context provides initData)
- **`web_app` buttons** — only work in DMs (Telegram restriction). Groups must use `url` buttons
- **`url` buttons** work everywhere — use these for per-artifact delivery
- **Gallery menu button** — set this in BotFather so users can browse past artifacts

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `BUTTON_TYPE_INVALID` | `web_app` inline buttons don't work in groups — use `url` buttons instead |
| `403 Forbidden` on POST | Payload too large for Python urllib — use curl instead |
| `404 Not Found` on sendMessage | Use form-encoded POST (not JSON) for Telegram Bot API |
| Gallery shows "No artifacts yet" | Close and reopen the Mini App (cache issue) |
| Auth shell stuck on "Loading..." | Open from the Mini App gallery, not directly in browser |

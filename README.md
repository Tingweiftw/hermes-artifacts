# Hermes Telegram Artifacts — Self-Hosted

> **🧰 Your own artifact delivery system.** Clone → fill `.env` → `python3 scripts/setup.py` → done. Serve interactive HTML widgets (charts, calculators, checklists) through Telegram with one-tap buttons.

A Cloudflare Worker + Python scripts that let you build and send interactive HTML artifacts to Telegram chats. Works with Hermes Agent, Claude Code, or any bot.

## Architecture

```
You write HTML → POST to Worker → Workers KV stores it
                                      ↓
Agent/Bot sends button → tap → opens in browser or Mini App
                          ↓
              Gallery at /artifacts/all for browsing
```

## Quick Start

```bash
# 1. Clone
git clone https://github.com/YOUR_USER/artifact-repo.git
cd artifact-repo

# 1.5. Install wrangler CLI (one-time)
npm install -g wrangler

# Get your Cloudflare API token at https://dash.cloudflare.com/profile/api-tokens
# (Workers:Edit + Workers KV:Edit)
export CLOUDFLARE_API_TOKEN='***'

# Verify
npx wrangler whoami

# Register a workers.dev subdomain (one-time, if not done):
# https://dash.cloudflare.com/sign-up/workers

# 2. Configure
cp .env.example .env
# Edit .env — fill in TELEGRAM_BOT_TOKEN and CF_SUBDOMAIN

# 3. Deploy everything
python3 scripts/setup.py

# 4. Send your first artifact
echo '<h1>Hello from Artifacts!</h1>' > /tmp/test.html

# One command (POSTs + sends View button):
source .env && python3 scripts/send-artifact.py /tmp/test.html "Hello World" YOUR_CHAT_ID --public

# Or step by step:
# python3 scripts/post-artifact.py /tmp/test.html "Hello World" --public
# python3 scripts/send-view-button.py <id> "Hello World" YOUR_CHAT_ID
```

## What You Get

| Feature | What it does |
|---------|-------------|
| **POST artifacts** | Send HTML to your Worker → gets a short ID |
| **Public/Private toggle** | Public opens in any browser; Private needs Telegram Mini App auth |
| **Gallery** | `/artifacts/all` — browse all artifacts as a Mini App from bot's menu button |
| **Inline buttons** | Send "🔗 View" buttons in chat that open artifacts directly |
| **Auth (private mode)** | Telegram initData HMAC — no passwords, no tokens in URLs |
| **Zero attack surface** | NUC makes outbound HTTPS only — no ports exposed |

## File Structure

```
artifact-repo/
├── .env.example              ← Template — copy to .env, fill values
├── .env                      ← Your secrets (TELEGRAM_BOT_TOKEN, CLOUDFLARE_API_TOKEN, etc.)
├── .gitignore
├── README.md                 ← This file
├── scripts/
│   ├── setup.py              ← One-command deploy: creates KV, deploys Worker, sets secrets
│   ├── post-artifact.py      ← POST an HTML file to the Worker and get back an ID
│   ├── send-view-button.py   ← Send "🔗 View" button to a Telegram chat for an artifact
│   └── send-artifact.py      ← Combined: POST + send View button (for agents)
├── templates/                ← (coming soon)
└── worker/
    ├── package.json
    ├── wrangler.jsonc         ← Worker config (name, KV binding)
    └── src/
        └── index.ts           ← Worker code — all API endpoints + gallery
```

## Worker API

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/artifact` | Register: `{html, title, public?}` → `{id, title}` |
| `GET` | `/api/artifact/<id>` | Direct page (public: render HTML; private: show gallery link) |
| `GET` | `/api/artifact/<id>/content` | Raw HTML content (with `x-tg-initdata` header for auth) |
| `GET` | `/api/artifacts` | JSON list of all artifacts |
| `GET` | `/artifacts/all` | HTML gallery (Mini App ready) |
| `PATCH` | `/api/artifact/<id>` | Update `public`, `html`, or `title` |
| `DELETE` | `/api/artifact/<id>` | Delete an artifact |

## What's Configurable vs Hardcoded

### Configurable (all through `.env`)

| Variable | What it does |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | Your bot token from @BotFather |
| `CLOUDFLARE_API_TOKEN` | Cloudflare API token (Workers:Edit + Workers KV:Edit) |
| `CF_SUBDOMAIN` | Your workers.dev subdomain (set once in Cloudflare dashboard) |
| `DEFAULT_CHAT_ID` | Default Telegram chat to send artifacts to |
| `DEFAULT_THREAD_ID` | Default forum topic thread_id |

### Configurable (in `worker/wrangler.jsonc`)

| Value | Default |
|-------|---------|
| Worker name | `artifact-server` |
| KV namespace ID | Auto-filled by setup.py |

### Hardcoded in `worker/src/index.ts`

| What | Where | Change if you want |
|------|-------|-------------------|
| Artifact ID length | `generateId()` — 6 random bytes (12 hex chars) | Edit the byte count |
| Gallery title | `serveGallery()` → `<h1>Artifacts</h1>` | Edit the string |
| Empty state text | `serveGallery()` → `"No artifacts yet."` | Edit the string |
| Button colors | `serveGallery()` → CSS vars | Edit `--tg-theme-*` |

## After Setup: BotFather Config

Run `python3 scripts/setup.py` first, then open @BotFather:

1. **Add Mini App domain:**
   ```
   /mybots → YourBot → Mini Apps → Add Mini App
   URL: https://artifact-server.YOUR_SUBDOMAIN.workers.dev
   ```
2. **Set menu button:**
   ```
   /mybots → YourBot → Bot Settings → Menu Button → Configure menu button
   URL: https://artifact-server.YOUR_SUBDOMAIN.workers.dev/artifacts/all
   Title: Artifacts
   ```

## Tips

- **Public by default** — safest. Direct links work anywhere (browser, group, DM)
- **Private artifacts** — require Telegram Mini App context (menu button or `web_app` button)
- **`web_app` inline buttons** — only work in DMs with the bot (Telegram restriction). Use `url` buttons in groups
- **`url` buttons** work everywhere — use for per-artifact delivery
- **Gallery menu button** — set this up so users can browse all past artifacts

## License

MIT

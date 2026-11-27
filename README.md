# OpenExplee

**A free, open-source, Explee-inspired agentic GTM platform.** Describe your
product, set a goal, and let a small team of AI agents research companies,
score leads, draft outreach and handle replies — from your own machine, with
your own keys, and with a human approving everything that gets sent.

- **BYOK + subscription CLI connect** — bring your own API keys (OpenAI,
  Anthropic, OpenRouter, DeepSeek, Groq…), connect a local subscription CLI
  (Claude Code, Codex, Gemini CLI…), or run fully local models via Ollama.
  No keys at all? The built-in mock provider keeps every flow testable and
  is labelled honestly as a fallback.
- **Local-first** — one SQLite file holds everything; nothing phones home.
- **MIT licensed.** No proprietary leads database, no per-seat pricing.

## Features (honest list)

- **Projects & website knowledge** — add your site; the built-in crawler
  (robots-aware, SSRF-guarded) indexes it into memory so agents pitch from
  your real content.
- **Goal → Segments → Leads pipeline** — set a goal, chat with the GTM agent
  to build a segment (ICP, pain, criteria, geo, limits), then run searches
  across a free-first provider stack (Linkup, Tavily, Exa, LangSearch,
  Serper, SearXNG, keyless DuckDuckGo) with per-provider usage caps and
  caching. Leads are scored with a written reason, never an opaque number.
- **$0 email finder** — pattern generation + MX/SMTP verification with a
  0–100 confidence score (design from the MIT-licensed Scout project,
  reimplemented).
- **Six seeded agents** — scout, writer, sender, handler, analyst, gtm —
  running as tasks on an in-process runner + scheduler (15-minute heartbeat:
  replies → approved sends → drafts → prospecting).
- **Outreach with approval gate** — sequences generate an outbox of
  `pending_approval` items; nothing is sent until you approve it.
- **Email workspace** — connect your own mailbox (SMTP/IMAP, app password),
  sync, read, and let agents summarize, classify and draft replies.
- **Long-term memory** — scoped, FTS5-searchable, deduplicated memory shared
  by agents and the UI.
- **Tools Directory** — an in-app catalog of 40+ researched tools
  (`/api/tools`), each marked honestly as *integrated*, *installable* or
  *reference*, with license and trap notes (AGPL/GPL warnings included).

## Quickstart — local (one-click)

- **Windows:** double-click **`setup.bat`** (or run `setup.ps1` in PowerShell).
- **Linux / macOS:** `bash setup.sh`

The script finds Python 3.12+, creates `.venv`, installs dependencies,
copies `.env.example` to `.env`, starts the app, waits until it answers,
and opens **http://localhost:8000** in your browser. Re-running it is
fast: if OpenExplee is already running it just opens the browser, and
dependency installation is skipped while `requirements.txt` is unchanged.
The only requirement is Python 3.12+ — the script tells you where to get
it if it's missing.

Manual equivalent, if you prefer:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
python run.py
```

Open http://localhost:8000 and **register the first account** (the first
registration is open; after that, new accounts are created while signed in).

## Quickstart — Docker / VPS

```bash
cp .env.example .env
docker compose -f deploy/docker-compose.yml up -d --build
```

Full VPS + systemd walkthrough: [docs/deployment.md](docs/deployment.md).
Architecture: [docs/architecture.md](docs/architecture.md).
Troubleshooting: [docs/troubleshooting.md](docs/troubleshooting.md).

## Documentation

Full documentation home: **[docs/index.md](docs/index.md)**

- [Setup](docs/setup.md) — local PC run + VPS deploy (Docker and systemd), and every environment variable explained.
- [User guide](docs/user-guide.md) — plain-language walkthrough: projects, per-project email, AI accounts, automatic research, approvals, inbox, Doctor, tasks.
- [Architecture](docs/architecture.md) — components, data flow, task queue + scheduler, provider abstraction.
- [Modules](docs/modules.md) — module-by-module reference: every AI provider (CLI bridges + API presets), every Doctor check and fix, the email/research/search systems.
- [Database](docs/database.md) — every table, its purpose, and the relationships between them.
- [API reference](docs/api.md) — every endpoint, grouped by module, with request/response shapes.
- [Developer guide](docs/developer-guide.md) — project structure, how to add a provider/agent/tool/catalog entry, how to run the tests, code conventions.
- [Deployment](docs/deployment.md) — short deployment summary (the full walkthrough is in Setup).
- [Troubleshooting](docs/troubleshooting.md) — common errors mapped to Doctor checks and fixes, provider and email problems.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OPENEXPLEE_DATA_DIR` | `./data` | SQLite DB, persisted secret key, attachments |
| `OPENEXPLEE_SECRET_KEY` | auto-generated into the data dir | Session signing + Fernet encryption of stored keys |
| `OPENEXPLEE_HOST` | `127.0.0.1` | Bind address for `python run.py` |
| `OPENEXPLEE_PORT` | `8000` | Bind port |
| `OPENEXPLEE_PROVIDER` | *(unset)* | Force a provider: `mock`, `ollama`, `openai`, `anthropic`, `cli`, `openrouter`, `deepseek`, `groq`, `llamacpp` |
| `OPENEXPLEE_SEARCH_MOCK` | *(unset)* | `1` = deterministic mock search results (tests/demos) |
| `OPENEXPLEE_ALLOW_LOCAL_CRAWL` | *(unset)* | `1` = allow crawling localhost/private IPs (dev/tests only — SSRF guard otherwise blocks them) |
| `SEARXNG_URL` | *(unset)* | Base URL of your self-hosted SearXNG instance |

Provider/search keys can also be saved in the app under **Models & Keys**;
they are stored Fernet-encrypted and only ever displayed masked.

## Honest limits

- **No proprietary leads database.** Leads come from public web search and
  your own crawling — coverage and freshness depend on the providers you
  configure. Free tiers are real but finite (the router tracks monthly caps).
- **LinkedIn module is off by default.** There is no login scraping out of
  the box; the login-free "X-Ray" lane uses public search snippets only.
  Scraping LinkedIn risks account bans and violates its terms.
- **Live email needs your own mailbox.** Sending/receiving works only with
  an SMTP/IMAP account you connect (app password). Agent drafts are always
  approval-gated.
- **Email verification is probabilistic.** SMTP probing cannot confirm
  catch-all domains; scores are confidence estimates, not guarantees.
- **Google Maps scraping** (optional gosom adapter) violates Google's ToS —
  it is a local-only, user-installed adapter, never a hosted feature.

## License

MIT. Researched third-party projects keep their own licenses — the Tools
Directory records them per entry, and GPL/AGPL components are only ever used
as separate processes or clean-room pattern references, never embedded.

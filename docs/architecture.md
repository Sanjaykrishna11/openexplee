# OpenExplee — Architecture

## Stack choice and reasons

| Layer | Choice | Why |
|---|---|---|
| API | FastAPI + Pydantic v2 | Typed request validation, zero codegen |
| DB | SQLite (WAL mode, stdlib `sqlite3`, **no ORM**) | Single file, zero-ops; fits a local-first tool and a small VPS. WAL allows concurrent readers while agents write. FTS5 (built into SQLite) powers memory search with no extra service |
| Scheduling | APScheduler (in-process) | No Celery/Redis broker to run; jobs live in the same process |
| Background work | In-process worker thread polling a `tasks` table | Same reason: one process, no broker |
| HTTP | httpx | One client for search providers, crawling, page fetch and LLM APIs |
| Frontend | Vanilla JS SPA, no build step | Clone-and-run: nothing to compile, no CDN dependency at runtime |
| Auth crypto | argon2-cffi (passwords) + Fernet (stored secrets) | Modern password hashing; API keys and mailbox passwords encrypted at rest |

Everything is free/open-source. The user's own API keys are optional (BYOK) —
with nothing configured the app still runs end-to-end on the deterministic
mock provider and keyless search fallbacks, and says so honestly.

The same code runs in two shapes:

- **Local Engine (your PC):** subscription AI CLIs (Claude Code, Codex, …)
  are shelled out to on your own machine; their logins never leave it.
- **VPS:** the same single process under Docker or systemd, running 24/7.

## Components

```mermaid
flowchart TB
    UI["Frontend SPA (frontend/)<br/>vanilla JS, hash routing"]
    API["FastAPI app (app/main.py)<br/>10 routers under /api/..."]
    CORE["Core: config · db · security · audit"]
    AGENTS["Agents engine<br/>definitions · tasks · runner · scheduler · tools"]
    MEM["Memory<br/>store (FTS5) · service"]
    EMAIL["Email<br/>accounts · send · sync · workspace · assistant"]
    CRAWL["Crawler<br/>crawler · extract · knowledge"]
    SEARCH["Search stack<br/>router · providers · enrich · emailfinder · adapters"]
    GTM["GTM<br/>projects · goal · segments · chat · leads ·<br/>outreach · inbox_gtm · analytics · research"]
    PROV["Providers<br/>registry · cli_bridge · openai_compat ·<br/>anthropic · mock"]
    DIAG["Diagnostics (Doctor)<br/>checks · fixes"]
    TOOLS["Tools catalog<br/>tools_catalog/data.json"]
    DB[("SQLite (WAL)<br/>data/openexplee.db")]
    EXT["External: LLM APIs / local CLIs / Ollama,<br/>search APIs, SMTP/IMAP servers, websites"]

    UI -->|fetch /api/... + session cookie| API
    API --> CORE
    API --> AGENTS & MEM & EMAIL & GTM & DIAG & TOOLS
    AGENTS --> MEM & SEARCH & CRAWL & EMAIL
    GTM --> CRAWL & SEARCH & EMAIL & MEM
    EMAIL --> PROV
    CRAWL --> PROV
    SEARCH --> PROV
    AGENTS --> PROV
    CORE --> DB
    AGENTS & MEM & EMAIL & GTM & DIAG --> DB
    PROV --> EXT
    SEARCH --> EXT
    EMAIL --> EXT
    CRAWL --> EXT
```

`app/main.py` mounts each router inside try/except ImportError, so the app
boots even if one feature area is missing, and logs a warning instead of
crashing. Startup (`_startup`) does, in order: `init_db()` → seed agent
configs → start the task worker thread (skipped under pytest) → start the
APScheduler scheduler → schedule the Doctor startup auto-fix in a background
thread (also skipped under pytest). The frontend is served by FastAPI as
static files at `/` when `frontend/` exists; otherwise the app runs API-only.

## Data flow: the main GTM loop

```mermaid
sequenceDiagram
    participant U as User
    participant API as FastAPI
    participant Q as Task queue (tasks table)
    participant R as Research (gtm/research.py)
    participant P as AI provider
    participant S as Search router
    U->>API: POST /api/projects (business details + website)
    API->>Q: enqueue project_research task (scout)
    Q->>R: worker picks up the task
    R->>R: crawl project website (SSRF-guarded)
    R->>S: a few searches about the business
    S-->>R: snippets
    R->>P: synthesise business profile (JSON)
    P-->>R: profile + segment draft
    R->>R: store profile on project, write business memory,<br/>create segment as DRAFT
    U->>API: review profile, approve segment (draft → active)
    U->>API: POST /api/segments/{id}/search (hunt loop)
    API-->>U: scored leads
    U->>API: generate sequence → build outbox (pending_approval)
    U->>API: approve outbox items
    API->>API: heartbeat / send-approved → SMTP via the<br/>project's email account (or default account)
```

Key rule visible in the diagram: **nothing is sent without a human
approval**. Agent email drafts and outreach outbox items are created in
`pending_approval` state; only an explicit approve action sends them.

## Background task queue

- Storage: the `tasks` + `task_logs` tables (see [database.md](database.md)).
  A task has an agent, a kind, a JSON payload, a priority, a status
  (`queued → running → done/failed/cancelled`) and optional `run_at`.
- Claiming is atomic: the worker claims the next due queued task with a
  conditional update, so two workers can never run the same task twice.
- Worker: `app/agents/runner.py` runs a polling thread (`start_worker()` /
  `stop_worker()`). `execute_task()` dispatches on task kind: `chat`,
  `segment_build`, `score_leads`, `draft_outreach`, `handle_inbox`,
  `prospect`, `project_research`. Tests call `run_task_now(task_id)`
  synchronously instead.
- Chat protocol: the provider is asked in JSON mode to answer either
  `{"tool": <name>, "args": {...}}` or `{"final": <text>}`, up to 5 tool
  rounds. Tool calls are permission-checked against the agent's configured
  tool list (`app/agents/tools.py`).

## Scheduler (APScheduler, `app/agents/scheduler.py`)

| Job | When | What it does |
|---|---|---|
| `heartbeat` | every 15 minutes | Queues `handle_inbox` when unread mail exists, queues `draft_outreach` for segments that have no sequence yet, cleans up old task logs. (The outreach module also has its own `heartbeat()` with the priority: replies → send approved → write drafts → prospect.) |
| `memory_prune` | hourly | Deletes expired memories (`prune_expired`). |
| `daily_summarize` | daily at 03:15 | Refreshes scope summaries for the `business`, `long` and `email` memory scopes. |

Start/shutdown are idempotent and safe if APScheduler is unavailable.

## Provider abstraction

Every AI call goes through one interface (`app/providers/base.py`):

```python
provider.chat(messages: list[dict], json_mode=False, model=None) -> str
provider.embed(texts) -> list[list[float]] | None   # optional
```

`app.providers.registry.get_provider()` resolves the active provider
(cached for 30 s):

1. `OPENEXPLEE_PROVIDER` environment override.
2. The engine preference saved in Settings (a forced provider name, or the
   saved priority list — default priority: `cli, ollama, anthropic, openai,
   openrouter, groq, cerebras, github, nvidia, huggingface, mistral,
   deepseek, sambanova, cohere, cloudflare, mock`).
3. Inside that walk: the **CLI bridge** (a locally installed, logged-in AI
   CLI), **Ollama** if reachable (2 s probe, cached 60 s), then **BYOK API
   keys** saved (Fernet-encrypted) in the settings table — OpenAI-compatible
   presets plus native Anthropic.
4. **Mock provider** — deterministic, always available. When nothing real is
   configured its name is reported honestly as `mock (fallback)`.

Full provider tables (every CLI bridge and API preset) are in
[modules.md](modules.md#providers-appproviders).

## Search abstraction

One function — `app.search.router.search(query, providers=None, limit=10)` —
hides seven search lanes (Tavily, Linkup, Exa, LangSearch, Serper, SearXNG,
DuckDuckGo) plus a mock lane. First non-empty result wins, per-provider
monthly soft caps are enforced from the `search_usage` table, and results
are cached for 24 h in `search_cache`. Details in
[modules.md](modules.md#search-stack-appsearch).

## Security model

- Passwords: argon2. Sessions: random token, only its SHA-256 hash is
  stored; delivered as an httponly `oe_session` cookie or Bearer token;
  30-day TTL.
- Stored API keys and mailbox passwords: Fernet-encrypted with a key derived
  from `OPENEXPLEE_SECRET_KEY` (auto-generated and persisted in the data dir
  with 0600 permissions if unset). API responses only ever return **masked**
  key tails.
- Registration: the first account registers openly; afterwards, creating an
  account requires being signed in (single-operator safety).
- Crawler SSRF guard: private/loopback/link-local/reserved IPs are blocked
  (link-local, including cloud metadata, stays blocked even in local-test
  mode); `OPENEXPLEE_ALLOW_LOCAL_CRAWL=1` relaxes private/loopback only for
  dev/tests. robots.txt is respected; per-domain rate delay.
- Outreach is **approval-gated** (see above).
- The Doctor's auto-fixes are deliberately narrow: they never touch
  credentials, never delete user data, and every fix is audit-logged.
  See [modules.md](modules.md#diagnostics--the-doctor-appdiagnostics).
- License hygiene: GPL/AGPL tools (theHarvester, SearXNG, Sellbird patterns)
  are never embedded in the MIT core — they run as separate processes or are
  clean-room reimplemented. See the notes in `app/tools_catalog/data.json`.

## Deployment models

- **Local (default):** `python run.py` on 127.0.0.1:8000. Best for the Local
  Engine features (subscription CLIs, Ollama, Maps sidecar) which need the
  user's own machine and accounts.
- **VPS:** Docker Compose or the systemd unit (see [setup.md](setup.md)).
  Same code, same SQLite file — put a reverse proxy with TLS in front for
  public exposure. Risky scrapers (Google Maps, LinkedIn) stay local-only
  by design.

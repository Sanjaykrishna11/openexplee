# OpenExplee — Module-by-module guide

Every backend module, what it does, and how it connects. File paths are
relative to the repo root. For endpoints see [api.md](api.md); for tables
see [database.md](database.md).

## Backend core

### `app/config.py`
Environment-driven settings, created once as `app.config.settings`.
Reads `OPENEXPLEE_DATA_DIR` (default `./data`), `OPENEXPLEE_HOST`
(default `127.0.0.1`), `OPENEXPLEE_PORT` (default `8000`) and
`OPENEXPLEE_SECRET_KEY`. If no secret key is set, one is generated and
persisted to `<data_dir>/.secret_key` with `0600` permissions. Exposes
`data_dir`, `db_path` (`<data_dir>/openexplee.db`), `host`, `port`,
`secret_key`. Every other module imports `settings` from here.

### `app/db.py`
SQLite access layer (stdlib `sqlite3`, no ORM). `get_conn()` is a context
manager yielding a connection with `row_factory=Row`, foreign keys ON,
WAL journaling and a 30 s busy timeout; it commits on success and rolls
back on error. `init_db()` creates **all** tables idempotently (full list
in [database.md](database.md)), applies additive column migrations
(`_MIGRATIONS`: `email_accounts.project_id`; the nine new `projects`
columns), and seeds the six default rows in `agent_configs`.

### `app/security.py`
- Passwords: `hash_password()` / `verify_password()` using argon2.
- Secrets: `encrypt_secret()` / `decrypt_secret()` using Fernet, with the
  Fernet key derived as SHA-256 of `settings.secret_key`. Used for saved
  API keys and mailbox passwords.
- Sessions: `create_session(user_id)` returns a random token; only its
  SHA-256 hash is stored in `sessions`, with a 30-day TTL. Clients present
  it as the httponly `oe_session` cookie or an `Authorization: Bearer`
  header. `get_current_user(request)` is the FastAPI dependency every
  protected router uses; it raises 401 when the session is missing,
  unknown or expired.

### `app/audit.py`
`log(user_id, action, detail)` inserts one row into `audit_log` (detail is
JSON-encoded when it is not a string). It never raises — auditing must not
break real work. Settings changes, Doctor fixes and more are recorded here
and readable via `GET /api/system/audit`.

### `app/main.py` and `run.py`
`run.py` is the uvicorn entrypoint (`python run.py`, host/port from
settings). `app/main.py` builds the FastAPI app, mounts the ten routers
(each in try/except so a missing module only logs a warning), runs startup
(DB init → agent seeding → task worker → scheduler → Doctor startup
auto-fix in a background thread), and serves `frontend/` as static files
at `/` (API-only mode with a JSON root if the folder is absent). No CORS —
same-origin only.

---

## Agents engine (`app/agents/`)

### `definitions.py` — the six seeded agents
`seed_agent_configs()` inserts the defaults into `agent_configs` at
startup and repairs seeded rows that have an empty tool list. Each agent
has a role, instructions and a tool permission list:

| Agent | Role | Tools |
|---|---|---|
| `scout` | Lead research | web_search, fetch_page, find_email, crawl_website, memory_search, memory_write |
| `writer` | Email & content drafting | memory_search, memory_write, draft_email, web_search, fetch_page |
| `sender` | Outreach sending (approval-gated) | memory_search, draft_email |
| `handler` | Inbox reply handling | classify_reply, draft_email, memory_search, memory_write |
| `analyst` | Lead scoring & analytics | score_lead, memory_search, memory_write, web_search, fetch_page |
| `gtm` | Segment building from chat | web_search, fetch_page, crawl_website, find_email, score_lead, memory_search, memory_write |

Users can edit role/instructions/tools/enabled per agent
(`PUT /api/agents/{name}`).

### `tasks.py` — the task queue
CRUD over `tasks` / `task_logs`: `create_task`, `get_task`, `list_tasks`,
`claim_next` (atomic claim of the next due queued task), `mark_running`,
`complete_task`, `fail_task`, `cancel_task`, `log_task`, `get_task_logs`.
Payload and result are JSON text in the DB, parsed into dicts on read.

### `runner.py` — execution
- `agent_chat(agent, message, history)`: one conversation turn with the
  tool loop. The provider is asked in JSON mode for `{"tool": ..., "args":
  {...}}` or `{"final": ...}`; non-JSON replies count as the final answer;
  max 5 tool rounds.
- Task-kind handlers: `_handle_chat`, `_handle_segment_build`,
  `_handle_score_leads`, `_handle_draft_outreach`, `_handle_handle_inbox`,
  `_handle_prospect`, `_handle_project_research` (delegates to
  `app/gtm/research.py`).
- `execute_task(task)` dispatches by kind; `run_task_now(task_id)` runs a
  task synchronously (used by the API and by tests).
- Background worker: `_worker_loop` thread started by `start_worker()`
  (idempotent), stopped by `stop_worker()`.

### `scheduler.py` — APScheduler jobs
`heartbeat` every 15 min (queue `handle_inbox` if unread mail exists,
queue `draft_outreach` for segments without a sequence, clean old task
logs), `memory_prune` hourly, `daily_summarize` at 03:15 (business/long/
email scopes). See [architecture.md](architecture.md#scheduler-apscheduler-appagentsschedulerpy).

### `tools.py` — the agent tool registry
Nine tools; `run_tool(name, args, agent)` enforces the calling agent's
permission list and enabled flag, and converts failures into
`{"error": ...}` dicts instead of raising.

| Tool | Permission | What it does |
|---|---|---|
| `web_search` | read | Runs `app.search.router.search()` |
| `fetch_page` | read | Fetches a public page (SSRF-guarded, own copy of the guard) and extracts text |
| `memory_search` | read | FTS search over memory |
| `memory_write` | write | Writes a memory (deduped) |
| `crawl_website` | write | Crawls a site into the knowledge base (`app/crawl/knowledge.py`) |
| `find_email` | read | Scout-pattern email finder (`app/search/emailfinder.py`) |
| `draft_email` | write | Creates an email draft; agent drafts are always `pending_approval` |
| `classify_reply` | read | Reply category + SalesGPT conversation stage |
| `score_lead` | write | 0–100 score with the weighted rubric: Fit 25, Access 20, Opportunity 20, Competitive 15, Readiness 20; writes score + reason back to the lead |

---

## Memory system (`app/memory/`)

### `store.py` — `MemoryStore`
Persistent memory over the `memories` table + `memories_fts` (FTS5).

- **9 scopes:** `short` (conversation), `long`, `agent`, `business`,
  `user_pref`, `website`, `email`, `contact`, `task`. `kind` is a
  free-form string.
- **Dedupe:** every write computes
  `sha256(scope|owner|kind|normalized title|normalized content)`
  (normalization = lowercase + whitespace collapse) into the UNIQUE
  `dedupe_hash` column — writing the same memory twice yields one row.
- **Retrieval:** `search()` is FTS5-first (`memories_fts` MATCH, kept in
  sync by insert/update/delete triggers) with a LIKE fallback when FTS
  finds nothing or the query is not valid FTS syntax. `semantic_search()`
  uses the configured provider's `embed()` when available and silently
  falls back to FTS.
- **Summarization:** `summarize_scope(scope, owner)` asks the provider to
  condense a scope's memories and stores the summary back as a memory.
- **Housekeeping:** `prune_expired()` deletes rows past `expires_at`;
  `stats()` returns per-scope counts. Full CRUD: `add`, `get`, `list`,
  `update`, `delete`, `delete_scope`.

### `service.py` — helpers used by agents and other modules
`remember_business_fact()` (scope `business`), `remember_email_thread()`
(scope `email`), `recall_for_context()` (multi-scope recall for prompts),
`save_contact_memory()` plus contact upserts into the `contacts` table.

---

## Email system (`app/email/`)

### `accounts.py` — accounts, incl. per-project accounts
CRUD over `email_accounts`. Passwords are stored only as Fernet tokens
(`password_encrypted`) and are never present in any dict returned to the
API layer (`_public()` field list). Encryption modes per protocol:
`ssl` | `starttls` | `none`. `smtp_connect()` / `imap_connect()` build the
raw clients. `test_connection()` tries SMTP login and IMAP login
**separately** and reports each result.

**Per-project accounts (new):** `email_accounts.project_id` optionally
binds an account to one project (`NULL` = global account). Creating or
updating an account validates that the project exists.
`list_accounts(user_id, project_id=...)` filters by binding.

**`resolve_account_for_project(user_id, project_id)`** — the single place
that decides which mailbox sends for a project:

1. Accounts bound to that project: `is_default` first, then lowest id.
2. Fallback: the user's default account (`get_default_account()`:
   `is_default` first, then lowest id).
3. `project_id=None`, or a project with no bound accounts, resolves to
   the default account. Returns `None` only when the user has no accounts
   at all.

Used by compose/send and by outreach sending, so a project always mails
from its own mailbox when one is bound, and from the global default
otherwise. The returned internal dict includes the decrypted password —
it never leaves the backend.

### `send.py` — SMTP send
`build_mime()` builds the RFC822 message (text + optional HTML +
attachments); `send_message()` sends via the account's SMTP settings and,
on success, records the message in `email_messages` with `folder='sent'`
and returns the Message-ID. Thread keys are computed the same way as in
sync, so sent mail joins its thread.

### `sync.py` — IMAP sync, parsing, threading
- `sync_account(account_id, folder='INBOX', limit=100)` fetches new
  messages (second sync of the same folder imports 0 — UIDs are tracked).
- `parse_message()` is deliberately defensive: headers are decoded, text
  and HTML bodies extracted, attachments written to
  `<data_dir>/attachments/<message id>/<filename>` with rows in
  `email_attachments`. One malformed message never aborts a sync.
- **Threading:** `compute_thread_key()` unifies a conversation from
  `References` / `In-Reply-To` message-ids, falling back to normalized
  subject (Re:/Fwd: prefixes stripped) + participants. The key is stored
  on every message (`thread_key`) and powers the thread view.

### `workspace.py` — local mailbox queries
Folders are local labels on `email_messages.folder` (`inbox`, `sent`,
`archive`, `trash`, `spam`, `drafts`); starring is `is_starred`.
`list_messages()` supports folder, text search, starred, thread, account
and **project** filtering (project = only that project's bound accounts)
with paging. `folder_counts()` powers the folder pane (also
project-filterable). `move_message()` updates the local folder and makes
a best-effort IMAP move — the local field is the source of truth and an
IMAP failure never fails the operation.

### `assistant.py` — AI help, approval-first
- `summarize_thread()` — summary of a thread; also written to email memory.
- `draft_reply()` — drafts using the thread + business/website memory +
  contact history. It only ever creates an `email_drafts` row with status
  `pending_approval`.
- `approve_draft()` — the **only** send path for assistant drafts: sends
  via `send.py` and marks the draft `sent`. `reject_draft()` discards.
- `extract_action_items()` — names, deadlines, requests from a message.
- `classify_message()` — one of `interested`, `objection`, `question`,
  `spam`, `other`, stored as `ai_category`.

**Approval-first flow (whole email system):** agents and the AI assistant
create drafts in `pending_approval`; a human approves in the Inbox (or via
`POST /api/email/drafts/{id}/approve`) and only then does SMTP send
happen. Direct user compose can send immediately only when the user
explicitly passes `approved: true`; otherwise compose also creates a
draft.

---

## Website crawler (`app/crawl/`)

### `crawler.py` — `crawl_site(start_url, max_pages=25, max_depth=2, rate_delay=0.3)`
Same-domain breadth-first crawl returning `{url, title, text}` pages.
- **SSRF guard:** the host is resolved and **every** resulting IP is
  checked; private, loopback, link-local, multicast and reserved
  addresses are blocked, as are non-http(s) schemes. Link-local
  (including cloud metadata `169.254.x.x`) stays blocked even in local
  mode. `OPENEXPLEE_ALLOW_LOCAL_CRAWL=1` allows private/loopback for
  local dev/test sites only.
- **robots.txt** is fetched and respected; pages over 2 MB are skipped;
  a per-domain rate delay applies. User-Agent: `OpenExpleeBot/1.0`.

### `extract.py`
`extract_page()` (BeautifulSoup: strips script/style/nav/footer/header,
returns title, text, meta description, headings) and
`extract_business_profile(pages, provider)` — asks the provider for a
structured profile JSON; if the output is not valid JSON it falls back to
regex-extracted emails/phones/socials and a first-paragraph description,
so even the mock provider yields a usable profile.

### `knowledge.py`
`index_website()`: crawl → store pages in `crawl_pages` → extract profile
→ write `website`/`business` memories (same dedupe scheme as the memory
store) → update `project_docs` for a matching project → update the
`websites` row (`status`, `pages_count`, `last_indexed_at`, `error`).

---

## Search stack (`app/search/`)

### `router.py` — one `search()` for everything
`search(query, providers=None, limit=10)` tries lanes in priority order —
**tavily → linkup → exa → langsearch → serper → searxng → duckduckgo** —
and the first non-empty result wins. Results are `SearchResult`
`{title, url, snippet, source_provider}`.
- **Credit accounting:** monthly soft caps in `search_usage`
  (provider + `YYYY-MM`): tavily 1000, linkup 4000, exa 2500,
  langsearch 100000, serper 2500; searxng/duckduckgo/mock uncapped. A
  provider at its cap is skipped until next month.
- **Caching:** results cached 24 h in `search_cache` keyed by a hash of
  the normalized query.
- `OPENEXPLEE_SEARCH_MOCK=1` enables the deterministic mock lane (tests).
- `provider_status()` reports configured/capped/used per provider.

### `providers.py` — the lane clients
One httpx client per lane (`search_tavily`, `search_linkup`, `search_exa`,
`search_langsearch`, `search_serper`, `search_searxng`,
`search_duckduckgo`, `search_mock`). Every client is key-optional: with no
key it returns `[]` and records a note in `LAST_STATUS` instead of
raising. Keys resolve via `base.py:get_provider_key()` — the encrypted
`provider_keys` settings entry first, then the environment variable
(`TAVILY_API_KEY`, `LINKUP_API_KEY`, `EXA_API_KEY`, `LANGSEARCH_API_KEY`,
`SERPER_API_KEY`). SearXNG uses `SEARXNG_URL`; DuckDuckGo is keyless
(uses the optional `ddgs` package).

### `enrich.py` — company enrichment
`enrich_company(name_or_url)` fetches the company's site (SSRF-guarded,
single page) and extracts `{name, domain, website, description, industry,
size_guess, services, emails, phones, socials, founders}` via the provider
(ScrapeGraphAI-style prompt → JSON) with regex fallbacks. Never raises.

### `emailfinder.py` — the $0 email finder (Scout pattern)
`find_email(first, last, domain, verify=True)`:
1. **Pattern detection:** collect addresses published on the domain's own
   website and infer the format (`first.last`, `fl`, …).
2. **Candidate generation:** build candidate addresses for the person.
3. **MX lookup:** dnspython if installed, else DNS-over-HTTPS against
   Cloudflare (`application/dns-json`).
4. **SMTP RCPT probe:** throttled to at most 5/second, sequential, with
   **catch-all detection** (a random address is probed too — if it also
   "exists", the domain is catch-all and confidence drops).
5. Returns the best candidate with a **0–100 confidence** and a status.
   Offline or unverifiable it degrades to `pattern_only` / `unknown` —
   it never crashes. Warning (also in the code): bulk SMTP probing can
   get the sender IP blacklisted; that is why probes are throttled.

### `adapters.py` — optional external tools
Each adapter detects absence and returns a clear status — never fakes
results, never raises:
- **gosom** (Google Maps scraper): HTTP API at `GOSOM_API_URL`
  (default `http://localhost:8080/api/v1/jobs`); local-only by design.
- **theHarvester**: GPL-2.0 sidecar run as a separate process via its CLI.
- **JobSpy**: optional Python library (`pip install python-jobspy`).

---

## Lead pipeline & GTM (`app/gtm/`)

### `projects.py` — projects (rich, new)
CRUD over `projects`, now including the rich profile fields `services`,
`target_audience`, `tone_notes`, `details` and the research columns
(`research_status`, `research_error`, `research_profile`,
`research_sources`, `researched_at`). `create_from_website()` makes a
website row, indexes it, and creates the project from it.
`bind_email_account(project_id, account_id, user_id)` sets
`email_accounts.project_id` (the per-project mailbox binding).
Creating a project through the API with a website/description/services
**automatically enqueues research** (see below).

### `goal.py`
One goal per project (`goals.project_id` is UNIQUE, upsert on save).
`goal_type` must be one of `call`, `writing`, `signup`, `meeting`, `link`;
plus free `goal_text`, `link` and `surface`.

### `segments.py`
Segment CRUD over the full Explee-style schema (list fields — `keywords`,
`positive_criteria`, `negative_criteria`, `example_clients` — stored as
JSON text). Segments start as `draft` and become usable via
`approve_segment()` (`draft → active`). `build_segment_from_chat()` turns
chat messages into a draft segment via the provider.

### `chat.py`
GTM chat sessions/messages (`chat_sessions`, `chat_messages`).
`post_message()` runs the provider with project + segment context; when
the reply parses as a segment proposal JSON it is stored as a **draft**
segment and returned in the message meta so the UI can offer Approve/Edit.

### `leads.py` — CRUD + the hunt loop
`run_segment_search(segment_id)` (the AI_Find_Customer pattern):
build queries from the segment → `search()` → enrich each company →
dedupe by domain → score with the provider rubric → insert leads.
Stop conditions are checked every round: `target_lead_count` reached,
`max_rounds` exhausted, or new leads in a round below `min_new_leads`.
Also lead CRUD and CSV export (`leads_to_csv` / `export_leads_csv`).

### `outreach.py` — sequences, outbox, heartbeat
- Sequences: `outreach_sequences.steps` is a JSON list of
  `{delay_days, subject, body_template}`. `generate_sequence()` drafts
  steps with the provider; templates render per-lead (`_render`).
- `build_outbox()` creates one `outbox` row per lead/step in
  `pending_approval`. `approve_outbox` / `reject_outbox` are the human
  gate.
- `send_approved()` sends due approved items through the email module,
  resolving the sending account **per project** via
  `resolve_account_for_project()` (project mailbox first, default
  fallback). If the email module/account is unavailable the failure is
  reported and items stay `approved` — nothing is silently dropped.
- `heartbeat()` (Sellbird pattern, reimplemented) priority:
  **1) handle replies → 2) send approved due items → 3) create drafts**
  (build outbox for sequences that have none). Prospecting is the
  scheduler's/agent layer on top of this.

### `inbox_gtm.py` — reply classification for GTM
`classify_message()` classifies a stored email as an outreach reply with
SalesGPT-style stage + one of `interested`, `meeting_booked`, `objection`,
`not_interested`, `unsubscribe`, `out_of_office`, `referral`, `other`,
plus confidence and a one-line summary. `classify_pending()` batches
unclassified inbox mail; `list_classified()` lists results (the Inbox can
be filtered by project through the email API's `project_id` parameter).

### `analytics.py`
`funnel()` — projects → segments → leads → contacted → replies →
meetings/goal conversions; `per_segment_stats()`; `search_usage_summary()`
(monthly usage vs caps).

### `research.py` — automatic project research (new)
Runs as a queued agent task (kind `project_research`, agent `scout`):
`enqueue_research(project_id, user_id)` queues it; `run_project_research()`
is the synchronous worker. Steps:

1. Set `research_status='running'`.
2. **Crawl** the project's website (reusing an already-indexed `websites`
   row when present) → crawl business profile + sources list.
3. **Search** a few queries about the business → snippets + sources.
4. **Synthesise** with the provider (JSON mode). Every external step is
   guarded: a failed crawl or search degrades the profile, never crashes
   the run. Only a total failure (e.g. project missing) sets
   `research_status='failed'` with `research_error` and fails the task.
5. **Store** the profile on the project (`research_profile`,
   `research_sources`, `researched_at`, `research_status='done'`), write
   it to business memory (owner `project:<id>`, best-effort), and create
   the profile's segment as a **draft** (skipped if an identical draft
   name already exists).

**Stored profile shape** (`research_profile`, JSON):

```json
{
  "summary": "one-paragraph description of the business",
  "services": ["..."],
  "products": ["..."],
  "icp": "ideal customer profile, as text",
  "selling_points": ["..."],
  "competitors": [{"name": "...", "note": "..."}],
  "suggested_goal": {"goal_type": "", "goal_text": "", "link": "", "surface": ""},
  "segment_draft": {"name": "", "pain": "", "use_case": "",
                    "keywords": [], "positive_criteria": [],
                    "negative_criteria": [], "example_clients": [],
                    "decision_maker": "", "target_geo": "",
                    "target_company_size": ""}
}
```

Fields fall back to the crawl profile and then to the project's own
fields, so the shape is always complete. **Approval:** the segment draft
stays `draft` until the user approves it
(`POST /api/segments/{id}/approve`) — research never activates a segment
or sends anything by itself. Re-running research
(`POST /api/projects/{id}/research`) repeats the whole flow and refreshes
the profile.

### The GTM flow, end to end
**Project** (rich business details) → automatic **research** → business
profile + segment draft → **Goal** → user **approves/edits the segment**
→ **hunt loop** finds and scores leads → **outreach sequence** → outbox
in `pending_approval` → user approves → **heartbeat** sends approved,
classifies replies, drafts follow-ups → **analytics** funnel.

---

## Providers (`app/providers/`)

### The contract (`base.py`)
`Provider` protocol / `BaseProvider`: `name`,
`chat(messages, json_mode=False, model=None) -> str`, optional
`embed(texts)`. Implementations: `mock.py` (deterministic; in JSON mode
it inspects the prompt and returns valid JSON shaped for the caller),
`openai_compat.py` (any `POST {base_url}/chat/completions` Bearer API),
`anthropic.py` (native Messages API, default model `claude-sonnet-4-5`),
`cli_bridge.py` (subprocess CLIs).

### `registry.py` — resolution and priority
`get_provider()` (30 s cache; `clear_cache()` after settings changes):
1. `OPENEXPLEE_PROVIDER` env override (a provider name, `cli`, `mock`, …).
2. The saved engine prefs (`app_settings` key `engine`: `use_cli`,
   `priority`, forced `provider`) — default priority:
   `cli → ollama → anthropic → openai → openrouter → groq → cerebras →
   github → nvidia → huggingface → mistral → deepseek → sambanova →
   cohere → cloudflare → mock`.
3. First usable entry in that order wins: CLI bridge if a CLI is enabled
   and installed, Ollama if its probe answers, an API preset if a key is
   stored (or in the environment for `OPENAI_API_KEY` /
   `ANTHROPIC_API_KEY`).
4. Nothing usable → `MockProvider`, reported as **`mock (fallback)`**.

`list_provider_status()` powers Models & Keys: per provider — configured
or not, masked key tail only, model, free-tier note. Raw keys are never
returned.

### CLI bridges (`cli_bridge.py`) — every bridge
Detection = binary found on `PATH` (`shutil.which`); `status()` also
probes `--version`. `run_prompt()` runs the binary headless in a
**temporary working directory** with a 300 s timeout; the user's CLI
login is used as-is and never leaves the machine. Order tried:
`CLI_ORDER` below.

| # | Name | Binary | Headless invocation | Notes |
|---|---|---|---|---|
| 1 | claude (Claude Code) | `claude` | `claude -p {prompt}` | Your Claude account login (subscription or API billing) |
| 2 | codex (Muse CLI) | `codex` | `codex exec {prompt}` | Your OpenAI/ChatGPT account login |
| 3 | opencode (OpenCode) | `opencode` | `opencode run {prompt}` | Free/open-source; uses the provider you configured in OpenCode |
| 4 | gemini (Gemini CLI) | `gemini` | `gemini -p {prompt}` | Free Google-login tier for individuals **moved to Antigravity CLI in June 2026**; Gemini CLI still works with a Gemini API key or Code Assist licence |
| 5 | antigravity (Antigravity CLI) | `antigravity` | `antigravity -p {prompt}` | Google's free path: free account with a weekly quota |
| 6 | **goose** (Goose) | `goose` | `goose run --no-session -t {prompt}` | Free/open-source (Apache-2.0); uses whatever provider you configured in Goose, incl. local Ollama |
| 7 | **kiro** (Kiro CLI) | `kiro-cli` | `kiro-cli chat --no-interactive {prompt}` | Free tier: $0 plan with 50 credits/month — sign in with an AWS Builder ID or social login (API-key auth is paid-only) |
| 8 | **copilot** (Muse CLI) | `copilot` | `copilot -p {prompt} -s --allow-all-tools --no-ask-user` | Works with Copilot Free (limited monthly requests) and paid plans; login via `copilot login` or `GH_TOKEN` |
| 9 | **qwen** (Qwen Code) | `qwen` | `qwen -p {prompt}` | **Free Qwen OAuth tier was discontinued on 2026-04-15**; free path today is local models via Ollama/vLLM or a BYOK key |
| 10 | **amazonq** (Amazon Q Developer CLI, legacy) | `q` | `q chat --no-interactive --trust-all-tools {prompt}` | Free tier: 50 agentic requests/month with a free AWS Builder ID. **Deprecated — AWS replaced it with Kiro CLI** |
| 11 | **aider** (Aider) | `aider` | `aider --message {prompt} --yes-always --no-auto-commits --no-git --no-check-update` | Free/open-source (Apache-2.0); needs a model — free path is local Ollama or free API keys |
| 12 | **continue** (Continue CLI) | `cn` | `cn -p {prompt} --silent` | Free/open-source; free path is local models or Continue Hub free models |

(Bold = the 7 bridges added in the free-providers lane; `claude`, `codex`,
`opencode`, `gemini`, `antigravity` predate it.)

### API presets (`registry.py: PRESETS`) — every preset
All presets except `anthropic` go through the OpenAI-compatible provider.
A hosted preset needs a key (saved in Models & Keys); `ollama` and
`llamacpp` are local and keyless.

| Name | Base URL | Default model | Free tier (honest note) |
|---|---|---|---|
| openai | `https://api.openai.com/v1` | `gpt-4o-mini` | Paid (no free tier) |
| openrouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` | Free models available (`:free` variants); key still required |
| deepseek | `https://api.deepseek.com/v1` | `deepseek-chat` | Paid, low cost (no free tier) |
| groq | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` | Free developer tier with rate limits |
| **cerebras** | `https://api.cerebras.ai/v1` | `llama-3.3-70b` | Free tier with rate limits — very fast inference |
| **github** (GitHub Models) | `https://models.github.ai/inference` | `openai/gpt-4o-mini` | Free with a GitHub account (personal access token), rate-limited |
| **huggingface** | `https://router.huggingface.co/v1` | `meta-llama/Llama-3.3-70B-Instruct` | Free monthly inference credits on the HF router |
| **nvidia** | `https://integrate.api.nvidia.com/v1` | `meta/llama-3.3-70b-instruct` | Free API key with build.nvidia.com credits |
| **cloudflare** (Workers AI) | `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1` | `@cf/meta/llama-3.3-70b-fp8-fast` | Free 10,000 neurons/day; **put your own account ID in the base URL** |
| **mistral** | `https://api.mistral.ai/v1` | `mistral-small-latest` | Free Experiment tier in La Plateforme |
| **sambanova** | `https://api.sambanova.ai/v1` | `Meta-Llama-3.3-70B-Instruct` | Free tier credits for new accounts |
| **cohere** | `https://api.cohere.ai/compatibility/v1` | `command-r` | Free trial key, rate-limited, non-production use |
| ollama | `http://localhost:11434/v1` | `llama3.1` | Local, free, no key |
| llamacpp | `http://localhost:8080/v1` | `local-model` | Local, free, no key |
| anthropic (native, not a preset) | `https://api.anthropic.com/v1/messages` | `claude-sonnet-4-5` | Paid |

(Bold = the 8 presets added in the free-providers lane.) A stored key's
custom `model` / `base_url` overrides the preset defaults.

### Mock fallback
The mock provider is deterministic and always available. In JSON mode it
returns plausible, valid JSON shaped for the calling feature (segment
building, lead scoring, classification, profile extraction); in text mode
a canned helpful reply. It makes the unconfigured app fully demonstrable,
but it is **not intelligent** — the UI and `provider.name` label it
honestly (`mock` / `mock (fallback)`).

---

## Diagnostics — the Doctor (`app/diagnostics/`)

Read-only checks (`checks.py`) + safe repairs (`fixes.py`), exposed by
`app/api/diagnostics_api.py` and shown on the frontend **Doctor** page.
Every check returns `{id, category, status: ok|warning|error, message,
fix_hint, fix: <fix_id or None>, detail}`. `run_all_checks()` wraps every
check in try/except — a crashing check becomes an `error` entry, never an
exception. Doctor settings live in `app_settings` under key `doctor`:
`{"auto_fix_on_startup": true}` (default ON).

### Every check (17)

| Check id (category) | What it verifies | Fix offered |
|---|---|---|
| `database` (database) | DB answers `SELECT 1` and all expected migration columns exist (`email_accounts.project_id`; the nine `projects` research/profile columns) | `run_migrations` |
| `data_dir` (storage) | Data dir exists, is writable (temp-file probe), and has the `attachments/`, `cache/`, `logs/` subfolders | `create_dirs` (missing dir/subfolders; a non-writable dir has no fix) |
| `encryption` (security) | The secret key is set and a Fernet encrypt/decrypt roundtrip works | none — a human must fix `OPENEXPLEE_SECRET_KEY` |
| `worker` (agents) | The task-worker thread is alive (under pytest it reports a warning by design) | `restart_worker` |
| `scheduler` (agents) | APScheduler is running and lists its jobs | `restart_worker` (restarts worker + scheduler) |
| `email_accounts` (email) | Per account: configured, tested-ok, untested, or failing (last test result). No accounts = warning, not error | none directly — use the per-account re-test (`retest_email`) / fix credentials in Inbox |
| `providers` (providers) | An AI provider is resolved; warns when only the mock fallback is active or an engine preference points at an unavailable CLI | none — configure in Models & Keys (`retest_providers` refreshes status) |
| `search` (search) | At least one search lane is usable; warns when lanes are at their monthly cap | none — add a key or wait for the monthly reset |
| `external_tools` (tools) | Optional adapters (gosom, theHarvester, JobSpy) present or cleanly absent | none — optional installs |
| `disk_space` (storage) | Free space on the data-dir disk (warning/error at low thresholds) | none — free space or move the data dir |
| `tasks_health` (agents) | No tasks stuck in `running` for over 30 minutes; recent failed tasks are retryable kinds (`project_research`, `prospect`, `segment_build`, `handle_inbox`) | `fix_stuck_tasks` / `requeue_failed` |
| `approvals` (email) | Pending-approval drafts/outbox items are not piling up or going stale | none — review them in Inbox/Outreach |
| `backups` (storage) | A `backups/` folder exists and the newest backup is fresh | `create_backup_dir` (missing folder only) |
| `fts_index` (memory) | `memories_fts` row count matches `memories` | `rebuild_fts` |
| `default_config` (config) | Expected default settings keys exist | `restore_defaults` |
| `stale_locks` (storage) | No stale `*.lock` / `*.pid` files directly in the data dir | `clear_stale_locks` |
| `logs_size` (storage) | No log file in the data dir is larger than 10 MB | `rotate_logs` |

### Every fix (12) — all are in the safe set
Each fix returns `{fix, ok, message, before, after}` and is executed only
through `run_fix()`, which **audit-logs every run**.

| Fix id | What it does |
|---|---|
| `create_dirs` | Creates the data dir and the `attachments/`, `cache/`, `logs/`, `backups/` subfolders |
| `run_migrations` | Re-runs `init_db()` — creates missing tables and adds missing migration columns |
| `rebuild_fts` | Rebuilds the `memories_fts` FTS5 index from `memories` |
| `fix_stuck_tasks` | Marks tasks stuck in `running` > 30 min as `failed` with error `marked failed by Doctor (stuck)` |
| `requeue_failed` | Re-queues recently failed tasks of retryable kinds only |
| `restart_worker` | Restarts the task worker thread (and the scheduler when it is down) |
| `restore_defaults` | Restores missing default settings keys only — existing values are kept |
| `create_backup_dir` | Creates the `backups/` folder (does not itself take a backup) |
| `clear_stale_locks` | Deletes **only** `*.lock` / `*.pid` files directly in the data dir |
| `rotate_logs` | Renames oversized logs to `<name>.1` — content is kept, never deleted outright |
| `retest_email` | Re-runs the SMTP+IMAP connection test for one account (`params.account_id`) |
| `retest_providers` | Clears the provider cache and re-resolves/reports the active provider |

### Hard limits (by design)
- **Never touches credentials or secrets** — no fix reads, changes or
  deletes API keys, mailbox passwords, or provider/account configuration
  values.
- **Never deletes user data** — no fix deletes email messages, memories
  content, leads, projects or drafts. The only deletions anywhere are
  stale `*.lock`/`*.pid` files in the data dir; log rotation renames
  instead of deleting.
- **Audit-logged:** every executed fix (manual, fix-all, or startup)
  writes an `audit_log` row (`doctor.fix` / `doctor.autofix.startup`)
  with the fix id and its before/after.
- **Startup auto-fix:** when `auto_fix_on_startup` is ON (default),
  `app/main.py` runs `run_startup_autofix()` in a background thread after
  boot: it runs all checks and applies the safe fix for each non-ok check
  (each fix at most once). It never blocks or breaks startup, and it is
  skipped under pytest. Turn it off on the Doctor page or via
  `PUT /api/diagnostics/settings`.
- The support summary (`GET /api/diagnostics/summary`) is plain text and
  **redacted**: check lines and counts only — never keys, passwords or
  message content.

---

## Tools Directory (`app/tools_catalog/`)

Static catalog data in `data.json`, served read-only by
`app/api/tools_api.py` (list with `?category=&status=&q=` filters, `/meta`
counts, single entry by id). Generated by `scripts/build_tools_catalog.py`
from the verified research notes. At the time of writing it holds **62
entries**: 24 `integrated`, 4 `installable`, 34 `reference`.

Top-level shape: `{"meta": {...}, "tools": [ <entry>, ... ]}`.
`meta` carries `generated_from`, an `honesty_note` ("integrated" means the
app code actually calls it; "installable" = optional adapter whose absence
is detected and reported; "reference" = researched pattern source, not
bundled) and a `rejected` list (e.g. MailFinder — GPL-3.0, discontinued,
hardcoded third-party API keys + runtime-fetched validator; listed as a
reference entry with a security warning, never installable).

Entry schema (every field present on every entry; nullable fields are
`null` when unknown):

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Stable slug, e.g. `tavily` (the API lookup key) |
| `name` | string | Display name |
| `description` | string | What the tool is, incl. free-tier facts |
| `use_case` | string | How OpenExplee uses / would use it |
| `category` | string | One of: AI Models & Inference, Lead Generation & Enrichment, Web Search & Research, Email & Communication, Agent Frameworks, Outreach & Sales, Website Crawling, Workflow Automation, Browser Automation, System & Diagnostics |
| `integration_status` | string | `integrated` \| `installable` \| `reference` |
| `license` | string \| null | SPDX-style licence of the upstream project |
| `website` | string \| null | Project homepage |
| `github` | string \| null | GitHub URL |
| `stars` | number \| null | GitHub stars at research time |
| `install_requirements` | string | How to install / what it needs |
| `os_support` | string[] | e.g. `["linux", "macos", "windows"]` |
| `local_ok` / `vps_ok` | bool | Suitable for local / VPS use |
| `api_key_required` | bool | Needs an API key |
| `agent_compatible` | bool | Usable by agents |
| `notes` | string | Trap notes: pricing traps, licence warnings, security warnings |

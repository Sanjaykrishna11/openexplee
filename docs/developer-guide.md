# OpenExplee — Developer guide

## Project structure

```
run.py                  uvicorn entrypoint (host/port from app.config.settings)
pyproject.toml          project metadata
requirements.txt        runtime deps (fastapi, uvicorn, pydantic>=2, httpx,
                        cryptography, argon2-cffi, apscheduler, beautifulsoup4,
                        python-multipart, python-dotenv — the app loads the
                        repo-root .env itself at startup; ddgs optional,
                        commented)
requirements-dev.txt    runtime + pytest
app/
  __init__.py           __version__
  main.py               FastAPI app: startup, router mounting, frontend static
  config.py             env-driven settings (single `settings` object)
  db.py                 get_conn() + init_db() — ALL tables, idempotent + migrations
  security.py           argon2 passwords, Fernet secrets, sessions, get_current_user
  audit.py              audit.log() — never raises
  providers/            base (protocol), registry (resolution + PRESETS),
                        cli_bridge, openai_compat, anthropic, mock
  agents/               definitions (seeded agents), tasks (queue), runner
                        (worker + handlers), scheduler (APScheduler), tools
  memory/               store (MemoryStore, FTS5) + service helpers
  email/                accounts, send, sync, workspace, assistant
  crawl/                crawler (SSRF + robots), extract, knowledge
  search/               router (one search()), providers, base, enrich,
                        emailfinder, adapters
  gtm/                  _common, projects, goal, segments, chat, leads,
                        outreach, inbox_gtm, analytics, research
  diagnostics/          checks (read-only probes) + fixes (safe repairs)
  tools_catalog/        data.json — the Tools Directory catalog (static data)
  api/                  one router per area: auth, settings_api, system,
                        memory_api, agents_api, email_api, gtm_api,
                        websites_api, tools_api, diagnostics_api
frontend/               vanilla JS SPA (index.html, styles.css, app.js, js/)
deploy/                 Dockerfile, docker-compose.yml, install.sh,
                        openexplee.service, backup.sh, restore.sh
scripts/                build_tools_catalog.py, dev_check.sh
tests/                  pytest suite (see below)
docs/                   this documentation
```

## Running the tests — read this first

```bash
.venv/bin/python -m pytest
```

Use the module form. The bare `.venv/bin/pytest` script can miss the repo
root on `sys.path` (the `app` package then fails to import) — running
pytest *through* the venv's Python puts the working directory on
`sys.path` and the suite passes. `tests/conftest.py` sets
`OPENEXPLEE_DATA_DIR` to a temp dir and forces the mock provider before
importing the app, and the app skips starting its background worker and
scheduler under pytest, so tests are deterministic and need no network
(local SMTP/IMAP fixture servers and a local fixture website are used
instead).

## Runtime notes

- **Provider status cache (60s TTL).** Probing every CLI (binary
  detection, version, login signal) and API provider on each page load
  is slow, so provider status is cached in memory for **60 seconds**:
  repeat status requests inside the TTL return the cached result
  without re-probing. An explicit **Refresh status** in Connect
  Accounts bypasses the cache and re-probes. Anything that changes
  connection state (connect, key save/test) invalidates the cache, so
  the UI never shows a stale Connected.
- **SQLite: WAL + `synchronous=NORMAL`.** Connections run in WAL
  journal mode (one writer, many readers — the right shape for the
  background worker + API in one process) with
  `PRAGMA synchronous=NORMAL`: commits are durable across app crashes
  and only an OS crash/power loss can lose the very last commits, in
  exchange for avoiding an fsync per transaction. That is the correct
  trade for a local-first single-user app; it is also why backups must
  archive the whole data dir (the `-wal` sidecar holds recent writes).
- **Lifespan shutdown.** Startup/shutdown live in the FastAPI
  **lifespan** handler in `app/main.py`: startup runs `init_db()`,
  agent seeding, the task worker, the scheduler and the Doctor
  auto-fix thread; on shutdown the lifespan exits cleanly — the
  scheduler is stopped and the worker is signalled to finish its
  current task and exit, so a restart never leaves a task stuck in
  `running` from a killed process (the Doctor's stuck-task check is
  the backstop).

## How to add…

### …a new CLI bridge (`app/providers/cli_bridge.py`)
1. Add one entry to `CLI_COMMANDS`: the headless invocation template.
   `{prompt}` is substituted as a **single argv element** — never build a
   shell string. Pattern: `<binary> <headless flags> {prompt}`; the first
   element is the binary name used for `PATH` detection.
2. Add one entry to `CLI_META`: `label`, honest `free_tier` text,
   `install_hint`, `version_args` (default `["--version"]`).
3. Add the name to `CLI_ORDER` at the position it should be tried.
That is all — `status()`, `first_available()` and the registry pick it up,
and Models & Keys shows it automatically.

### …a new API preset (`app/providers/registry.py`)
1. Add one entry to `PRESETS`: `{"base_url": ..., "model": <sensible
   default>}`. If the service is OpenAI-compatible (almost all are), no
   new provider class is needed — `OpenAICompatProvider` handles it.
2. Add an honest entry to `PRESET_META` (`free_tier` text + `free_models`)
   — if there is no free tier, say so, like `openai`/`deepseek` do.
3. Insert the name into `DEFAULT_PRIORITY` where it belongs.
4. Add the name to `KNOWN_PROVIDERS` in `app/api/settings_api.py` so the
   masked key view includes it even before a key is saved.
A stored key's custom `model`/`base_url` must keep overriding the preset
defaults (that behaviour lives in `_build_named()`).

### …a new agent
Add a dict to `DEFAULT_AGENTS` in `app/agents/definitions.py`:
`{name, role, instructions, tools: [...], enabled: 1}`. Seeding is
insert-or-repair on startup, so existing installs gain the agent without
a migration. Only list tools that exist in `app/agents/tools.py: TOOLS` —
`run_tool()` enforces the list at call time. If the agent needs a new
task *kind*, add a handler in `app/agents/runner.py` and dispatch it in
`execute_task()`.

### …a new agent tool (`app/agents/tools.py`)
Write `_tool_<name>(args: dict, agent: str | None) -> dict` returning a
JSON-able dict (errors as `{"error": "..."}`, never raise across the
registry boundary), register it in `TOOLS` with a description and a
`permission` of `read` or `write`, then grant it to agents in
`definitions.py`. Cross-lane imports (search, crawl) are done lazily
inside the function so the module always loads. Anything that sends or
mutates outside the app must stay approval-gated like `draft_email`.

### …a Tools Directory entry (`app/tools_catalog/data.json`)
Append an object to `tools` with **every** schema field (see
[modules.md](modules.md#tools-directory-apptoolscatalog)) — nullable
fields are `null`, never omitted. Be honest with `integration_status`:
`integrated` only if app code actually calls it. Prefer regenerating via
`scripts/build_tools_catalog.py` when bulk-updating from research notes.
The API serves the file read-only; no code change is needed.

### …a new Doctor check or fix (`app/diagnostics/`)
Checks: return the standard dict via `_result(...)`, register in
`_CHECKS`. Fixes: implement `fix_<name>(ctx) -> {fix, ok, message,
before, after}`, register in `FIXES`, and add the id to `SAFE_FIXES`
only if it obeys the hard limits (never credentials, never user data —
see [modules.md](modules.md#diagnostics--the-doctor-appdiagnostics)).
`run_fix()` audit-logs everything; do not call fix functions directly
from routes.

### …a new API endpoint
Add it to the owning router in `app/api/` (one module per area), protect
it with `Depends(get_current_user)`, validate input with a Pydantic
model, raise `HTTPException` with a clear `detail`, and document it in
[api.md](api.md). New router module? Add its name to `ROUTER_MODULES` in
`app/main.py` — mounting is defensive (ImportError → warning, app still
boots).

### …a new DB column/table
Tables are created in `app/db.py: SCHEMA_STATEMENTS`. For a column on an
existing table, add it to the `_MIGRATIONS` map instead of editing the
original CREATE statement — fresh and old databases then converge, and
you should also add the column to the Doctor's `EXPECTED_COLUMNS` in
`app/diagnostics/checks.py` so drift is detected.

### …a new theme (`frontend/theme-*.css`)

The frontend is a two-theme system over ONE shared DOM:

- `frontend/styles.css` — theme-agnostic components. It must never
  hardcode a colour, font, radius or shadow; everything visual comes from
  semantic tokens (`--bg`, `--surface`, `--text`, `--accent`, `--chart-1`…,
  `--sidebar-*`, `--font-*`, `--radius-*`, `--shadow-*`, `--backdrop`).
  `tests/test_themes.py` fails the build if the old palette's hex values
  reappear anywhere in `frontend/`.
- `frontend/theme-geist.css` / `frontend/theme-editorial.css` — the token
  definitions plus theme-scoped component overrides. Geist tokens live
  under `:root, html[data-theme="geist"]` with a dark variant inside
  `@media (prefers-color-scheme: dark)`; Editorial tokens live under
  `html[data-theme="editorial"]` only.
- `frontend/js/theme.js` — `setTheme()` flips `document.documentElement
  .dataset.theme`, persists to `localStorage` (`oe_theme`) immediately and
  to the account via `PUT /api/settings/general` with
  `{"data": {"theme": "<name>"}}`; `syncThemeFromServer()` applies the
  account choice after login. A boot script in `index.html` applies the
  local choice before first paint (no flash). Chart colours in `app.js`
  are `var(--chart-N)` references, so charts re-theme without a re-render.
- Switcher UI: any element with `data-theme-opt="geist|editorial"` works —
  one delegated click listener in `theme.js` drives the sidebar footer
  switcher and **Settings → Appearance** (`appearanceHtml()`).

To add a third theme: create `frontend/theme-<name>.css` defining every
token listed in `tests/test_themes.py: REQUIRED_TOKENS` under
`html[data-theme="<name>"]`, link it in `index.html`, add the name to
`OE_THEMES` in `js/theme.js`, and add a switcher button. Keep body-text
contrast ≥ 4.5:1 against `--bg` and `--surface`.

## Keyless parallel hunt (v3, `app/search/`)

- **`parallel_hunt.py`** — `run_hunt(segment_id, engines=None, prov=None,
  task_id=None, limit_per_source=20)`. Runs the selected engines
  concurrently (`ThreadPoolExecutor`, max 5 workers, 20s per-source
  timeout), dedupes by domain → LinkedIn URL → normalised name, then
  enriches (≤15), finds/verifies emails (≤20; SMTP budget 5s), scores
  with `score_candidate()` (provider JSON first, deterministic
  BANT/MEDDIC-style rubric on any failure) and inserts via
  `leads.create_lead`, respecting existing domains and the segment's
  `target_lead_count`. Per-source status is one of
  `done | empty | unavailable | timeout | error`; progress is logged to
  the task as `PROGRESS {json}` lines (read back via
  `GET /api/tasks/{id}/logs`). A zero-insert result returns an
  honest-zero `message` naming the sources and suggesting a free search
  key. Engines live in the `ENGINE_FUNCS` dict (ids: `jobspy`, `maps`,
  `osint`, `web`, `linkedin`, `community`) — tests monkeypatch that dict
  wholesale; never call engines directly in tests.
- **`tool_selector.py`** — pure, deterministic, no I/O.
  `engine_catalog()` returns the 6 engines (`{id, label, blurb}`);
  `select_engines(project, segment)` returns 3–4 `{id, reason}` picks.
  Signal priority: local (geo + local noun → `maps` first) > ecommerce
  (`community`, `maps`) > enterprise (200+ size or B2B signals →
  `linkedin`, `jobspy`) > SaaS/creator (`jobspy`, `community`,
  `linkedin`, `osint`) > default (`web`, `osint`, `linkedin`, `jobspy`).
  `app/gtm/onboarding.build_smart_qa()` uses it to pre-select the Q3
  engine options; the onboarding POST (`set_onboarding`) only persists
  `onboarding_status`/`onboarding_answers` on the project row — it has
  no goal/segment side effects.
- **Email finder notes:** `generate_candidates` skips malformed locals
  (no `.@domain`); blank first+last names route `find_email` to
  `find_role_emails` (`mode == "role"`); `verify_email_smtp` takes
  `budget_seconds=5.0` and returns `unknown` with a timeout note when
  the budget is exhausted mid-probe.

## Code conventions (from CONTRACT.md)

- **Stack discipline:** Python 3.12, FastAPI + Pydantic v2, stdlib
  `sqlite3` (WAL) — **no ORM**, APScheduler, httpx. Frontend is vanilla
  JS with **no build step** and no runtime CDN dependencies.
- **Core APIs are stable contracts:** `app.config.settings`,
  `app.db.get_conn()` / `init_db()`, `app.security.*`,
  `app.audit.log()`, `app.providers.registry.get_provider()`. Other
  modules import these; do not change their signatures casually.
- **Providers never hard-fail:** if nothing is configured, fall back to
  the mock provider and say so in `provider.name` (`mock (fallback)`).
- **Secrets:** API keys and mailbox passwords are stored only as Fernet
  tokens; API responses return masked tails only. Passwords are argon2
  hashes; session tokens are stored as SHA-256 hashes.
- **Approval-first:** anything an agent sends (email, outreach) is
  created in `pending_approval` and sent only after a human approves.
  No exceptions for new features.
- **Timestamps:** ISO-8601 UTC strings via
  `datetime.now(timezone.utc).isoformat()`.
- **Errors:** `HTTPException` with a clear detail at the API layer;
  internal helpers prefer returning status dicts over raising (see the
  search adapters and the email finder — they degrade, never crash).
- **Honesty rules:** optional external adapters detect absence and report
  "not installed" — never fake results. GPL/AGPL components run as
  separate processes or are clean-room reimplemented, never embedded in
  the MIT core.
- **Boot resilience:** `main.py` mounts routers defensively and startup
  steps (worker, scheduler, Doctor auto-fix) must never break boot.
- **Tests:** no network in tests — mock httpx or use local servers
  (aiosmtpd/pymap fixtures, local fixture site). New features ship with
  coverage in the matching `tests/test_*.py` file.

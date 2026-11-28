# OpenExplee — Build Report

Built 2026-11-26 by a 6-lane parallel build (backend core / agents+memory / email / crawler+search+GTM / frontend / tools+deploy+tests) against `CONTRACT.md`, the tool-stack map (`research_notes/openexplee-stack-map/report.md`) and the approved UI design system. Everything below marked "verified" was actually run in the build sandbox; the honest unverified list is at the end.

## Architecture & stack — and why

- **Python 3.12 + FastAPI + SQLite (WAL, stdlib sqlite3, no ORM) + APScheduler + httpx + Pydantic v2.** Single language, tiny dependency set, runs on modest hardware (a cheap VPS or an old laptop), no separate database server to install or maintain. SQLite WAL gives one-writer/many-reader concurrency that fits a single-user/small-team local-first tool; FTS5 (built into SQLite) powers memory + email search with zero extra services.
- **Frontend: vanilla-JS SPA, no build step** (Node exists in the sandbox, but a build step is one more thing that can break on a user's machine; the repo runs end-to-end from a fresh clone with only Python — verified, see below). Served by FastAPI from `frontend/`, following the approved design system exactly (trust blue `#2563EB`, slate neutrals, dark slate-900 sidebar, Plus Jakarta Sans + Fira Code, radius ≤8px, **no purple, no gradients** — grep-verified in the frontend source).
- **Same architecture locally and on a VPS:** the app is one process (API + task worker thread + APScheduler). Locally it is the "Local Engine" (subscription CLIs are shelled out to on the user's own machine; logins never leave it). On a VPS the same code runs under Docker/systemd 24/7.

## What was built, per module

- **Core (Lane 1):** env-driven config (secret key generated + persisted `0600` when unset), `init_db()` creating all 27 tables + FTS5 with sync triggers, argon2 password hashing, Fernet-encrypted secrets (API keys + email passwords), cookie/Bearer sessions (only token hashes stored), audit log. **Provider abstraction** with priority: env/engine override → subscription CLI bridge (detects `claude`/`codex`/`opencode`/`gemini`/`antigravity` via PATH, runs headless in a temp cwd) → local Ollama (probed, cached) → BYOK keys (OpenAI-compatible: OpenAI/OpenRouter/DeepSeek/Groq/llama.cpp; Anthropic native) → deterministic **mock provider** fallback so the app never hard-fails unconfigured. Settings API stores keys encrypted and only ever returns masked values.
- **Agents + Memory (Lane 2):** persistent memory with 9 scopes (short/long/agent/business/user_pref/website/email/contact/task), sha256 dedupe, FTS5 search with LIKE fallback, optional embedding semantic search (graceful FTS fallback), provider-based summarization, expiry pruning, full CRUD + contacts API. Six seeded agents (scout, writer, sender, handler, analyst, gtm) with per-agent tool permissions; 9 real tools (web_search, fetch_page with SSRF guard, memory_search/write, crawl_website, find_email, draft_email approval-gated, classify_reply with SalesGPT stages, score_lead with the Fit/Access/Opportunity/Competitive/Readiness rubric). Task queue with atomic claiming, logs, priorities, scheduled/background execution, heartbeat scheduler (15-min: inbox handling → outreach drafting → cleanup; hourly prune; daily summarize).
- **Email (Lane 3):** genuinely functional. Multiple accounts; SMTP send + IMAP receive/sync with ssl/starttls/none per protocol; credentials Fernet-encrypted; connection-test endpoint reporting SMTP and IMAP separately. Workspace: folders with counts, threads (References/In-Reply-To unification), attachments saved to disk + metadata, search, star/move. AI assistant: thread summaries (also written to email memory), reply drafting using thread + business/website memory + contact history, action-item extraction (names/deadlines/requests), classification. **Sending is approval-first:** agent drafts sit in `pending_approval`; only an explicit approve sends.
- **Crawler + Search + GTM (Lane 4):** SSRF-guarded crawler (DNS resolution + private/loopback/link-local blocking — link-local incl. cloud-metadata stays blocked even in local-test mode; robots.txt respected; rate limits) → business-profile extraction (LLM JSON with regex fallback) → website/business memories + project docs. One `search()` interface over Tavily/Linkup/Exa/LangSearch/Serper/SearXNG/DuckDuckGo with per-provider monthly credit accounting (stack-map caps) + 24h result cache; keyless lanes work with zero configuration. ScrapeGraphAI-style LLM enrichment; Scout-pattern email finder (site pattern detection → candidates → MX via dnspython or DNS-over-HTTPS → SMTP RCPT probe with catch-all detection → 0–100 confidence; degrades to pattern_only offline, never crashes). Optional adapters for gosom (REST), theHarvester (subprocess sidecar), JobSpy — all detect absence and report it, never fake results. Full GTM flow per the Explee blueprint: Projects (create-from-website) → Goal → Agent Chat (segment proposals as drafts with Approve/Edit) → Segments (full Explee schema + hunt-loop stop conditions) → hunt loop (search → enrich → dedupe → rubric scoring) → Outreach sequences + approval Outbox + heartbeat (replies > send > write > prospect) → reply classification → Analytics funnel.
- **Frontend (Lane 5):** 18 routes — login/register, Dashboard, Chat, Agents, Tasks, Projects + project detail with Goal editor, Segments + detail, Leads (Companies/People, scores + reasons, CSV export), Outreach (sequences, Outbox approve/reject, heartbeat), Analytics, Email workspace (account setup with Test Connection + Sync, folders, reading pane with AI actions, compose, drafts), Websites, Memory (+contacts), Tools directory, Models & Connect Accounts (provider/CLI status, masked key forms, engine priority), Deployment (live status + copyable install commands), Settings. Every button calls a real endpoint; backend 404s render an honest "module unavailable" state — no fake data anywhere.
- **Tools Directory (Lane 6):** 46 catalog entries generated from the verified research (8 integrated / 4 installable / 34 reference) with license + trap notes (Sellbird AGPL — architecture reimplemented, code not taken; MailFinder listed as rejected with its security warning; Agent Reach PyPI-squat warning). Deploy pack: Dockerfile, docker-compose, idempotent install.sh (Docker or venv path), systemd unit, backup/restore scripts. Docs: architecture, deployment, troubleshooting. README with both quickstarts and an honest-limits section.

## Test results (actual numbers)

- **Full suite, repo venv:** `26 passed, 1 xfailed, 0 failed` (6.2s).
- **Fresh-clone check:** source copied to a clean directory (no venv/data), fresh venv, `pip install -r requirements-dev.txt`, app imports with **all 9 routers mounted**, suite again **26 passed, 1 xfailed**.
- **Live boot check (fresh clone, real uvicorn on port 8791):** `/api/system/health` → `{status: ok, db_ok: true, provider: mock}`; frontend served (`<title>OpenExplee — Agentic GTM Platform</title>`); register → cookie session → `/api/auth/me` OK; `/api/tools` returned 46 entries; `/api/agents` returned the 6 seeded agents with real tool lists; memory add + FTS search roundtrip over HTTP OK; **a queued chat task was picked up by the background worker and reached `done` with no manual trigger** — the 24/7 background execution path is real.
- **Email protocol tests (part of the suite):** SMTP send verified against a real local **aiosmtpd** server (message arrived, `sent` row written); IMAP sync verified against a real local **pymap** server (genuine IMAP APPEND of fixture mail, sync imported 6 messages, thread unification correct, second sync imported 0); draft → approve → send flow verified end-to-end; password encryption roundtrip verified.
- **Lane-level suites during the build:** Lane 2 ran 34/34 (stub-core) and 27/27 (real-core) checks; Lane 4's end-to-end script passed all checks (crawl → index → project → goal → segment draft→approve → hunt loop inserted 3 scored leads → sequence → outbox → analytics).
- **The 1 xfail** (`test_agents.py::test_memory_tool_roundtrip_via_task`): with the deterministic mock provider, a chat task does not emit a `memory_write` tool call — tool-use through the chat loop needs a real LLM provider. The tool itself is covered directly; the xfail reason is documented in the test.

## How to run

**Local (PC / Local Engine):**
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run.py        # http://localhost:8000 — register the first account
```
**VPS (Docker):** `bash deploy/install.sh` (or `docker compose -f deploy/docker-compose.yml up -d`), or the systemd unit in `deploy/openexplee.service`. Data lives in `data/` (SQLite + attachments + secret key) — `deploy/backup.sh` / `deploy/restore.sh` handle it. Full steps: `docs/deployment.md`.

**Configuration:** copy `.env.example` → `.env`. Everything works with zero keys (mock brain + keyless search); add Ollama, a subscription CLI, or BYOK keys in Settings → Models to make agents smart; add your mailbox in Inbox → Accounts to make email live.

## Honest status: verified vs needs-your-environment

**Fully verified in this sandbox:** install from a fresh clone; auth + sessions; encrypted key storage; memory persistence/search/dedupe across restarts; crawler + website indexing against a local site (incl. robots + SSRF blocks); segment → mock search → scored leads pipeline; outreach outbox approval flow; email send/receive against real local SMTP + IMAP servers; AI draft → approve → send; agent task queue + background worker + scheduler; tools catalog API; frontend served and wired (syntax-checked, design-token grep-verified).

**Implemented but NOT live-verified (needs your accounts/servers):**
- Real LLM calls (OpenAI/Anthropic/OpenRouter/etc.) — no keys were available here; construction, priority resolution and error paths are code-verified only.
- Subscription CLI chat (`codex` was detected on this VM but `run_prompt` was not executed against a logged-in account).
- Live IMAP/SMTP against a real mailbox (Gmail/workspace/own server) — verified against local protocol servers instead, which is the strongest check possible without your credentials.
- Real search-provider APIs (Tavily/Exa/…) — clients are implemented per their public APIs; the pipeline is verified with the mock provider + keyless-lane code paths.
- Docker image build — the Dockerfile/compose were written and shell-checked (`bash -n`, backup.sh smoke-tested) but `docker build` was not run in this sandbox.
- gosom / theHarvester / JobSpy adapters — verified to report "not installed" cleanly; live runs need those tools installed.
- SMTP-probe email verification against real mail servers (offline here it degrades to pattern_only/unknown by design).

**Known limits (by design, documented in README):** no proprietary leads database (data comes from your own search/enrichment sources); LinkedIn automation is not built in (X-Ray public-search lane only — account-ban risk); after the first user, registration requires an authenticated admin (deliberate); the mock provider makes the unconfigured app demonstrable but not intelligent.

---

## Update 2026-11-26: per-project email + project research

**Per-project email accounts.** `email_accounts.project_id` (additive, idempotent migration in `init_db()` — verified on fresh DBs, pre-migration DBs, and double-run). Accounts can be bound to one project or stay global. `accounts.resolve_account_for_project(user_id, project_id)`: the project's bound account wins (default-flagged first), else the user's default/global account. Enforcement is in the send paths, not just the UI: `outreach.send_approved()` resolves the account per outbox item (outbox → sequence → segment → project) and passes it to the sender; items with no resolvable account stay `approved` and are reported, never sent from a wrong account. Email compose accepts `project_id` and resolves the same way. Inbox `GET /api/email/messages` and `/folders` accept `?project_id=` and only return that project's accounts' mail. UI: account form has a Project selector (+ edit flow), inbox has a project filter, project create/edit can pick the project's email account, Project Overview shows the bound account.

**Rich projects + automatic AI research.** Project create/edit now takes name, website URL, description, services, target audience, tone/brand notes, and free-text details. On create (when website/description/services are present) and via `POST /api/projects/{id}/research` ("Research now / Re-research"), a `project_research` background task (agent "scout", visible in Tasks/logs, never blocks the request): (a) crawls the website with the existing crawler (robots/SSRF rules intact) and indexes it, (b) runs the free search stack for the business (3 guarded queries), (c) synthesizes a Business Profile via the provider abstraction — summary, services, products, ICP, selling points, competitors, suggested goal, segment draft — with crawl/project fallbacks so the mock provider still yields a structured profile. Profile + source list (crawled pages + searches) are stored on the project and in business-scope memory (`project:{id}`); the segment draft is created through the existing Segments draft → Approve/Edit flow (deduped by name on re-research). Project Overview shows research status (pending/running/done/failed + error), the profile, sources, and a Re-research button with live polling. Status/errors persist on the project row (`research_status`, `research_error`, `research_profile`, `research_sources`, `researched_at`).

**Tests:** new `tests/test_project_email_research.py` — 9 tests (migration on fresh DB, bound-account selection in the outreach send path via monkeypatched sender, inbox project filter, create → research task enqueued → profile stored with mock provider + fixture website). Fresh-boot verified live (real uvicorn, new data dir): register → create project → research completed unaided in the background (status done, full profile incl. segment draft) → bound email account visible on the project.

**Honestly unverified:** no live SMTP/IMAP send was performed for the per-project path (selection verified via captured sender account); compose-path resolution is code-reviewed, not covered by a dedicated test; research with a real LLM's JSON shape is handled by the same tolerant parser as the agent runner but not exercised live.

## Update 2026-11-26: more FREE agentic AI providers

Researched and verified on 2026-11-26 (official docs/GitHub + live keyless smoke checks from this sandbox), then integrated into the existing provider system — engine priority stays user-adjustable and all new providers slot into it.

**7 new CLI bridges** (same subprocess pattern: binary detection, version probe, documented headless flags, timeout, safe mode) in `app/providers/cli_bridge.py`: Goose (`goose run --no-session -t`, Apache-2.0; free with local models), Kiro CLI (`kiro-cli chat --no-interactive`; Free plan = 50 credits/month, Builder ID/social login), Muse CLI (`copilot -p -s --allow-all-tools --no-ask-user`; works with Copilot Free), Qwen Code (`qwen -p`), Amazon Q (`q chat --no-interactive --trust-all-tools`; free 50 agentic requests/month, deprecated in favour of Kiro), Aider (`aider --message --yes-always …`), Continue (`cn -p --silent`). CLI order is now 12 bridges. **Honest notes:** Qwen Code's free OAuth tier was **discontinued 2026-04-15** — its free path is now local models (Ollama/vLLM) or a BYOK key, and the UI says so; Gemini CLI's free Google-login tier moved to **Antigravity CLI in June 2026** (already bridged). **Crush was excluded** — its headless mode could not be verified.

**8 new OpenAI-compatible API presets** in `app/providers/registry.py`, each with honest free-tier text + free-model suggestions in the UI: Cerebras, GitHub Models, Hugging Face Inference (router), NVIDIA NIM, Cloudflare Workers AI, Mistral/Codestral, SambaNova, Cohere (alongside the existing OpenRouter/Groq/etc.).

**Verification:** bridges exercised in tests with fake CLI binaries on PATH (`tests/test_providers_free.py`, 8 tests) exactly like the existing bridge tests; presets covered by config tests. Live keyless smoke checks from this sandbox on 2026-11-26: OpenRouter `GET /api/v1/models` → 200, GitHub Models catalog → 200, HF router `/v1/models` → 200, Cerebras `/v1/models` → 403 (key required — expected). **Needs your own free account to test live:** every CLI login flow and every preset's actual chat call (no keys exist in this sandbox). Tools Directory gained 16 entries (7 bridges, 8 presets, Doctor) — catalog now 62 entries (24 integrated / 4 installable / 34 reference).

## Update 2026-11-26: Diagnostics "Doctor" + safe auto-fix

New module `app/diagnostics/` + API `/api/diagnostics`, sidebar page **System → System Health** (`#/doctor`), and one small health indicator on the Dashboard (dot + "System health: OK / N issues", linking to the page; hidden if the fetch fails).

**17 checks** — each returns ok / warning / error + plain-language message + fix hint, every check wrapped in try/except with timeouts so the endpoint itself never crashes: database reachable + migrations current, data directory writable, encryption key configured + Fernet roundtrip, background worker alive, scheduler alive + last heartbeat, per-account email (cached SMTP/IMAP test results only — no surprise network calls; manual per-account Re-test button), providers (CLI binaries + versions, Ollama reachable, key saved — never shown), search lanes (configured vs keyless, credit budget state), external tools gosom/theHarvester/JobSpy (absent = warning "optional module off", never error), disk space, stuck/failed tasks, pending approvals, last backup age, FTS index health, default config present, stale locks, oversized logs. Overall banner: "All systems OK" or "N problems need attention" (errors first). `GET /api/diagnostics/summary` returns a redacted copyable text summary (no secrets, no keys).

**12 safe auto-fixes** — one-click per check + "Fix all" (runs all safe fixes, then re-runs diagnostics): create missing directories, run pending migrations, rebuild the FTS index, mark stuck tasks (>30 min) failed, requeue retryable failed tasks, restart worker/scheduler heartbeat, restore missing default config values, create the backup directory, clear stale locks/PID files, rotate oversized logs (rename, never delete content), re-test email, re-test providers. **"Auto-fix on startup" setting, default ON** — the safe list also runs in a background thread at boot. **Hard limits, enforced by design:** no fix ever touches credentials/secrets (a wrong SMTP password gets guidance, not a fix), no fix deletes user data (emails, memories, leads), no fix silently changes provider/account configuration; every fix is written to the audit log with before/after status.

**Tests:** `tests/test_diagnostics.py` — 12 tests (broken SMTP host, missing CLI binary, deleted directory, stuck task, dropped FTS index → fix endpoint → diagnostics go green; healthy config returns ok; diagnostics endpoint requires auth). Live boot smoke: startup auto-fix created the standard directories + restored defaults, all audit-logged. Caveat: `restart_worker` was exercised via the boot path but not invoked mid-test-suite (would race other tests' synchronous task runs); its code is defensive and the worker/scheduler checks verified ok against the real running server.

## Update 2026-11-26: complete documentation

Full `docs/` folder (simple English, written against the actual code — routers grepped, schema read, registries read): `index.md` (docs home), `architecture.md` (components, mermaid data-flow + GTM sequence diagrams, task queue, scheduler, provider/search abstractions), `modules.md` (module-by-module: core, agents, memory scopes/dedupe/summarization, email incl. per-project accounts + approval flow, crawler, search stack + credit accounting/caching, lead pipeline + email finder, outreach + heartbeat, inbox classification, project research, providers — all 12 CLI bridges + all 15 API presets + priority + mock fallback, diagnostics — all 17 checks + all 12 fixes, tools-directory data format), `database.md` (all 27 tables + FTS triggers + new columns), `api.md` (all 114 endpoints grouped by module), `setup.md` (local + VPS Docker/systemd + every environment variable), `user-guide.md` (non-technical walkthrough), `developer-guide.md` (structure, add a provider/tool/agent, run tests), `troubleshooting.md` (errors tied to Doctor checks), `deployment.md` (summary → setup.md). `.env.example` is now fully commented incl. previously missing vars. README links the docs index. Missing module docstrings were added where absent (docstring-only edits).

**Docs-completeness mapping:** every feature above maps to docs — core/auth/memory → modules.md + database.md; agents/task queue → modules.md + architecture.md; email + per-project accounts → modules.md + api.md + user-guide §3; rich projects + research → modules.md + user-guide §4–5; crawler/search/leads/outreach/inbox → modules.md; free providers → modules.md (bridges + presets tables); Doctor + auto-fix → modules.md + api.md + user-guide §9 + troubleshooting.md; tools directory → modules.md; setup/deploy/env → setup.md + .env.example; frontend (incl. Doctor page, project-filtered inbox) → architecture.md + user-guide.md.

## Test results after all updates (actual numbers)

Full suite (`.venv/bin/python -m pytest`): **55 passed, 1 xfailed** (was 26 passed at first build). The 1 xfail is pre-existing and documented (mock provider emits no tool calls in the agent chat loop test). Frontend grep-verified again after all UI changes: no purple/violet/indigo, no gradients. Fresh boot re-verified end-to-end with the new features (see the per-project update above; diagnostics on that fresh install returned 17 checks: 12 ok, 5 warnings — untested email account, mock provider, optional tools absent, low-disk sandbox, no backups yet — 0 errors).

## Update 2026-11-26: two-theme overhaul — "Geist" + "Editorial" (user's reference UIs)

The previous trust-blue design was rejected by the user, who supplied two reference UIs. Both are now implemented faithfully in the real app over the SAME DOM and the SAME working functionality (all 18 routes, every button still wired to its API). The old theme CSS is gone entirely.

**Architecture.** `frontend/styles.css` is now theme-agnostic: its `:root` holds only spacing + the pill radius, and every component reads semantic tokens (`--bg/--surface/--text/--accent/--chart-1..6/--sidebar-*/--font-*/--radius-*/--shadow-*/--backdrop`); all hardcoded hexes were replaced with tokens (status dots, backdrops, danger hovers, sidebar chrome). Token values live in two new files:

- **`frontend/theme-geist.css` — Theme "Geist"** (default), ported from `OpenExplee_UI_v2.html`: Geist + Geist Mono, zinc tokens (bg #FAFAFA, panel #FFFFFF, sunk #F4F4F5, line #E7E7EA, ink #18181B, muted #71717A), teal accent #0B8F7A / strong #087765 / soft #E4F5F1, warn #B45309, bad #B42318, ink-filled primary buttons, 12px panels, reference shadows — plus the reference's full **dark variant** under `@media (prefers-color-scheme: dark)` (bg #0C0C0E, accent #2FD3B0), applied automatically by the OS setting, exactly as the reference does.
- **`frontend/theme-editorial.css` — Theme "Editorial"**, ported from the `openexplee-code.zip` reference (`styles.css`): warm canvas #F7F6F2, paper #FFFEFA, ink #20201E, DM Sans + Instrument Serif display headings (40px serif page titles), pastel tint system (lavender accent #7668E8, coral #EF765C sidebar accent, mint/peach/blue/warm tints for status + charts), ink-filled pill nav, 15–18px radii, warm soft shadows, translucent blurred topbar.

**Switcher.** `frontend/js/theme.js`: a boot script in `index.html` sets `<html data-theme>` from `localStorage` (`oe_theme`) before first paint — no flash, default Geist. Switchers live in the **sidebar footer** and **Settings → Appearance**: two named options with canvas+accent swatches, `role="radiogroup"`/`role="radio"` with `aria-checked`, one delegated click handler (fully keyboard-operable as native buttons). Switching is instant (attribute flip only — chart colours are `var(--chart-N)` references and follow live). Persistence: localStorage immediately + fire-and-forget `PUT /api/settings/general {"data":{"theme":...}}`; on login `syncThemeFromServer()` applies the account's saved theme. No backend change was needed — the general-settings store already round-trips arbitrary keys (verified live).

**Route audit.** Every route renders from the same token-driven components, so all 18 routes (dashboard, chat, projects, segments, leads, outreach, inbox, email accounts, memory, websites, tools, tasks, agents, analytics, models, doctor, deployment, settings) are styled in both themes; body-text contrast ≥ 4.5:1 in both (Geist body #3F3F46 on #FAFAFA ≈ 9.7:1; Editorial #20201E on #F7F6F2 ≈ 14:1; muted text ≈ 4.9:1 / 4.6:1).

**Verification.** New `tests/test_themes.py` (11 tests): both theme files exist and define all 58 required tokens; reference values pinned (Geist zinc/teal + dark block, Editorial canvas/serif); grep-guard — no old-theme hex (#2563EB family, slate-900 family) anywhere in `frontend/`; shell wiring (boot script, both stylesheets, switcher markup); theme assets served (200); settings-API persistence round-trip. **Full suite: 66 passed, 1 xfailed** (baseline 55 + 11 new; the xfail is the same pre-existing mock-provider chat test). Fresh-boot verified on a clean data dir: home + both theme files + theme.js serve 200, served HTML carries `data-theme="geist"` + both switcher options, JS syntax-checked, and a live register → PUT theme=editorial → GET round-trip returned `editorial`. **Unverified:** pixel-level rendering in a real browser (no browser in this sandbox) and the Geist dark variant under an actual OS dark-mode toggle — both are pure CSS token swaps on the verified DOM, and the dark tokens are copied verbatim from the user's reference file.

## Update 2026-11-26: one-click setup scripts at repo root

Three new scripts at the repo ROOT — run one script, everything sets up, and the browser link is printed/opened:

- **`setup.bat`** (Windows, primary; double-click friendly) — finds Python 3.12+ (`py -3.12`/`-3.13`/`-3.14`/`-3`, then `python`, version-verified ≥3.12; if missing: clear message + python.org link + "tick Add Python to PATH" + pause). Creates `.venv` if missing, installs `requirements.txt` (skipped on re-runs while `requirements.txt` is byte-identical to the copy stored after the last successful install — `fc` compare), copies `.env.example` → `.env` if missing, starts `run.py` in the same window (`start /b`), polls `/api/system/health` (curl.exe, PowerShell fallback) for up to ~60s, opens the default browser at the big printed link, and waits — pressing any key stops the server (best-effort kill by listening port). If the health endpoint already answers, it says OpenExplee is already running and only opens the browser; if the port answers but is not OpenExplee, it errors with a hint instead of hijacking the port. Port is read from `$OPENEXPLEE_PORT` > `.env` > 8000. Every error path keeps the window open with a readable message + `pause`.
- **`setup.sh`** (Linux/macOS) — same flow in bash: python3.12+ detection, `.venv`, pip install skipped while the stored sha256 of `requirements.txt` matches, `.env` copy, server started with `nohup` (log: `data/setup-server.log`), health poll (60s), browser via `$BROWSER`/`xdg-open`/`open`/`gio` (best effort, never fatal), big link block, then foreground `wait` with a Ctrl+C trap that stops the server. Localhost health checks deliberately bypass proxies (`curl --noproxy '*'`, proxy-free urllib fallback) so a corporate/sandbox proxy can never answer for 127.0.0.1.
- **`setup.ps1`** (PowerShell alternative) — same flow: `Start-Process -PassThru` server with logs in `data/`, health poll, `Start-Process` browser open, Enter-to-stop with a targeted `Stop-Process` of the captured PID; header notes the `-ExecutionPolicy Bypass` invocation.

README Quickstart now leads with the one-click scripts (manual commands kept below), and `docs/setup.md` §1 documents them.

**Verification (actual runs in this sandbox).** `bash setup.sh` was run end-to-end in a CLEAN COPY of the repo (no `.venv`, no `.env`, no `data/`): Python 3.12.3 found → `.venv` created → all dependencies installed → server started → `/api/system/health` returned 200 → homepage `GET /` returned 200 → the `http://localhost:8000` link block printed (browser-open is a no-op headless and did not disturb the script). Two more runs proved the fast paths: with the server still up, a re-run exited 0 immediately via the already-running path; after killing the server, a re-run printed "Dependencies already installed — skipping (fast re-run)", restarted, and health returned 200 again. Testing caught and fixed two real bugs before shipping: a doubled `000000` status string from the curl fallback (false "port busy" positive) and a literal `-n` printed by the progress dots. Full pytest suite after the change: **66 passed, 1 xfailed** (unchanged baseline — the scripts are additive). **Honestly unverified:** `setup.bat`/`setup.ps1` were not executed on real Windows (no Windows in this sandbox); they mirror the tested `setup.sh` logic step-for-step and were syntax-reviewed line by line, but a first run on the user's PC is their real first execution.

## Update 2026-11-26: Connect Accounts rebuild + hard auth gate + Email section + toolchain setup

User-reported problems: the Connect section showed **no working connect
buttons**, the **dashboard was visible/scrollable below the login screen**,
and **Email** deserved its own section. All fixed in one pass; the UI uses
ONLY the two provided themes (Geist + Editorial) — cards/buttons/modals are
composed from the existing token/component system (`.card`, `.btn`, `.pill`,
`.modal`, `.grid grid-3`, `.segmented`, `.form-card`) and render in both.

**Root causes found.** The old Models page rendered CLI providers as
button-less list rows; `GET /api/settings/engine` and
`POST /api/settings/provider-keys/{id}/test` did not exist; the old key-save
sent the wrong payload shape so saves silently no-opped. The auth leak was
CSS: `#app{display:flex}` overrode the `hidden` attribute, so the shell
rendered under the auth screen.

**Connect Accounts (new route, replaces Models & Keys).** Provider catalog
(`app/providers/catalog.py`): 29 providers — 13 subscription CLIs (incl.
**new: Kilo Code**, `@kilocode/cli`, binary `kilo`), 13 API presets, Ollama,
llama.cpp, mock. Each entry: logo, type badge, honest cost class + basis,
ranked free models, connect kind, and full per-provider **Setup
Instructions** (what setup installed, exact steps, official links,
troubleshooting, the login signal used). Cards render 3-per-row
(3 → 2 → 1) with logo, status, active-model dropdown, and **Setup
Instructions** + **Connect** (+ Test) buttons. Connect by kind:

- **CLI** → `POST /api/connect/providers/{id}/connect` launches the tool's
  own OAuth login detached on the user's machine (log at
  `data/logs/connect-<id>.log`, no credentials logged); the UI polls status
  until it flips. Login detection is REAL per tool — auth files
  (`~/.codex/auth.json`, `~/.claude/.credentials.json`,
  `~/.local/share/opencode/auth.json`, `~/.local/share/kilo/auth.json`,
  `~/.gemini/oauth_creds.json`, Copilot hosts file, AWS SSO caches,
  config files) or a recorded real test call (Antigravity). Terminal-only
  logins (Amazon Q, Kiro) are stated honestly instead of fake-launched.
- **API key** → secure modal (password field), saved Fernet-encrypted via
  the existing store with the correct payload, then a real test call; the
  card shows Connected only after a recorded successful test — a saved key
  alone reads "Key saved — not tested".
- **Ollama/local** → detect + test.

**Free models + fallback.** On connect, the provider's best free model is
auto-selected (persisted in engine prefs; changeable per card). Default
fallback chain, user-reorderable in the UI and persisted: Antigravity →
Codex → Kilo → OpenCode → Claude → Gemini → Copilot → Qwen → Amazon Q →
Goose → Kiro → Aider → Continue → OpenRouter → Groq → GitHub Models →
Cerebras → Hugging Face → NVIDIA → Cloudflare → Mistral → SambaNova →
Cohere → DeepSeek → OpenAI → Anthropic → Ollama → mock (labelled last
resort). Runtime skips anything not installed / not logged in / untested —
proven by tests with fake binaries.

**Free Only filter.** Per-provider `cost: free | freemium | paid` with a
one-line basis on the card. Anchors as specified: Antigravity, OpenCode,
Kilo Code = **free** (shown); Codex = **paid** (hidden). Free: kilo,
opencode, antigravity, goose, aider, continue, ollama, llamacpp, mock.
Freemium (shown, badge "Freemium — free tier available"): gemini, copilot,
qwen, amazonq, kiro, openrouter, groq, cerebras, github, huggingface,
nvidia, cloudflare, mistral, sambanova, cohere. Paid (hidden): codex,
claude, openai, anthropic, deepseek. The filter is view-only ("Showing X
of Y") and never changes engine behavior.

**Brand logos.** 28 SVGs bundled in `frontend/assets/logos/` (+ MANIFEST.md
with per-logo source). 15 official files: 14 simple-icons CC0 glyphs
(claude, opencode, gemini, copilot, qwen, anthropic, openrouter, deepseek,
github, huggingface, nvidia, cloudflare, mistral, ollama) + Aider from its
official repo. 13 honest wordmark-text fallbacks where no official SVG is
obtainable (antigravity, codex, kilo, amazonq, kiro, goose, continue,
openai, groq, cerebras, sambanova, cohere, llamacpp) — no mark was invented
or redrawn. Note: OpenAI was removed from simple-icons, so the OpenAI and
Codex cards carry wordmarks, not the OpenAI glyph. Monochrome glyphs
inherit the theme text color on dark Geist via a token rule; coloured
marks keep brand colours.

**Hard auth gate.** Logged out = ONLY the auth screen: `#app[hidden]` now
wins over the flex layout, `showAuth()` clears the view, renders no shell,
and no API data loads pre-auth. A new public `GET /api/auth/status`
({has_users, registration_open, mode}) drives the screen: fresh install →
**Register only**; once a user exists → **Login only** (no register
link/toggle). Public registration stays closed afterwards (403), as
before. **Account settings** (Settings → Account): change-email (current
password required; 403 wrong password, 409 duplicate, 422 bad format) and
change-password (current password required, ≥8 chars; current session
kept, other sessions revoked via the new `revoke_other_sessions`).

**Email as a top-level section.** New sidebar item **Email** with four
tabs: **Accounts** (multi-account add form with display name, project
binding, set-as-default, and **Test connection before saving** via
`POST /api/email/accounts/test-config` verifying SMTP and IMAP separately;
per-account status incl. last sync / last error / last test; sync
enable/disable enforced server-side), **Inbox** (the existing workspace,
with account switcher incl. "All accounts" + project filter), **Compose &
Sent** (compose from a chosen account — the user's own mail sends, agent
mail stays approval-gated; Sent list per account), **Email Settings**
(per-account display name / signature / sync frequency / default / project
binding, each independent; global AI prefs — summaries, drafts,
classification — enforced server-side with 403 when off). Additive
migrations only; per-project send enforcement untouched; the old Settings
email duplication was removed (the dead login-email field went with it).

**setup.bat installs everything.** Python 3.12+, Node.js LTS, Git, the npm
CLIs (`@anthropic-ai/claude-code`, `@openai/codex`, `opencode-ai`,
`@google/gemini-cli`, `@kilocode/cli`, `@qwen-code/qwen-code`,
`@github/copilot`, `@continuedev/cli`), Goose via the official
`download_cli.ps1`, Aider via venv pip, Antigravity via the official
install script (`agy`) — each step best-effort and idempotent, with a
final Installed ✓ / Failed ✗ summary and a printed next-steps block.
Mirrored in setup.sh/.ps1; CRLF preserved; identical copy at
`~/workspace/your_files/setup.bat`.

**Tests.** Full suite: **94 passed, 1 xfailed** (baseline 66 + 28 new in
`tests/test_connect.py`, `tests/test_auth_gate.py`, `tests/test_email_page.py`):
catalog completeness + logo existence, cost anchors + Free-Only logic,
default chain order, skip-unconnected behavior, the fake-Kilo connect flow
flipping a card to Connected with auto-selected `kilo/kilo-auto/free`,
auth-gate states incl. a fresh-install subprocess run (register mode →
register → login mode → anonymous re-register 403), account email/password
changes, email CRUD + test-connection against a real local aiosmtpd,
independent per-account settings for two accounts, compose sending FROM
the selected account (envelope evidence), and setup-script content + CRLF
checks. Fresh-boot smoke over real HTTP: clean data dir → register mode,
gated shell, all assets + logos serve 200. Two older-test interactions
were found and fixed honestly: the diagnostics cleanup test deadlocked
once engine settings legitimately persisted (my tests now snapshot/restore
the engine row), and account-change tests now use dedicated users so the
shared session fixture is never revoked.

**Honestly unverified:** real OAuth logins (each CLI's browser flow) and
real Windows execution of the new setup.bat can only happen on the user's
PC; pixel-level rendering was verified via served markup/tokens and the
theme test-suite, not a real browser screenshot.

## Update 2026-11-28: full audit fix pass (P0/P1/P2 + Flow + UX)

The user's own end-to-end audit of the shipped build (run on his Windows PC:
88 passed / 6 failed / 1 xfailed — 4× Windows fake-CLI detection/launch,
1× diagnostics SQLite lock, 1× already-fixed-here) was worked item by item
in five parallel lanes (providers/connect, core infra, crawler, frontend,
setup+docs) plus a coordinator integration pass. **Full suite after the
pass: 109 passed, 1 xfailed, 0 failed** (baseline 94 + 15 net new tests).

### P0 — critical
- **P0-1 Install & Connect.** New `POST /api/connect/providers/{id}/install`
  runs the catalogued install (npm package / official script / manual) as a
  pollable background task (`provider_install`, driven via the task store);
  Aider installs into an isolated `.venv-aider` and the bridge resolves it
  from there first. New `POST /api/connect/providers/{id}/configure` for the
  terminal-mode CLIs (goose/aider/continue): writes the tool's real config
  (goose `config.yaml`, `~/.aider.conf.yml`, `~/.continue/config.yaml`) from
  an in-app modal choice — Ollama model or API key; keys go ONLY into the
  Fernet-encrypted store and are injected as env vars at launch, never
  written to tool configs or logs. UI: the disabled "Not installed" button
  is gone — auto-installable CLIs get **Install & Connect** (progress on the
  card, then Connect fires automatically), manual ones (Kiro, Amazon Q) get
  **Download & Connect** with the official link, terminal CLIs get
  **Configure & Connect**. Provider payloads now carry the install spec
  (`install_mode`/`installable`/`download_url`) so the UI hardcodes nothing.
- **P0-2 .env actually loads.** `python-dotenv` pinned in requirements.txt;
  `app/config.py` calls `load_dotenv(repo_root/.env, override=False)` before
  Settings — real environment variables still win (test-verified).
- **P0-3 Aider isolation + pinned requirements.** Setup scripts no longer
  pip-install `aider-chat` into the app `.venv` (it downgraded
  fastapi/pydantic/httpx/starlette); Aider is opt-in (`.venv-aider` via
  `--with-aider` or the in-app Install button). requirements.txt is now
  exact-pinned to the verified versions (fastapi 0.165.0, pydantic 2.14.4,
  httpx 0.28.1, starlette 1.10.0, …).
- **P0-4 Windows launch.** Connect launch closes the log-file handle in a
  `finally` after Popen; `.cmd`/`.bat` shims launch via `cmd.exe /c`
  (central `cli_bridge.build_argv`, also used by the `--version` probe and
  `run_prompt` — the qwen/kiro WinError 2 path); interactive OAuth uses
  `CREATE_NEW_CONSOLE | CREATE_NEW_PROCESS_GROUP`, no `DETACHED_PROCESS`.
- **P0-5 Labels.** codex → "Codex CLI", copilot → "GitHub Copilot CLI"
  (both files; copilot previously carried the duplicated "Muse CLI").
- **P0-6 llamacpp honesty.** Status now comes from a cached live probe of
  `{base}/models` (like Ollama): nothing running → `not_connected`, never
  "key saved — not tested" (verified live in the smoke test).

### P1 — performance, concurrency, stability
- **P1-7 Connect page speed.** `cli_bridge.status()` has a thread-safe 60s
  TTL cache (probe results cached; login state always re-read fresh so
  Connect polling can flip cards) + parallel `--version` probes
  (ThreadPoolExecutor ×4, 1.5s timeout). `/providers` and `/chain` share one
  cached snapshot; the frontend no longer calls `/refresh` on page visit —
  only the Refresh button does. Measured on a fresh boot: providers cold
  98ms, warm 12ms (was 5–15s of sequential subprocesses).
- **P1-8 SQLite.** WAL is set once in `init_db()`; connections now set
  `synchronous=NORMAL`, `temp_store=MEMORY`, `busy_timeout=30000`. New
  `db.write_tx()` (process write lock + `BEGIN IMMEDIATE`) applied to
  registration, settings writes, diagnostics fixes, and task claiming. The
  Windows `test_restore_defaults_fix` lock failure was root-caused to a
  self-deadlock (a write helper opening a second connection inside an open
  write block) — `fix_restore_defaults` now runs in one `write_tx()`; the
  test passes 5/5 in ~0.7s (was a 30s stall → OperationalError).
- **P1-9 Register race.** First-user COUNT(*) check + INSERT run inside one
  `write_tx()` (BEGIN IMMEDIATE) — concurrent first registrations can no
  longer both slip through.
- **P1-10 Scheduler status.** `/api/system/engine-status` reads the real
  APScheduler object's `running` flag.
- **P1-11 Graceful shutdown.** `@app.on_event` replaced by a FastAPI
  lifespan; shutdown stops the task worker and the scheduler — verified
  live: SIGTERM → "Agents task worker stopped", "Scheduler has been shut
  down", "Application shutdown complete".
- **P1-12 Fast health.** `/api/system/health` = DB `SELECT 1` + cached
  provider name only (new `registry.cached_provider_name()`); measured
  2–3ms warm, no subprocess or network probes.

### P2 — setup, UX, low-end
- **P2-13 Setup scripts.** Default flow is app-first (Python → venv →
  requirements → server → browser; no toolchain), targeting the app in
  ~2 minutes; Node/Git/all CLIs moved behind `--with-clis` / `-WithClis`.
  setup.bat is now clear English throughout (Roman Urdu removed), reads the
  port as env > `.env` > 8000 (previously hardcoded), and health-polls with
  `curl.exe` (PowerShell only as a one-shot fallback when curl.exe is
  absent). setup.ps1 gained the Python auto-install it lacked (winget
  `--scope user`, python.org fallback with PrependPath) and `--scope user`
  on every winget call. setup.bat remains CRLF; the standalone copy at
  `~/workspace/your_files/setup.bat` is byte-identical.
- **P2-14 Log rotation.** `fix_rotate_logs` no longer deletes the old `.1`
  (first free slot is used); a locked file (Windows WinError 32) falls back
  to copy+truncate, and if that fails the file is reported as skipped with
  the reason and the fix reports `ok=False` — no silent success. (The app
  itself has no file logging handler — it logs to stderr and the setup
  scripts redirect — so the copy+truncate fallback is the applicable half
  of the audit's RotatingFileHandler suggestion.)
- **P2-15 Startup contention.** Startup autofix is delayed ~4s after boot
  (daemon timer, inside the lifespan); `_oversized_logs` scans only
  `data_dir/*.log` + `data_dir/logs/*.log` (no recursive walk of
  attachments/cache).
- **P2-16 Fonts + onboarding.** Google Fonts load non-blocking (preload +
  rel-swap, `<noscript>` fallback, `display=swap`); font stacks in both
  themes gained full system fallbacks — token values untouched. Dashboard
  gains a dismissible **Quick Start** card ("1. Connect a free AI model →
  2. Create your first project") shown until a real provider is connected
  and a project exists; dismissal persisted in localStorage.
- **P2-17 Cleanups.** Argon2 lowered to 32MiB/time 3/parallelism 2 with a
  comment (old 64MiB hashes still verify — regression-tested);
  `get_user_from_token()` is a single JOIN query; auth.py's duplicated
  token extraction removed in favour of `app.security`'s helper.

### Flow — website pipeline
- **Flow-1 Websites merged + async.** `POST /api/websites`, `/{id}/reindex`
  and `POST /api/projects/from-website` now enqueue a `website_index` task
  and return `{website, task_id, status:"queued"}` immediately (handler
  registered natively in the runner). The standalone Websites page is gone;
  Project Detail Step 1 has a **Knowledge & Pages** tab (status, pages,
  re-index with progress, crawled pages, add-&-index). Websites gained an
  additive `project_id` column so a site added from a project stays linked
  to that project (ownership-validated).
- **Flow-2 SSRF redirects.** The crawler no longer follows redirects
  blindly: `follow_redirects=False` + manual hops, `check_url_allowed()`
  on every hop, max 5 — a redirect to 169.254.169.254 is blocked even with
  local-crawl allowance on (regression-tested).
- **Flow-3 SPA warning.** Indexing with <200 chars of extracted text sets
  `extraction_warning` on the website row, the index result, the crawl
  profile, and (via the research normaliser) the stored project research
  profile; the Knowledge & Pages tab shows it as an inline notice.
- **Flow-4 Stale memories.** Re-index deletes the site's old
  `scope='website'` memories, its stale business-profile memory, and its
  previous project_docs before writing fresh ones.
- **Flow-5 Ownership.** Website GET/reindex 404 for another user's site;
  project linking is owner-scoped, and an explicit `project_id` link is
  verified against the owner's projects.

### UX consolidation
- **UX-1 Project stepper.** Project Detail is organised as a 4-step
  stepper — Business & Website → Goal & Audience → Leads & Emails →
  Outreach & Mailbox — with Done/To-do state computed from real data; all
  existing sections live under the steps (nothing rebuilt, just organised).
- **UX-2 Sidebar.** 6 core items (Dashboard, Projects, Inbox / Email,
  Analytics, Connect AI, Settings) + a collapsible Advanced group with
  everything else; the mobile nav `.slice(0, 8)` truncation is removed
  (scrollable bar, all 16 items).
- **UX-3 In-context prompts.** Generate Outreach with no real provider →
  inline "Connect a Free AI Provider" prompt; Send with no bound mailbox →
  the Add/Bind Email modal opens in place; mock provider active → the
  dismissible Demo Mode banner with the exact wording from the audit.

### Verification (this pass)
- Full suite: **109 passed, 1 xfailed** (the xfail is the pre-existing
  mock-provider tool-call test). The 6 Windows failures from the audit are
  addressed at their code paths (PATHEXT/.cmd resolution + `cmd.exe /c`
  launches, the write_tx self-deadlock fix); the suite's fake-CLI fixtures
  now build platform-correct fakes (`.cmd` shims on win32) so the same
  tests exercise the Windows path — but they have not executed on a real
  Windows machine from here (see honest list).
- Fresh-boot smoke (clean data dir, real uvicorn): health 200 in 2–3ms;
  auth status register→login flip; Connect providers 98ms cold / 12ms
  warm for 29 providers; labels, llamacpp status, install fields all
  correct in the live payload; SIGTERM produced a clean lifespan shutdown.
- setup.sh default flow re-verified end-to-end in a clean copy (app up,
  health 200, no `.venv-aider` created, no aider in the app venv).
- UI rule held: all frontend changes compose the existing Geist/Editorial
  tokens and components; `grep -rin "purple|gradient" frontend/` = 0.

### Honestly unverified (needs the user's environment)
- Real Windows execution: setup.bat/.ps1, the `.cmd`-shim OAuth launches
  with `CREATE_NEW_CONSOLE`, and the six formerly-failing tests on a real
  Windows Python — code paths and fixtures are platform-correct, but only
  the user's PC can prove them.
- Real OAuth logins and real CLI installs (npm network installs run on the
  user's machine; the install task flow is test-covered with fakes).
- Pixel-level rendering of the stepper/sidebar/banner in a real browser.

## Update 2026-11-28: post-commit live user audit v2 (commit `67a539e` → this pass)

The user ran the shipped build **live on Windows 11** (real uvicorn + browser
journey at 1280×800; Windows pytest: **109 passed, 1 xfailed, 0 failed** —
all six former Windows failures confirmed fixed there) and filed a second
audit. All 9 checklist items (V2-P0-1…V2-P2-9) were fixed in three parallel
lanes (backend APIs / provider performance / frontend) plus a coordinator
integration pass. **Full suite after this pass: 156 passed, 1 xfailed,
0 failed** (baseline 109 + 47 new regression tests:
`tests/test_audit_v2_api.py` 21, `tests/test_audit_v2_perf.py` 5,
`tests/test_audit_v2_frontend.py` 21).

### P0 — endpoint/contract breakages
- **V2-P0-1 Goal 422.** Root cause: frontend sent `book_call`/`get_replies`/
  `get_signups`, backend `GOAL_TYPES` is `call/writing/signup/meeting/link`.
  Fixed on BOTH sides: `app/gtm/goal.py` gained `GOAL_ALIASES`
  (`book_call→call`, `get_replies→writing`, `get_signups→signup`) normalised
  inside `set_goal()` (unknown types still 422), and the frontend goal
  selector now sends the five canonical values (labels unchanged; default
  `book_call` → `call`).
- **V2-P0-2 Segments 404.** Added `GET /api/segments` (optional
  `project_id` filter) in `gtm_api.py`, returning the identical
  `{segments: [...]}` shape as the nested route (kept). `#/segments`,
  `#/leads` and Project Step 2 all work now.
- **V2-P0-3 Settings 404.** Added `GET /api/settings` and `PUT
  /api/settings` on the settings router, backed by the SAME general store
  as `/general` (no parallel store). The aggregate is
  `{settings: <flat general contents>}` — exactly what the page reads
  (`name`, `default_daily_limit`, `heartbeat_enabled`, `retention{...}`).
  Round-trip test cross-checks via `GET /api/settings/general`.
- **V2-P0-4 Chat path + project docs.** Frontend chat now uses the
  canonical `/api/chat/sessions` routes end-to-end (history, ensure-session
  POST, messages POST; segment proposals read from the persisted draft's
  `meta.segment_id` instead of a duplicate POST) — zero `agents/chat`
  references remain. `GET /api/projects/{id}/docs` implemented for real
  (`list_project_docs()` helper in `app/crawl/knowledge.py`; ownership →
  404 for another user's project).

### P1 — performance, layout, state
- **V2-P1-5 Connect cold load (~20.7s on Windows) + grid overflow.** The
  60s TTL cache from the last pass still let the FIRST cold snapshot spawn
  every `--version` probe synchronously. Now split: the plain GET path
  (`/providers`, `/chain`, Doctor) uses `cli_bridge.status_fast()` —
  installed = `shutil.which` only, login = fresh file checks, versions
  from a version cache (`""` until a probe lands), local-server probes
  capped at 300ms on this path. A **startup pre-warm** daemon thread
  (`registry.prewarm_provider_status()`, spawned in the lifespan, skipped
  under pytest) runs the full parallel probes once at boot so the first
  `#/models` visit is warm; the user-initiated Refresh endpoint remains
  the only full synchronous refresh. A regression test pins the contract:
  with fake CLIs whose `--version` sleeps 5s, both GETs answer <2s with
  **zero** `--version` subprocesses. Sandbox measurements (fresh boot,
  clean data dir): health ≈51ms first hit; providers 691ms immediate /
  **40ms after the pre-warm window**, 29 providers. CSS: `.grid-2/3/4`
  columns are `minmax(0,1fr)`, `.grid>*{min-width:0}`, `.prov-card`
  min-width/overflow guards — the 212px overflow at 1280px is closed in
  both themes (theme-agnostic stylesheet; tokens untouched). The page
  shows a subtle "checking…" pill during background refresh instead of
  blocking.
- **V2-P1-6 Doctor blank ~6s.** `ROUTES.doctor` renders
  `pageHead + skeletonCards(4)` immediately before awaiting
  `/api/diagnostics` (Dashboard pattern), and the diagnostics providers
  check now consumes the cached/fast status — no fresh probes.
- **V2-P1-7 Project stepper truthfulness.** Step 1 is Done **only** when
  `research_status === 'done'` AND pages were indexed (running/pending
  shows "In progress"); the goal label can no longer claim "Goal set
  (custom)" for an unsaved goal (404/empty payloads normalise to null →
  "Goal not set yet"); the active step persists per project in
  localStorage so `pollResearch()` re-renders no longer yank the user
  back to Step 1; Add & index clears its input and the site list is
  deduped by normalised URL; a **manual-description box** (textarea +
  Save via the existing project PUT) sits in Knowledge & Pages so the
  JS/SPA extraction warning has a real remedy; long URLs wrap via
  `.url-wrap{overflow-wrap:anywhere}`.
- **V2-P1-8 Delete project.** Danger-zone Delete button in the Edit
  project modal + a delete action on the project page head, both through
  one `deleteProjectFlow()` (existing confirm modal → `DELETE
  /api/projects/{id}` → clears the current-project pointer if needed →
  toast → back to `#/projects`). The projects-list cards are `<a>`
  elements, so no button was nested inside them (invalid HTML) — the
  modal/page-head placements cover the flow.

### P2 — boot order + polish
- **V2-P2-9.** `bootApp()` reads `/api/auth/status` FIRST and only probes
  `/api/auth/me` when a session is possible (status's
  `registration_open` ⇒ fresh install ⇒ no session; combined with a
  non-sensitive persisted login hint since the session cookie is
  httponly) — logged-out visits no longer log a 401. New/Edit Project
  modal: `.modal` is flex-column with `max-height: calc(100vh - 96px)`,
  the form scrolls in `.modal-scroll`, actions are a sticky footer
  (submit reachable at 1280×800); Name is marked `Name *` + `required`
  (the only backend-required field), everything else "(optional)".
  Sidebar: `.sidebar nav` gained `min-height: 0` — the flex bug that let
  an expanded Advanced group push core items off-screen; the nav now
  scrolls internally. Funnel duplication: the Dashboard keeps the funnel
  bars and drops the identical data table (Analytics keeps bars + table).

### Verification (this pass)
- Full suite (coordinator's own run): **156 passed, 1 xfailed** in 18.6s
  (xfail = the same pre-existing mock-provider tool-call test).
- Fresh-boot smoke (clean data dir, real uvicorn): register 200; health
  fast; `GET /api/connect/providers` 40ms warm with 29 providers;
  `GET /api/segments` 200; `GET /api/settings` 200.
- UI rule held: `grep -rin "purple|gradient" frontend/` = 0; no theme
  token values changed. `setup.bat` unchanged this pass (byte-identical
  to the standalone copy — no refresh needed).

### Honestly unverified (needs the user's environment)
- The real-Windows 20.7s cold `#/models` load can only be re-measured on
  the user's PC. What changed structurally: the synchronous GET path can
  no longer wait on any `.cmd`-shim `--version` probe (counter-test
  pinned), and a boot pre-warm fills the caches — but the 20.7s figure
  itself was a Windows number and only Windows can confirm its death.
- Pixel-level layout at exactly 1280×800 in a real browser (overflow fix
  is standards-based CSS on the verified DOM, asserted by source tests).

## Update 2026-11-28: Audit v3 — keyless parallel hunt, Smart Q&A, onboarding

Implemented by Lanes A (backend endpoints), B (search core), C (frontend),
plus a coordinator integration fix and Lane D (tests/docs/this report).

- **V3-P0-1 — flat outreach sequence create.** `POST /api/outreach/sequences`
  (was 405) creates a sequence from `{segment_id, name, steps, status}`;
  the frontend sequence builder posts there. Also landed:
  `GET /api/tasks/{id}/logs` → `{"logs": [...]}` (404 for a missing task)
  and `POST /api/tools/{id}/install` for installable tools.
- **V3-P0-2 — keyless parallel hunt.** `app/search/parallel_hunt.py`:
  6 engines (jobspy, maps, osint, web, linkedin, community) run in a
  `ThreadPoolExecutor` (max 5 workers, 20s per source), per-source status
  `done | empty | unavailable | timeout | error`, `PROGRESS {json}` task
  logs, dedupe by domain/LinkedIn/name, then enrich → email → score
  (provider JSON, deterministic BANT/MEDDIC rubric fallback). A
  zero-result hunt returns an honest message naming the sources and
  suggesting a free search API key — never invented leads.
  `POST /api/segments/{id}/hunt` runs it; legacy
  `POST /api/segments/{id}/search` delegates to it.
- **V3-P1-3 — email finder correctness.** `generate_candidates` skips
  malformed locals (no `.@domain`); blank first+last names route
  `find_email` to role mode (`find_role_emails`: contact/hello/info/
  support, `mode == "role"`); `verify_email_smtp` is capped by
  `budget_seconds=5.0` and returns `unknown` with a timeout note when
  the budget runs out mid-probe.
- **V3-P1-4 — crawler fallback.** `crawler.fetch_url_text` falls back to
  the Jina Reader when a direct fetch fails; enrichment uses it.
- **V3-P1-5 — runner + sequence prompt.** The agent runner handles
  `lead_hunt` tasks; `outreach.generate_sequence`'s prompt now includes
  the project goal and research profile.
- **V3-Feat-6 — Smart Q&A.** `GET /api/projects/{id}/smart-qa` returns 3
  questions built from the learned profile: target (plain-string
  options, custom allowed), goal (`{value,label}` options + link input),
  and engines (catalog options pre-selected by `tool_selector`, each
  with its reason). The project page renders it as the Step-2 Smart Q&A
  card.
- **V3-Feat-7 — SalesGPT inbox stages.** `inbox_gtm.STAGE_BY_CATEGORY`
  maps the 8 reply categories to stage labels (e.g. interested →
  "Evaluating — interested"); `stage_label` is present in
  `classify_message` output and in classified list rows.
- **V3-Arch-8 — deterministic engine selection + onboarding.**
  `app/search/tool_selector.py`: `engine_catalog()` (exactly the 6 ids)
  and `select_engines()` — priority local > ecommerce > enterprise >
  SaaS > default, 3–4 picks with a reason each. Onboarding endpoints
  `GET|POST /api/projects/{id}/onboarding` persist
  `onboarding_status`/`onboarding_answers` on the project row
  (statuses: completed/skipped; invalid → 422; persistence only — no
  goal/segment side effects). The frontend onboarding wizard
  (`maybeOpenOnboarding`) walks the 3 Smart Q&A questions one at a time
  with a "Question N of 3" indicator and a "Skip for now" action.
- **V3-Arch-9 — honest tools catalog.** `app/tools_catalog/data.json`
  now counts **26 integrated / 3 installable / 33 reference (62 total)**;
  jobspy and jina-reader are `integrated`. The frontend shows honest
  status pills + filter chips instead of fake install buttons.
- **V3-Arch-10 — frontend hunt/sequence/research UX.** Structured
  sequence builder (`.seq-step-row` rows with delay/subject/body inputs,
  max 5 steps) + "Generate Sequence with AI"; hunt panel with engine
  chips and PROGRESS polling; `pollResearch` now polls 45 × 3s and
  updates the research card in place.

### Measured facts (v3)

- **Requirements:** `requirements.txt` adds `ddgs==9.16.1` and
  `python-jobspy==1.5.0`. Verified: a scratch install of the two took
  **63s**; the full install + `pip check` are clean, with no downgrades.
- **Coordinator integration fix:** the backend Smart Q&A mixes option
  shapes (Q1 target options are plain strings; Q2/Q3 are
  `{value,label}` dicts), which broke frontend rendering. Lane C's
  `sqNormOpt()` in `frontend/app.js` normalises both shapes and is used
  by the Smart Q&A card and the onboarding wizard.
- **Tests:** Lane D added `tests/test_audit_v3.py` — **28 tests, all
  passing standalone** (hunt engines and SMTP fully faked; no live
  network). Full-suite numbers are recorded in the verification note
  below.
- **Known flaky test:** `tests/test_audit_v2_perf.py` has one perf test
  that is load-flaky — it passes standalone and can fail under full-suite
  load. It is a timing assertion, not a v3 regression; the final numbers
  below state both runs honestly.
- **Fresh-boot smoke (Lane D, real uvicorn, scratch data dir, port
  8791):** `GET /api/system/health` → `{"status":"ok","db_ok":true,
  "provider":"mock"}`; register 200; create project 200;
  `GET /api/projects/1/smart-qa` 200 with 3 questions (target/goal/
  engines) and Q3 pre-selecting the SaaS picks
  {jobspy, community, linkedin, osint}; frontend `/` served 200
  (5,888 bytes, title "OpenExplee — Agentic GTM Platform").
- `setup.bat`: byte-identical to the standalone copy in
  `~/workspace/your_files/` — no refresh needed.

### Verification (v3, Lane D final run)

- New file `tests/test_audit_v3.py`: **28 passed** standalone (10.8s).
- Full suite: **184 passed, 1 xfailed** in 20.7s (156 baseline + 28 new;
  the 1 xfail is the pre-existing mock-provider tool-call test). The
  load-flaky perf test in `tests/test_audit_v2_perf.py` **passed** in
  this full run, so no standalone re-run was needed this time.

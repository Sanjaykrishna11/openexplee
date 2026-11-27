# OpenExplee — Build Contract (ALL module agents MUST follow this)

Repo root: `~/workspace/openexplee/`. Python 3.12, venv at `.venv/`.
Stack: FastAPI + SQLite (WAL, stdlib sqlite3 — NO ORM) + APScheduler + httpx + Pydantic v2.
Frontend: vanilla JS SPA (no build step) served by FastAPI from `frontend/`.
License: MIT. Everything free/open-source; user API keys optional (BYOK).

## Directory ownership (do NOT write outside your lane's dirs)
- Lane 1 (core): `app/__init__.py`, `app/main.py`, `app/config.py`, `app/db.py`, `app/security.py`, `app/audit.py`, `app/providers/`, `app/api/auth.py`, `app/api/settings_api.py`, `app/api/system.py`, `run.py`, `pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`
- Lane 2 (agents+memory): `app/memory/`, `app/agents/`, `app/api/memory_api.py`, `app/api/agents_api.py`
- Lane 3 (email): `app/email/`, `app/api/email_api.py`, `tests/test_email_local.py`, `tests/fixtures/`
- Lane 4 (crawl/search/gtm): `app/crawl/`, `app/search/`, `app/gtm/`, `app/api/gtm_api.py`, `app/api/websites_api.py`
- Lane 5 (frontend): `frontend/` only
- Lane 6 (tools/deploy/tests/docs): `app/tools_catalog/`, `app/api/tools_api.py`, `deploy/`, `docs/`, `README.md`, `tests/` (except test_email_local.py), `scripts/`

## Core APIs other lanes rely on (Lane 1 implements, others import)
- `app.config.settings` — object with `.data_dir`, `.db_path`, `.secret_key`, `.host`, `.port` (env-driven, defaults sane).
- `app.db.get_conn()` — context manager yielding sqlite3.Connection (row_factory=Row, WAL, FK on). `app.db.init_db()` creates ALL tables (schema below) — idempotent.
- `app.security.hash_password(pw)`, `verify_password(pw, h)`, `encrypt_secret(s)->str`, `decrypt_secret(s)->str` (Fernet), `create_session(user_id)->token`, `get_current_user(request)` FastAPI dependency returning user row or raising 401.
- `app.audit.log(user_id, action, detail)` — writes audit_log row.
- `app.providers.registry.get_provider()` → provider object; `provider.chat(messages: list[dict], json_mode=False, model=None) -> str`; `provider.name`. Providers: mock (always available, deterministic; returns valid JSON in json_mode), openai_compat (base_url+api_key+model; used for OpenAI/OpenRouter/DeepSeek/Groq/Ollama/llama.cpp), anthropic, cli_bridge (subprocess CLIs). Priority: env `OPENEXPLEE_PROVIDER` override → enabled CLI subscription → local Ollama → BYOK keys in DB (settings table) → mock. NEVER crash if nothing configured: fall back to mock and say so in `provider.name` ("mock (fallback)").

## DB schema (Lane 1 creates ALL of these in init_db; other lanes just use them)
users(id, email UNIQUE, password_hash, name, created_at)
sessions(id, user_id FK, token_hash, created_at, expires_at)
app_settings(key PK, value)  -- JSON values; API keys stored encrypted under key 'provider_keys'
memories(id, scope, owner, agent, kind, title, content, source, dedupe_hash UNIQUE, created_at, updated_at, expires_at)
memories_fts USING fts5(title, content, content='memories', content_rowid='id') + triggers
contacts(id, name, email, company, role, notes, created_at, updated_at)
projects(id, user_id, name, website_url, domain, description, status, created_at, updated_at)
project_docs(id, project_id FK, title, content, source_url, created_at)
goals(id, project_id FK UNIQUE, goal_type, goal_text, link, surface, created_at, updated_at)
segments(id, project_id FK, name, pain, use_case, keywords, positive_criteria, negative_criteria, example_clients, decision_maker, target_geo, target_company_size, daily_limit_usd, target_lead_count, max_rounds, min_new_leads, status, created_at, updated_at)  -- list fields stored as JSON text
chat_sessions(id, project_id, segment_id, title, created_at)
chat_messages(id, session_id FK, role, content, meta, created_at)  -- meta JSON
leads(id, segment_id FK, kind['company'|'person'], name, domain, website, email, phone, title, company_name, location, source, score, score_reason, raw, status, created_at, updated_at)
websites(id, user_id, url, domain, status, pages_count, error, last_indexed_at, created_at)
crawl_pages(id, website_id FK, url, title, content, fetched_at)
email_accounts(id, user_id, label, email_address, smtp_host, smtp_port, smtp_encryption, imap_host, imap_port, imap_encryption, username, password_encrypted, is_default, created_at)
email_messages(id, account_id FK, folder, uid, message_id, thread_key, subject, from_addr, to_addrs, cc_addrs, date, body_text, body_html, snippet, is_read, is_starred, has_attachments, ai_summary, ai_category, created_at)
email_attachments(id, message_id FK, filename, content_type, size, storage_path)
email_drafts(id, account_id FK, to_addrs, cc_addrs, subject, body, in_reply_to, status['draft'|'pending_approval'|'approved'|'sent'], created_by['user'|'agent'], created_at, updated_at)
tasks(id, agent, kind, title, payload, status['queued'|'running'|'done'|'failed'|'cancelled'], result, error, priority, run_at, started_at, finished_at, created_at)  -- payload/result JSON text
task_logs(id, task_id FK, level, message, created_at)
agent_configs(id, name UNIQUE, role, instructions, tools, enabled, provider_pref, created_at, updated_at)  -- tools JSON list
audit_log(id, user_id, action, detail, created_at)
search_cache(id, query_hash UNIQUE, query, provider, results, created_at, expires_at)
search_usage(id, provider, month, count, PRIMARY KEY(provider, month))
outreach_sequences(id, segment_id FK, name, status, steps, created_at)  -- steps JSON list of {delay_days, subject, body_template}
outbox(id, lead_id FK, sequence_id FK, step_index, to_addr, subject, body, status['pending_approval'|'approved'|'sent'|'skipped'|'failed'], scheduled_at, sent_at, created_at)
approvals(id, kind, ref_id, status['pending'|'approved'|'rejected'], detail, created_at, decided_at)

## API conventions
- All API routes under `/api/...`, JSON. Auth via session cookie `oe_session` (httponly) OR `Authorization: Bearer <token>`.
- Every router module exposes `router = APIRouter(...)`. Lane 1's main.py imports routers from: app.api.auth, app.api.settings_api, app.api.system, app.api.memory_api, app.api.agents_api, app.api.email_api, app.api.gtm_api, app.api.websites_api, app.api.tools_api — wrapped in try/except ImportError so the app boots even if a lane is missing (log a warning).
- Errors: raise HTTPException with clear detail. Validate input with Pydantic models.
- Timestamps: ISO-8601 UTC strings via `datetime.now(timezone.utc).isoformat()`.

## Agent/task model
- Default agents (seeded in agent_configs): scout (lead research), writer (email/content drafting), sender (outreach sending — approval-gated), handler (inbox reply handling), analyst (scoring/analytics), gtm (segment building from chat).
- Task runner: background thread pool in-process; APScheduler for scheduled jobs (heartbeat every 15 min: priority replies > send approved > write drafts > prospect; segment retarget searches daily). Runner must be startable/stoppable from main.py lifespan; tests use it synchronously via `run_task_now(task_id)`.
- Tools available to agents (registry in app/agents/tools.py): web_search, fetch_page, memory_search, memory_write, crawl_website, find_email, draft_email, classify_reply, score_lead. Each tool = function returning JSON-able dict; permission flags on agent_configs.tools.

## Frontend contract (Lane 5)
- SPA in `frontend/index.html` + `styles.css` + `app.js` (may split into a few js files). Hash routing (#/dashboard etc.). Fetches `/api/...` with credentials. NO build step, NO external CDN dependencies except Google Fonts (with system-font fallback).
- Design: follow `~/workspace/openexplee-research/ui/design-system.md` EXACTLY (trust blue #2563EB, slate, Plus Jakarta Sans + Fira Code, radius ≤8px, NO purple, NO gradients) and `layout-spec.md` (240px dark sidebar slate-900, 3 groups, topbar 52-56px, content padding 24-32px).
- Sections (all wired to real APIs): Dashboard, Chat, Agents, Tasks, Projects, Goal, Segments, Leads, Outreach, Inbox (email workspace), Websites (knowledge), Memory, Tools, Models & Keys (settings incl. Connect Accounts/CLI status), Deployment, Monitoring (system), Settings. Login/register screen when unauthenticated.
- Every button must call a real endpoint. Empty states honest ("No leads yet — run a search").

## Testing contract (Lane 6 owns suite assembly; Lane 3 owns email tests)
- pytest, `tests/conftest.py` sets OPENEXPLEE_DATA_DIR to a tmp dir + provider=mock before importing app.
- Must cover: auth register/login/me, memory persistence+FTS retrieval+dedupe, crawler vs local fixture site (tests/fixtures/site served via local http server in test), email SMTP send via aiosmtpd + IMAP via pymap if viable else stubbed imaplib + eml parsing/threading, agent task run with mock provider, segment→search(mocked)→leads pipeline, API smoke (health, tools catalog).
- Tests must PASS in this sandbox with `.venv/bin/pytest`. No network access in tests (mock httpx / local servers only).

## Honesty rules
- Never fake functionality. Optional external adapters (gosom, theHarvester, JobSpy) must detect absence and return a clear "not installed" status.
- Mark live-verification limits in BUILD-REPORT contributions: each lane returns a short summary of what it built + what it actually ran/tested.

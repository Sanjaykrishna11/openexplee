# OpenExplee — API reference

Base: all routes are under `/api/...` and speak JSON. Derived directly
from the routers in `app/api/` — nothing here is aspirational.

**Auth:** every endpoint except `POST /api/auth/register`,
`POST /api/auth/login` and `GET /api/system/health` requires a session:
the httponly `oe_session` cookie set at login, or
`Authorization: Bearer <token>`. Missing/invalid → `401`.

**Errors:** FastAPI style — `{"detail": "..."}` with `404` for missing
objects, `422` for validation errors. Timestamps are ISO-8601 UTC.

## Auth — `app/api/auth.py` (prefix `/api/auth`)

| Method & path | Request | Response |
|---|---|---|
| `POST /api/auth/register` | `{email, password (≥8 chars), name?}` | `{user: {id, email, name, created_at}, token}` + sets cookie. First user registers openly; afterwards the caller must be signed in |
| `POST /api/auth/login` | `{email, password}` | `{user, token}` + sets cookie |
| `POST /api/auth/logout` | — | Deletes the session, clears the cookie |
| `GET /api/auth/me` | — | `{user: {id, email, name, created_at}}` |
| `GET /api/auth/status` | — (public) | `{has_users, registration_open, mode: "register" \| "login"}` — drives the hard auth gate: fresh install shows Register, afterwards Login only |
| `PUT /api/auth/account/email` | `{email, current_password}` | `{user}` — 403 wrong current password, 409 email taken, 422 bad format. Updates the login identity |
| `PUT /api/auth/account/password` | `{current_password, new_password (≥8)}` | `{user, revoked_sessions}` — 403 wrong current password; the current session is kept, all other sessions are revoked |

## Projects, goals, segments, leads, outreach — `app/api/gtm_api.py`

### Projects
| Method & path | Request → Response |
|---|---|
| `POST /api/projects` | `ProjectIn {name, website_url?, description?, status?, services?, target_audience?, tone_notes?, details?, email_account_id?}` → the project object. Binding `email_account_id` sets that account's `project_id`. If a website/description/services is present, a `project_research` task is auto-enqueued and its id returned as `research_task_id` |
| `POST /api/projects/{project_id}/research` | — → `{task_id, status: "queued"}` (re-runs research; 404 if no such project) |
| `POST /api/projects/from-website` | `{url, name?}` → project created from an indexed website |
| `GET /api/projects` | → `{projects: [...]}` (caller's projects) |
| `GET /api/projects/{project_id}` | → project object incl. research fields (`research_status`, `research_profile`, `research_sources`, `researched_at`, …) |
| `PUT /api/projects/{project_id}` | `ProjectIn` → updated project (`email_account_id` rebinds the mailbox) |
| `DELETE /api/projects/{project_id}` | → `{deleted: true}` |

### Goal
| Method & path | Request → Response |
|---|---|
| `GET /api/projects/{project_id}/goal` | → `{goal: {...} \| null}` |
| `PUT /api/projects/{project_id}/goal` | `GoalIn {goal_type: call\|writing\|signup\|meeting\|link, goal_text?, link?, surface?}` → the goal (upsert; bad type → 422). Legacy aliases are accepted and stored canonical: `book_call` → `call`, `get_replies` → `writing`, `get_signups` → `signup` |
| `GET /api/projects/{project_id}/docs` | → `{docs: [...]}` — the project's indexed documents (`project_docs`: title, content, source_url), newest first; 404 for another user's project |

### Segments
| Method & path | Request → Response |
|---|---|
| `POST /api/projects/{project_id}/segments` | `SegmentIn {name?, pain?, use_case?, keywords[], positive_criteria[], negative_criteria[], example_clients[], decision_maker?, target_geo?, target_company_size?, daily_limit_usd?, target_lead_count?, max_rounds?, min_new_leads?, status?}` → segment (starts `draft`) |
| `POST /api/projects/{project_id}/segments/from-chat` | `{messages: [{role, content}, ...]}` → segment draft built by the provider from the chat |
| `GET /api/projects/{project_id}/segments` | → `{segments: [...]}` |
| `GET /api/segments` | `?project_id=` (optional) → `{segments: [...]}` — flat alias of the nested route, same payload shape (used by the Segments and Leads pages) |
| `GET /api/segments/{segment_id}` | → segment |
| `PUT /api/segments/{segment_id}` | `SegmentIn` → updated segment |
| `POST /api/segments/{segment_id}/approve` | → segment with `status: "active"` (the approval step for manual, chat-built and research-drafted segments) |
| `DELETE /api/segments/{segment_id}` | → `{deleted: true}` |
| `POST /api/segments/{segment_id}/search` | — → hunt-loop result `{...counts...}`; runs search → enrich → dedupe → score and inserts leads |

### Chat (GTM)
| Method & path | Request → Response |
|---|---|
| `POST /api/chat/sessions` | `{project_id?, segment_id?, title?}` → session |
| `GET /api/chat/sessions` | `?project_id=` → `{sessions: [...]}` |
| `GET /api/chat/sessions/{session_id}/messages` | → `{messages: [...]}` |
| `POST /api/chat/sessions/{session_id}/messages` | `{content}` → the assistant message; if the reply is a segment proposal, a draft segment is stored and referenced in the message `meta` |

### Leads
| Method & path | Request → Response |
|---|---|
| `GET /api/leads` | `?segment_id=&project_id=` → `{leads: [...]}` |
| `GET /api/leads/export.csv` | `?segment_id=&project_id=` → CSV download (`text/csv`) |
| `POST /api/segments/{segment_id}/leads` | `LeadIn {kind?, name?, domain?, website?, email?, phone?, title?, company_name?, location?, source?, score?, score_reason?, status?}` → lead |
| `GET /api/leads/{lead_id}` | → lead (incl. parsed `raw`) |
| `PUT /api/leads/{lead_id}` | `LeadIn` → updated lead |
| `DELETE /api/leads/{lead_id}` | → `{deleted: true}` |

### Outreach
| Method & path | Request → Response |
|---|---|
| `GET /api/outreach/sequences` | `?segment_id=` → `{sequences: [...]}` (steps parsed from JSON) |
| `POST /api/segments/{segment_id}/sequences` | `SequenceIn {name, steps: [{delay_days, subject, body_template}], status?}` → sequence |
| `POST /api/segments/{segment_id}/sequences/generate` | — → provider-generated sequence for the segment |
| `GET /api/outreach/sequences/{sequence_id}` | → sequence |
| `PUT /api/outreach/sequences/{sequence_id}` | `SequenceIn` → updated sequence |
| `DELETE /api/outreach/sequences/{sequence_id}` | → `{deleted: true}` |
| `POST /api/outreach/sequences/{sequence_id}/build-outbox` | — → `{...}` creates `pending_approval` outbox rows for the segment's leads |
| `GET /api/outreach/outbox` | `?status=&sequence_id=` → `{outbox: [...]}` |
| `POST /api/outreach/outbox/{outbox_id}/approve` | → item with `status: "approved"` |
| `POST /api/outreach/outbox/{outbox_id}/reject` | → item with `status: "skipped"` |
| `POST /api/outreach/send-approved` | — → send report; sends due approved items via the resolved per-project account |
| `POST /api/outreach/heartbeat` | — → heartbeat report (replies → send approved → build drafts) |

### Inbox classification, analytics, search helpers
| Method & path | Request → Response |
|---|---|
| `GET /api/inbox/classified` | `?category=&limit=` → `{messages: [...]}` classified replies |
| `POST /api/inbox/classify/{message_id}` | — → classification `{category, stage, confidence, summary}` stored on the message |
| `POST /api/inbox/classify-pending` | — → `{classified: n}` for unclassified inbox mail |
| `GET /api/analytics` | `?project_id=` → `{funnel, per_segment, search_usage}` |
| `POST /api/search/query` | `{query, providers?, limit?}` → `{results: [{title, url, snippet, source_provider}]}` |
| `GET /api/search/status` | → per-provider `{configured, used, cap, note}` + cache info |
| `POST /api/search/find-email` | `{first?, last?, domain, verify?, names?}` → best candidate + confidence/status (Scout pattern) |
| `POST /api/search/enrich` | `{name_or_url}` (company name or URL) → enrichment object |
| `GET /api/adapters/status` | → `{gosom, theharvester, jobspy}` availability reports (never faked) |

## Email — `app/api/email_api.py` (prefix `/api/email`)

### Accounts
| Method & path | Request → Response |
|---|---|
| `POST /api/email/accounts` | `AccountCreate {email_address, smtp_host, smtp_port?=587, smtp_encryption?=ssl, imap_host, imap_port?=993, imap_encryption?=ssl, label?, username?, password, is_default?, project_id?}` → public account (password never returned). `project_id` binds the account to one project |
| `GET /api/email/accounts` | `?project_id=` → `{accounts: [...]}` (optionally only a project's bound accounts) |
| `PUT /api/email/accounts/{account_id}` | `AccountUpdate` (all fields optional; `password` only changed when supplied; `project_id` rebinds/unbinds) → public account |
| `DELETE /api/email/accounts/{account_id}` | → `{deleted: true}` |
| `POST /api/email/accounts/{account_id}/test` | optional `TestConfig` body to test unsaved settings → `{smtp: {ok, error}, imap: {ok, error}}` (reported separately); the result is recorded on the account (`last_test_ok`, `last_test_at`) |
| `POST /api/email/accounts/test-config` | full `TestConfig` (password required) → tests a not-yet-saved config, SMTP and IMAP separately (the Add Account form's "Test connection before saving") |
| `POST /api/email/accounts/{account_id}/sync` | `{folder?="INBOX", limit?=100, sync_sent?=false}` → sync report `{imported, ...}`; 400 when the account's sync is disabled. The outcome is recorded (`last_sync_at`, `last_error`) |
| `GET /api/email/prefs` | → `{prefs: {ai_summaries, ai_drafts, ai_classification}}` — global AI email preferences (stored in general settings) |
| `POST /api/email/drafts` | `{account_id, to, cc?, subject, body}` → creates a user draft in the local Drafts folder (agent drafts use the approval flow instead) |

Account records also carry per-account settings, each editable independently
via the same `PUT`: `display_name`, `signature`, `sync_enabled`,
`sync_interval_minutes`, `is_default`, `project_id`.

### Messages, folders, threads
| Method & path | Request → Response |
|---|---|
| `GET /api/email/folders` | `?account_id=&project_id=` → folder counts (project filter = only that project's accounts) |
| `GET /api/email/messages` | `?folder=&q=&starred=&thread=&account_id=&project_id=&page=1&page_size=50` → paged message list (bodies excluded) |
| `GET /api/email/messages/{message_id}` | → full message incl. bodies + attachments metadata |
| `POST /api/email/messages/{message_id}/move` | `{folder}` → updated message (local folder is source of truth; IMAP move is best-effort) |
| `POST /api/email/messages/{message_id}/star` | `{starred?=true}` → updated message |
| `GET /api/email/threads/{thread_key}` | → `{thread_key, messages: [...]}` |

### Compose & drafts (approval-first)
| Method & path | Request → Response |
|---|---|
| `POST /api/email/compose` | `ComposeRequest {account_id?, project_id?, to, cc?, subject?, body, body_html?, in_reply_to?, approved?=false}` → with `approved: true`: `{sent: true, message_id}`; otherwise `{sent: false, draft}`. Account resolution: explicit `account_id` → else `resolve_account_for_project(project_id)` → else the default account |
| `GET /api/email/drafts` | `?status=` → `{drafts: [...]}` |
| `POST /api/email/drafts/{draft_id}/approve` | → send result; **the only path that sends an AI/agent draft** |
| `POST /api/email/drafts/{draft_id}/reject` | → the rejected draft |

### AI assistant
| Method & path | Request → Response |
|---|---|
| `POST /api/email/messages/{message_id}/ai-summary` | → `{thread_key, summary}` (summary also stored + written to email memory) |
| `POST /api/email/messages/{message_id}/ai-reply` | `{tone?="professional"}` → `{draft}` — created as `pending_approval`, never sent directly |
| `POST /api/email/messages/{message_id}/ai-extract` | → `{message_id, action_items: [...]}` |

## Agents & tasks — `app/api/agents_api.py`

| Method & path | Request → Response |
|---|---|
| `GET /api/agents` | → `{agents: [...]}` (name, role, instructions, tools, enabled, provider_pref) |
| `PUT /api/agents/{name}` | `AgentUpdate {role?, instructions?, tools?, enabled?, provider_pref?}` → updated agent |
| `POST /api/agents/{name}/chat` | `ChatIn {message, session_id?, project_id?, segment_id?, title?, run_async?=false}` → sync: the agent's reply; with `run_async: true`: a queued task |
| `GET /api/tasks` | `?status=&agent=&kind=` → `{tasks: [...]}` |
| `POST /api/tasks` | `TaskIn {agent, kind, title, payload?, priority?=5, run_at?}` → created task (`queued`) |
| `GET /api/tasks/{task_id}` | → task incl. parsed payload/result and its logs |
| `POST /api/tasks/{task_id}/cancel` | → cancelled task |
| `POST /api/tasks/{task_id}/run` | → runs the task synchronously now (`run_task_now`) and returns the finished task |

## Memory & contacts — `app/api/memory_api.py`

| Method & path | Request → Response |
|---|---|
| `POST /api/memory` | `MemoryIn {scope, title, content, owner?, agent?, kind?="note", source?, expires_at?}` → created memory (deduped by hash) |
| `GET /api/memory` | `?scope=&owner=&q=&limit=` → `{memories: [...]}` (`q` = FTS search) |
| `GET /api/memory/stats` | → per-scope counts |
| `POST /api/memory/summarize` | `{scope, owner?}` → the stored scope summary |
| `GET /api/memory/{memory_id}` | → memory |
| `PUT /api/memory/{memory_id}` | `MemoryUpdate` (any field) → updated memory |
| `DELETE /api/memory/{memory_id}` | → `{deleted: true}` |
| `GET /api/contacts` | `?q=` → `{contacts: [...]}` |
| `POST /api/contacts` | `ContactIn {name?, email?, company?, role?, notes?}` → contact |
| `DELETE /api/contacts/{contact_id}` | → `{deleted: true}` |

## Settings & providers — `app/api/settings_api.py` (prefix `/api/settings`)

| Method & path | Request → Response |
|---|---|
| `GET /api/settings/provider-keys` | → `{providers: {name: {configured, key_masked, model, base_url}}}` for all known providers (openai, openrouter, deepseek, groq, anthropic, ollama, llamacpp, cerebras, github, huggingface, nvidia, cloudflare, mistral, sambanova, cohere). Raw keys are never returned |
| `PUT /api/settings/provider-keys` | `{keys: {name: {api_key?, model?, base_url?, clear?}}}` → same masked view. Keys are stored Fernet-encrypted; `clear: true` removes one |
| `GET /api/settings/providers` | → `{providers: [status...], priority, use_cli, active}` — status for CLI bridges, Ollama, every preset and Anthropic, incl. free-tier notes |
| `GET /api/settings/engine` | → `{engine, active}` (read-back of the engine prefs) |
| `PUT /api/settings/engine` | `EngineIn {use_cli?, priority?, provider?, models?}` → `{engine, active}` |
| `POST /api/settings/provider-keys/{name}/test` | → `{ok, provider, detail}` — one real test call for a key-based provider; the result is recorded and drives the card's Connected state |

## Connect Accounts — `app/api/connect_api.py` (prefix `/api/connect`)

Backed by the provider catalog (`app/providers/catalog.py`): every provider
carries a logo asset, an honest cost class (`free` / `freemium` / `paid` +
one-line basis), ranked free models, a connect kind, and full setup
instructions.

| Method & path | Request → Response |
|---|---|
| `GET /api/connect/providers` | → `{providers: [...]}` — catalog data merged with live status (installed / login signal / key + recorded test), active model, account hint. Served from the fast status path: installed = PATH lookup, login = file checks, versions/local-server probes come from caches that a startup pre-warm thread and background probes keep warm — this endpoint never waits on a `--version` subprocess |
| `GET /api/connect/providers/{id}` | → `{provider}` (404 unknown id) |
| `GET /api/connect/providers/{id}/status` | → `{provider}` — fresh live status for one card (the UI polls this after Connect) |
| `POST /api/connect/refresh` | → `{providers: [...]}` — re-detect everything |
| `POST /api/connect/providers/{id}/connect` | CLI: launches the tool's own login detached on this machine (log: `data/logs/connect-<id>.log`; credentials are never logged) → `{launched: true}`. 400 when not installed or when the tool's login is terminal-only. API kind → 400 pointing at the key flow; local → detect + test |
| `POST /api/connect/providers/{id}/test` | → runs one real test call and records it (same as the settings test endpoint, by catalog id) |
| `POST /api/connect/providers/{id}/model` | `{model}` → sets the provider's active model in the engine prefs |
| `GET /api/connect/chain` | → `{chain: [{entry, label, kind, usable, status, active}]}` — the live fallback chain with per-link state |
| `GET /api/settings/general` | → `{general: {retention_days: 90, ...}}` |
| `PUT /api/settings/general` | `{retention_days?, data?}` → `{general}` |
| `GET /api/settings` | → `{settings: {...}}` — the general-settings store contents as one flat object (`name`, `default_daily_limit`, `heartbeat_enabled`, `retention{...}`, …); this is the aggregate the Settings page loads |
| `PUT /api/settings` | flat settings body → `{settings: {...}}` — saves into the same general store as `/general` (no separate store) |

## Websites — `app/api/websites_api.py` (prefix `/api/websites`)

| Method & path | Request → Response |
|---|---|
| `POST /api/websites` | `{url}` → `{website, index}` — creates the row and indexes immediately (crawl → pages → profile → memories) |
| `GET /api/websites` | → `{websites: [...]}` |
| `GET /api/websites/{website_id}` | → `{website}` (status, pages_count, error, last_indexed_at) |
| `POST /api/websites/{website_id}/reindex` | → `{website, index}` |

## Tools Directory — `app/api/tools_api.py` (prefix `/api/tools`)

| Method & path | Request → Response |
|---|---|
| `GET /api/tools` | `?category=&status=&q=` (`status` matches `integration_status`) → `{tools: [...], count}` |
| `GET /api/tools/meta` | → `{total, categories: {name: n}, statuses: {status: n}, catalog_meta}` |
| `GET /api/tools/{tool_id}` | → one catalog entry, or 404 |

## Diagnostics (Doctor) — `app/api/diagnostics_api.py` (prefix `/api/diagnostics`)

| Method & path | Request → Response |
|---|---|
| `GET /api/diagnostics` | → `{overall: {status, errors, warnings}, checks: [...], generated_at}` |
| `POST /api/diagnostics/run` | → same payload, freshly run |
| `POST /api/diagnostics/fix/{fix_id}` | optional `{params: {...}}` (e.g. `{"account_id": 3}` for `retest_email`) → `{fix_result: {fix, ok, message, before, after}, diagnostics}`. Unknown fix → 404. Every run is audit-logged |
| `POST /api/diagnostics/fix-all` | — → `{fixes: [...], diagnostics}` — applies the safe fix of every non-ok check, each fix at most once |
| `POST /api/diagnostics/retest/email/{account_id}` | — → `{fix_result, diagnostics}` (404 when the account does not exist) |
| `GET /api/diagnostics/summary` | → `text/plain` redacted support summary (check lines + counts; never secrets) |
| `GET /api/diagnostics/settings` | → `{auto_fix_on_startup: bool}` |
| `PUT /api/diagnostics/settings` | `{auto_fix_on_startup: bool}` → updated settings (audit-logged) |

Check ids and fix ids are listed in full in
[modules.md](modules.md#diagnostics--the-doctor-appdiagnostics).

## System — `app/api/system.py` (prefix `/api/system`)

| Method & path | Auth | Response |
|---|---|---|
| `GET /api/system/health` | no | `{status: "ok"\|"degraded", db_ok, provider}` |
| `GET /api/system/stats` | yes | `{users, projects, leads, tasks, memories, emails}` counts |
| `GET /api/system/audit` | yes | `?limit=50` (max 500) → `{audit: [{id, user_id, action, detail, created_at}]}` newest first |
| `GET /api/system/engine-status` | yes | `{provider, priority, use_cli, cli: [...], ollama_reachable, scheduler: {...}}` |

## Frontend
`GET /` serves the SPA from `frontend/` (static files). FastAPI's own
interactive docs live at `/docs` — but treat the tables above as the
canonical list; they are generated from the routers, not from memory.

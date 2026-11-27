# OpenExplee — Database

One SQLite file: `<OPENEXPLEE_DATA_DIR>/openexplee.db` (default
`data/openexplee.db`), opened in WAL mode with foreign keys ON. There is
no ORM and no migration tool: `app/db.py:init_db()` creates every table
with `CREATE TABLE IF NOT EXISTS` at startup, then `_apply_migrations()`
idempotently adds newer columns to older databases (`PRAGMA table_info`
check → `ALTER TABLE ... ADD COLUMN`). Schema changes are therefore
always additive.

Conventions: timestamps are ISO-8601 UTC strings; list/object fields are
stored as JSON text and named below; `id` is an autoincrement integer
primary key unless noted.

## Relationships at a glance

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o{ projects : owns
    users ||--o{ email_accounts : owns
    users ||--o{ websites : adds
    projects ||--o| goals : has
    projects ||--o{ segments : has
    projects ||--o{ project_docs : has
    projects ||--o{ chat_sessions : has
    email_accounts }o--o| projects : "bound to (project_id)"
    email_accounts ||--o{ email_messages : holds
    email_accounts ||--o{ email_drafts : holds
    email_messages ||--o{ email_attachments : has
    segments ||--o{ leads : has
    segments ||--o{ outreach_sequences : has
    outreach_sequences ||--o{ outbox : builds
    leads ||--o{ outbox : receives
    websites ||--o{ crawl_pages : has
    chat_sessions ||--o{ chat_messages : has
    tasks ||--o{ task_logs : has
    memories ||--|| memories_fts : "indexed by (triggers)"
```

Deletes cascade where the schema says `ON DELETE CASCADE` (sessions,
project docs, goals, segments→leads/sequences, messages→attachments,
drafts, task logs). `email_accounts.project_id` uses `ON DELETE SET NULL`:
deleting a project unbinds its mailboxes instead of deleting them.

## Identity & settings

### `users`
App accounts. `id`, `email` (UNIQUE), `password_hash` (argon2), `name`,
`created_at`. The first registered user is created openly; later
registrations require a signed-in user.

### `sessions`
Login sessions. `id`, `user_id` → `users`, `token_hash` (SHA-256 of the
session token — the raw token is never stored), `created_at`,
`expires_at` (30-day TTL). Indexed on `token_hash`.

### `app_settings`
Key/value store, `key` is the primary key, `value` is JSON text. Known
keys: `provider_keys` (`{name: {api_key: <Fernet token>, model,
base_url}}`), `engine` (`{use_cli, priority, provider}`), `general`
(`{retention_days, ...}`), `doctor` (`{auto_fix_on_startup}`).

### `audit_log`
Append-only audit trail: `id`, `user_id`, `action`, `detail` (text/JSON),
`created_at`. Written by `app.audit.log()` — settings changes, Doctor
fixes, and more. Never raises on failure.

## Memory

### `memories`
The shared long-term memory. `id`, `scope` (one of `short`, `long`,
`agent`, `business`, `user_pref`, `website`, `email`, `contact`, `task`),
`owner`, `agent`, `kind`, `title`, `content`, `source`, `dedupe_hash`
(UNIQUE — sha256 of scope|owner|kind|normalized title+content),
`created_at`, `updated_at`, `expires_at` (nullable; expired rows are
pruned hourly).

### `memories_fts` (virtual table)
FTS5 index over `memories(title, content)` (`content='memories'`,
`content_rowid='id'`). Kept in sync by three triggers (`memories_ai`,
`memories_ad`, `memories_au`). The Doctor's `fts_index` check compares
its row count with `memories`; `rebuild_fts` repairs drift.

### `contacts`
People the user/agents know: `id`, `name`, `email`, `company`, `role`,
`notes`, `created_at`, `updated_at`.

## GTM: projects, goals, segments, leads

### `projects`
One row per business/product being promoted. `id`, `user_id` → `users`,
`name`, `website_url`, `domain`, `description`, `status`,
`created_at`, `updated_at`, plus the rich-profile and research columns
added by migration:

| Column | Purpose |
|---|---|
| `services` | Free text: services offered |
| `target_audience` | Free text: who the business sells to |
| `tone_notes` | Free text: brand voice / tone guidance for drafting |
| `details` | Free text: any other business details for agents/research |
| `research_status` | `pending` (default) \| `running` \| `done` \| `failed` |
| `research_error` | Error text when `research_status='failed'`, else NULL |
| `research_profile` | JSON: the synthesised business profile (shape in [modules.md](modules.md#researchpy--automatic-project-research-new)) |
| `research_sources` | JSON list of `{type, url}` sources used (crawl pages + search results, deduplicated) |
| `researched_at` | Timestamp of the last successful research run |

### `project_docs`
Documents attached to a project (e.g. extracted website profile):
`id`, `project_id` → `projects` (CASCADE), `title`, `content`,
`source_url`, `created_at`.

### `goals`
The conversion goal, **one per project** (`project_id` UNIQUE →
`projects`, CASCADE): `id`, `goal_type` (`call` | `writing` | `signup` |
`meeting` | `link`), `goal_text`, `link`, `surface`, `created_at`,
`updated_at`. Saving a goal upserts the project's row.

### `segments`
A target-audience segment of a project: `id`, `project_id` → `projects`
(CASCADE), `name`, `pain`, `use_case`, `keywords` (JSON list),
`positive_criteria` (JSON list), `negative_criteria` (JSON list),
`example_clients` (JSON list), `decision_maker`, `target_geo`,
`target_company_size`, `daily_limit_usd` (REAL), `target_lead_count`
(default 50), `max_rounds` (default 5), `min_new_leads` (default 5) —
the last three are the hunt-loop stop conditions — `status`
(`draft` → `active`), `created_at`, `updated_at`.

### `chat_sessions` / `chat_messages`
GTM chat. Sessions: `id`, `project_id`, `segment_id`, `title`,
`created_at`. Messages: `id`, `session_id` → `chat_sessions` (CASCADE),
`role`, `content`, `meta` (JSON — e.g. a segment proposal produced by a
reply), `created_at`.

### `leads`
Found companies/people: `id`, `segment_id` → `segments` (CASCADE),
`kind` (`company` | `person`), `name`, `domain`, `website`, `email`,
`phone`, `title`, `company_name`, `location`, `source`, `score` (REAL,
0–100), `score_reason` (the written rubric explanation), `raw` (JSON —
the enrichment payload), `status`, `created_at`, `updated_at`.

## Websites & crawling

### `websites`
Sites added for knowledge indexing: `id`, `user_id` → `users`, `url`,
`domain`, `status`, `pages_count`, `error`, `last_indexed_at`,
`created_at`.

### `crawl_pages`
Raw crawled pages: `id`, `website_id` → `websites` (CASCADE), `url`,
`title`, `content`, `fetched_at`.

## Email

### `email_accounts`
Connected mailboxes: `id`, `user_id` → `users`, `label`,
`email_address`, `smtp_host`, `smtp_port`, `smtp_encryption`
(`ssl|starttls|none`), `imap_host`, `imap_port`, `imap_encryption`,
`username`, `password_encrypted` (Fernet token — never returned by the
API), `is_default` (0/1), `created_at`, plus the migration column:

| Column | Purpose |
|---|---|
| `project_id` | → `projects`, `ON DELETE SET NULL`. `NULL` = global account usable by every project; set = this mailbox is bound to that one project and wins when sending for it (see `resolve_account_for_project` in [modules.md](modules.md#accountspy--accounts-incl-per-project-accounts)) |

### `email_messages`
Synced and sent mail: `id`, `account_id` → `email_accounts` (CASCADE),
`folder` (local label: `inbox`, `sent`, `archive`, `trash`, `spam`,
`drafts`), `uid` (IMAP UID within the folder), `message_id` (RFC822),
`thread_key` (computed thread id — References/In-Reply-To first, else
normalized subject + participants), `subject`, `from_addr`, `to_addrs`
(JSON list), `cc_addrs` (JSON list), `date`, `body_text`, `body_html`,
`snippet`, `is_read`, `is_starred`, `has_attachments`, `ai_summary`,
`ai_category`, `created_at`.

### `email_attachments`
`id`, `message_id` → `email_messages` (CASCADE), `filename`,
`content_type`, `size`, `storage_path` (file under
`<data_dir>/attachments/<message id>/`).

### `email_drafts`
Drafts and the approval queue: `id`, `account_id` → `email_accounts`
(CASCADE), `to_addrs`, `cc_addrs`, `subject`, `body`, `in_reply_to`,
`status` (`draft` | `pending_approval` | `approved` | `sent`),
`created_by` (`user` | `agent`), `created_at`, `updated_at`. Agent/AI
drafts are always created as `pending_approval`; only approval sends.

## Agents & tasks

### `tasks`
The background queue: `id`, `agent`, `kind` (`chat`, `segment_build`,
`score_leads`, `draft_outreach`, `handle_inbox`, `prospect`,
`project_research`, …), `title`, `payload` (JSON), `status`
(`queued` | `running` | `done` | `failed` | `cancelled`), `result`
(JSON), `error`, `priority`, `run_at`, `started_at`, `finished_at`,
`created_at`.

### `task_logs`
Per-task log lines: `id`, `task_id` → `tasks` (CASCADE), `level`,
`message`, `created_at`. Shown in the Tasks UI; old logs are cleaned by
the heartbeat job.

### `agent_configs`
Agent definitions: `id`, `name` (UNIQUE — `scout`, `writer`, `sender`,
`handler`, `analyst`, `gtm`), `role`, `instructions`, `tools` (JSON
list of permitted tool names), `enabled` (0/1), `provider_pref`,
`created_at`, `updated_at`. Seeded at startup; editable via the API.

## Search

### `search_cache`
24-hour result cache: `id`, `query_hash` (UNIQUE), `query`, `provider`,
`results` (JSON), `created_at`, `expires_at`.

### `search_usage`
Monthly credit accounting: `provider`, `month` (`YYYY-MM`), `count`;
primary key `(provider, month)`. Compared against the router's soft caps
(Tavily 1000, Linkup 4000, Exa 2500, LangSearch 100000, Serper 2500).

## Outreach & approvals

### `outreach_sequences`
Email sequences per segment: `id`, `segment_id` → `segments` (CASCADE),
`name`, `status`, `steps` (JSON list of `{delay_days, subject,
body_template}`), `created_at`.

### `outbox`
One row per lead/step send: `id`, `lead_id` → `leads` (CASCADE),
`sequence_id` → `outreach_sequences` (CASCADE), `step_index`, `to_addr`,
`subject`, `body`, `status` (`pending_approval` | `approved` | `sent` |
`skipped` | `failed`), `scheduled_at`, `sent_at`, `created_at`. Nothing
leaves `pending_approval` without a human approving it.

### `approvals`
Generic approval records: `id`, `kind`, `ref_id`, `status` (`pending` |
`approved` | `rejected`), `detail`, `created_at`, `decided_at`.

## Table count

27 base tables created by `init_db()` (26 regular + the `memories_fts`
virtual table), plus 3 FTS sync triggers and 1 index
(`idx_sessions_token_hash`). Later columns arrive only through the
additive `_MIGRATIONS` map in `app/db.py` — currently `email_accounts.
project_id` and the nine `projects` columns listed above; the Doctor's
`database` check verifies exactly those columns exist.

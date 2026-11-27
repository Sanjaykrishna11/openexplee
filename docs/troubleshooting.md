# OpenExplee — Troubleshooting

**First stop for almost everything below: the Doctor page.** It runs 17
checks and offers one-click safe fixes for the mechanical problems
(missing folders, stale index, stuck tasks, dead worker). The sections
here explain what the Doctor found and what it cannot fix for you.

## Doctor checks → what they mean → what to do

| Check | Typical cause | Fix |
|---|---|---|
| `database` = error | DB file missing/corrupt, or migration columns absent (old DB) | Doctor fix **run_migrations**; if the file itself is corrupt, restore from `deploy/backup.sh` output |
| `data_dir` = warning/error | Folder or subfolders missing; or the folder is not writable by the user running the app | Doctor fix **create_dirs** for missing folders. Not writable has no auto-fix: fix OS permissions / `OPENEXPLEE_DATA_DIR` |
| `encryption` = error | `OPENEXPLEE_SECRET_KEY` unset-and-unpersistable, or changed since keys were stored (decrypt roundtrip fails) | No auto-fix, ever. Set the original key in `.env`, or accept re-entering all API keys and mailbox passwords |
| `worker` = error | Background task thread died (or never started) | Doctor fix **restart_worker**; if it keeps dying, check the app log for the exception at startup |
| `scheduler` = warning/error | APScheduler not running → heartbeat/prune/daily jobs silently not happening | Doctor fix **restart_worker** (restarts both) |
| `email_accounts` = warning | No account connected yet, accounts never tested, or a stored test failed | Connect/test in **Email → Accounts**; per-account **re-test** on the Doctor page (`retest_email`) |
| `providers` = warning | Only the mock fallback is active, or the engine points at a CLI that is not installed | Connect something real in **Connect Accounts** (see Provider issues below). **retest_providers** refreshes the status |
| `search` = warning | No lane configured, or lanes hit their monthly soft caps | Add a free key (LangSearch/Tavily) in Settings, set `SEARXNG_URL`, or wait for the 1st of the month |
| `external_tools` = warning | Optional adapters (gosom/theHarvester/JobSpy) not installed | Expected unless you installed them — they are optional |
| `disk_space` = warning/error | Disk filling up (attachments + backups grow) | Free space or move `OPENEXPLEE_DATA_DIR` to a bigger disk. No auto-fix deletes your data |
| `tasks_health` = warning | Tasks stuck in `running` > 30 min (app was killed mid-task), or retryable failures piled up | Doctor fixes **fix_stuck_tasks** (marks them failed) and **requeue_failed** (retryable kinds only) |
| `approvals` = warning | Drafts/outbox items waiting too long in `pending_approval` | Review them in **Email → Inbox (Drafts)** / **Outreach → Outbox** — a human decision, no auto-fix by design |
| `backups` = warning | No `backups/` folder, or the newest backup is old | Doctor fix **create_backup_dir**, then actually run `deploy/backup.sh` |
| `fts_index` = warning | Memory full-text index drifted from the `memories` table | Doctor fix **rebuild_fts** |
| `default_config` = warning | Default settings keys missing | Doctor fix **restore_defaults** (fills missing keys only) |
| `stale_locks` = warning | Leftover `*.lock`/`*.pid` files in the data dir after a crash | Doctor fix **clear_stale_locks** (deletes only those files) |
| `logs_size` = warning | A log file passed 10 MB | Doctor fix **rotate_logs** (renames to `<name>.1`, keeps content) |

A fix "ran" but the check is still red: read the fix's `message` and the
check's new `detail` — and remember every fix is in the audit trail
(**Monitoring** page, or `GET /api/system/audit`) if you need to show
someone exactly what happened.

## Port 8000 already in use

Something else owns the port. Either stop it, or run OpenExplee elsewhere:

```bash
OPENEXPLEE_PORT=8010 .venv/bin/python run.py
```

On Linux, find the owner with `ss -ltnp | grep 8000`. In Docker, change
the left side of the port mapping in `deploy/docker-compose.yml`
(`"8010:8000"`).

## Provider issues

### Everything answers like a demo — "mock (fallback)"
Nothing real is configured. This is by design, not a crash. Connect one
of: a logged-in local CLI, Ollama, or any API key saved via **Connect Accounts**.
Check what is active at `GET /api/settings/providers` (the `active`
field) or on the Monitoring page.

### A saved API key "does not work"
- Wrong provider box (e.g. an OpenRouter key pasted under OpenAI).
- Cloudflare preset: the base URL still contains `{account_id}` — replace
  it with your real Cloudflare account ID in the key's base-URL field.
- GitHub Models: the "key" must be a GitHub personal access token.
- The key was stored under a different `OPENEXPLEE_SECRET_KEY` (see the
  `encryption` check above) — re-enter it after fixing the secret key.
- Free-tier reality checks: Cerebras/GitHub Models/Hugging Face/NVIDIA/
  Mistral/SambaNova/Cohere free tiers are rate-limited; a `429` from the
  provider means "slow down", not "broken".

### Subscription CLI not detected (Connect Accounts)
- The CLI must be installed **and on PATH** for the user running
  OpenExplee: check with `which claude` / `which codex` / `which qwen` /
  `which kiro-cli` / `which cn` etc. Note the binary names: Kiro is
  `kiro-cli`, Amazon Q is `q`, Continue is `cn`, Goose is `goose`.
- Under systemd, PATH is minimal — install the CLI system-wide or set the
  full path in the unit.
- The CLI must be **logged in** on that machine; run it once
  interactively and complete its sign-in, then restart OpenExplee.
- A CLI call that hangs is killed after 300 s by the bridge; the task
  fails with that error rather than hanging the worker forever.
- Detection status is shown honestly on the **Connect Accounts** page
  (each card names the exact signal it checks — an auth file, a status
  command, or a recorded test call) and `GET /api/system/engine-status`.
  The card's **Setup Instructions** page lists the signal and the login
  command for that tool.

### Honest free-tier changes (not bugs)
- **Qwen Code:** the free Qwen OAuth tier was **discontinued on
  2026-04-15**. The `qwen` bridge still works with local models
  (Ollama/vLLM) or a BYOK key; "not logged in / no free tier" errors from
  the CLI itself are expected.
- **Gemini CLI:** the free Google-login tier for individuals **moved to
  Antigravity CLI in June 2026**. Use the `antigravity` bridge for the
  free path (weekly quota); `gemini` still works with a Gemini API key
  or a Code Assist licence.
- **Amazon Q CLI** is deprecated by AWS in favour of Kiro CLI — prefer
  the `kiro` bridge for new setups.

### Ollama not reachable
- Check it is running: `curl http://localhost:11434/api/tags`
- Start it with `ollama serve`, and pull a model: `ollama pull llama3.1`
- If OpenExplee runs in Docker but Ollama runs on the host, the
  container's `localhost` is not the host — point the provider base URL
  at `http://host.docker.internal:11434` (or run Ollama in the same
  compose network).
- Until Ollama answers, the app falls back to the mock provider and the
  UI labels it as such — nothing is broken, output is just deterministic
  demo text. The reachability probe is cached for 60 s, so give it a
  minute (or save engine settings to clear the cache) after starting
  Ollama.

## Email auth failures

- **Use an app password**, not your normal mailbox password (Gmail and
  Microsoft 365 both require this with 2FA on).
- Double-check host/port/encryption triples: SMTP usually 587 + STARTTLS
  or 465 + SSL; IMAP usually 993 + SSL. The encryption setting must match
  the port: `ssl`, `starttls` and `none` are different things.
- "Authentication failed" with correct credentials usually means the
  provider blocks "less secure" sign-ins — enable IMAP access in the
  mailbox settings and regenerate the app password.
- Use **Email → Accounts → Test** first: it reports SMTP
  and IMAP **separately**, so you can see which side is failing before
  changing anything else. The Doctor's `retest_email` does the same test.
- Sending goes to the wrong mailbox? Check the account binding: a
  per-project account wins for its project; otherwise the default
  account is used (`resolve_account_for_project`). An account marked
  default *and* bound to a project is that project's sender first.
- Sync imports 0 new messages on the second run — that is correct
  (UIDs are tracked), not a failure. A sync that imports duplicates
  usually means the DB was restored from a backup taken before the first
  sync.

## Research failures

A project's `research_status` tells the story (project page / Tasks):

- `failed` with `research_error` set: read the error. Common causes:
  the project has no website and almost no details (nothing to research
  — add description/services and re-run); the website blocks crawlers or
  is unreachable; the site is on a private/local address and the SSRF
  guard blocked it (expected on a public server; for a local test site
  only, `OPENEXPLEE_ALLOW_LOCAL_CRAWL=1` relaxes it — never on a public
  VPS).
- Profile looks thin but status is `done`: a crawl or search step failed
  and research **degraded gracefully by design** (crawl-only or
  details-only profile). Check the listed `research_sources`: if only
  the project's own fields were used, fix the website/search problem and
  press **Re-run research**.
- No segment draft was created: the synthesised profile had no usable
  segment (no name/pain), or an identical draft already exists. Edit the
  existing draft under **Segments** instead.
- Research task stuck in `running`: the Doctor's `tasks_health` check +
  **fix_stuck_tasks** / **requeue_failed** handle it (`project_research`
  is a retryable kind).
- With the mock provider, research "works" but the profile is generic —
  connect a real AI account and re-run for a real synthesis.

## Search providers unconfigured → keyless fallback

This is expected behaviour, not an error. With no search API keys saved,
the router falls back in order: configured providers → SearXNG (if
`SEARXNG_URL` is set) → **keyless DuckDuckGo** (needs the optional `ddgs`
package) → mock results when `OPENEXPLEE_SEARCH_MOCK=1`. Keyless
DuckDuckGo is rate-limited and can return empty pages under load; add a
free key (LangSearch is fully free, Tavily gives 1,000 credits/month)
under **Settings** for reliable volume. Check
`GET /api/search/status` (or the Monitoring page) to see which providers
are configured and their monthly usage vs caps. A provider at its cap is
skipped until the month rolls over — the status endpoint shows the
counts.

## Crawler blocked / website will not index

- "URL not allowed" from the SSRF guard: the host resolves to a private,
  loopback, link-local or reserved IP. Link-local (cloud metadata) is
  blocked unconditionally. Private/loopback can be allowed for local dev
  with `OPENEXPLEE_ALLOW_LOCAL_CRAWL=1` — never in production.
- Zero pages but no error: robots.txt disallows the paths, or the site
  is a JavaScript-only SPA whose HTML carries no text (the crawler reads
  server-rendered HTML; it does not run a browser).
- Pages over 2 MB are skipped by design.

## Database is locked

SQLite runs in **WAL mode**, which allows concurrent readers plus one
writer, so brief locks clear themselves. Persistent "database is locked"
errors usually mean:

- Two OpenExplee processes are running against the same data dir (e.g. a
  leftover `python run.py` plus the systemd service). Stop one.
- The data dir is on a network filesystem (NFS/SMB) — WAL does not work
  reliably there. Move `OPENEXPLEE_DATA_DIR` to local disk.
- A backup was taken by copying the live `.db` file alone. Use
  `deploy/backup.sh` (it archives the whole data dir, including the
  `-wal` file) instead.

## Login / session problems

- Forgotten password: there is no self-serve reset (single-operator
  design). While any admin session exists, create a fresh account from
  inside; otherwise stop the app and ask whoever administers the server
  to reset the hash in the DB.
- Repeatedly logged out: sessions last 30 days; being logged out sooner
  usually means the browser blocks the `oe_session` cookie (e.g. plain
  HTTP on a public domain through a proxy that strips cookies) — serve
  the app over HTTPS via the reverse proxy.
- "Registration closed": after the first user, registering requires
  being signed in. Sign in first, then create additional accounts.

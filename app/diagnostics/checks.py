"""Doctor checks: read-only health probes for OpenExplee.

Every check returns a plain dict:
    {id, category, status: "ok"|"warning"|"error", message, fix_hint,
     fix: <fix_id or None>, detail: {...}}

run_all_checks() wraps EVERY check in try/except — a crashing check becomes
an "error" entry for that check, never an exception out. Checks never modify
anything except the data_dir writability probe (a temp file it deletes).
"""
from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..config import settings as global_settings
from ..db import get_conn, write_tx

SUBDIRS = ["attachments", "cache", "logs"]
STUCK_TASK_MINUTES = 30
DOCTOR_STUCK_ERROR = "marked failed by Doctor (stuck)"
RETRYABLE_KINDS = {"project_research", "prospect", "segment_build", "handle_inbox"}

# Columns other lanes' migrations are expected to have added.
EXPECTED_COLUMNS: dict[str, list[str]] = {
    "email_accounts": ["project_id"],
    "projects": ["services", "target_audience", "tone_notes", "details",
                 "research_status", "research_error", "research_profile",
                 "research_sources", "researched_at"],
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _result(check_id, category, status, message, fix_hint="", fix=None,
            detail=None) -> dict:
    return {
        "id": check_id,
        "category": category,
        "status": status,
        "message": message,
        "fix_hint": fix_hint,
        "fix": fix,
        "detail": detail or {},
    }


# ------------------------------------------------------------ settings store
def get_setting(key: str, default=None):
    try:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
        if row is None or row["value"] is None:
            return default
        try:
            return json.loads(row["value"])
        except (ValueError, TypeError):
            return default
    except Exception:
        return default


def put_setting(key: str, value) -> None:
    # Serialized BEGIN IMMEDIATE write (see app.db.write_tx): settings
    # writes come from many callers and must not stall on SQLite's writer
    # lock. Callers must NOT invoke this while holding another connection's
    # open write transaction — that self-deadlocks ("database is locked").
    with write_tx() as conn:
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value, default=str)),
        )


def doctor_settings() -> dict:
    raw = get_setting("doctor", {}) or {}
    if not isinstance(raw, dict):
        raw = {}
    return {"auto_fix_on_startup": bool(raw.get("auto_fix_on_startup", True))}


def missing_columns(conn) -> list[str]:
    """'table.column' entries from EXPECTED_COLUMNS that are absent."""
    missing: list[str] = []
    for table, cols in EXPECTED_COLUMNS.items():
        try:
            have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        except Exception:
            have = set()
        for col in cols:
            if col not in have:
                missing.append(f"{table}.{col}")
    return missing


def _data_dir(settings_obj=None) -> Path:
    s = settings_obj or global_settings
    return Path(s.data_dir)


# ------------------------------------------------------------------- checks
def check_database(user_id=None, settings_obj=None) -> dict:
    with get_conn() as conn:
        conn.execute("SELECT 1").fetchone()
        missing = missing_columns(conn)
    if missing:
        return _result(
            "database", "database", "error",
            "The database is missing columns from the latest update: "
            + ", ".join(missing) + ".",
            fix_hint="Run the migration fix to bring the database up to date.",
            fix="run_migrations",
            detail={"missing_columns": missing},
        )
    return _result("database", "database", "ok",
                   "Database is reachable and fully migrated.",
                   detail={"missing_columns": []})


def check_data_dir(user_id=None, settings_obj=None) -> dict:
    dd = _data_dir(settings_obj)
    if not dd.exists():
        return _result(
            "data_dir", "storage", "error",
            f"Data folder {dd} does not exist.",
            fix_hint="Run the fix to create the data folder and its subfolders.",
            fix="create_dirs", detail={"data_dir": str(dd), "missing_subdirs": SUBDIRS})
    probe = dd / f".doctor_probe_{uuid.uuid4().hex[:8]}"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return _result(
            "data_dir", "storage", "error",
            f"Data folder {dd} is not writable ({exc}).",
            fix_hint="Check the folder permissions for the user running "
                     "OpenExplee; the Doctor cannot fix permissions itself.",
            fix=None, detail={"data_dir": str(dd), "writable": False})
    missing = [d for d in SUBDIRS if not (dd / d).is_dir()]
    if missing:
        return _result(
            "data_dir", "storage", "warning",
            "Data folder is writable but these subfolders are missing: "
            + ", ".join(missing) + ".",
            fix_hint="Run the fix to create the missing subfolders.",
            fix="create_dirs",
            detail={"data_dir": str(dd), "writable": True,
                    "missing_subdirs": missing})
    return _result("data_dir", "storage", "ok",
                   "Data folder exists, is writable, and has all subfolders.",
                   detail={"data_dir": str(dd), "writable": True,
                           "missing_subdirs": []})


def check_encryption(user_id=None, settings_obj=None) -> dict:
    s = settings_obj or global_settings
    if not getattr(s, "secret_key", ""):
        return _result(
            "encryption", "security", "error",
            "No secret key is configured, so stored passwords and API keys "
            "cannot be encrypted.",
            fix_hint="Set OPENEXPLEE_SECRET_KEY in the environment and "
                     "restart; the Doctor never changes secrets itself.",
            fix=None)
    from ..security import decrypt_secret, encrypt_secret

    probe = "doctor-roundtrip-probe"
    if decrypt_secret(encrypt_secret(probe)) != probe:
        return _result(
            "encryption", "security", "error",
            "Encryption is configured but an encrypt/decrypt round-trip "
            "failed — stored secrets may be unreadable.",
            fix_hint="Check that OPENEXPLEE_SECRET_KEY has not changed since "
                     "secrets were stored; the Doctor never changes secrets.",
            fix=None)
    return _result("encryption", "security", "ok",
                   "Secret key is set and encryption round-trips correctly.")


def check_worker(user_id=None, settings_obj=None) -> dict:
    try:
        from app.agents import runner
    except Exception as exc:  # noqa: BLE001
        return _result("worker", "agents", "error",
                       f"The task worker module could not be loaded ({exc}).",
                       fix_hint="Restart the app; if it persists, check the "
                                "install for a broken app/agents/runner.py.",
                       fix=None, detail={"thread_alive": False})
    thread = getattr(runner, "_worker_thread", None)
    alive = bool(thread is not None and thread.is_alive())
    if alive:
        return _result("worker", "agents", "ok",
                       "Background task worker is running.",
                       detail={"thread_alive": True})
    return _result(
        "worker", "agents", "error",
        "The background task worker is not running, so queued tasks will "
        "not be picked up.",
        fix_hint="Run the fix to restart the worker.",
        fix="restart_worker", detail={"thread_alive": False})


def check_scheduler(user_id=None, settings_obj=None) -> dict:
    detail: dict = {"running": False}
    try:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT MAX(finished_at) AS last FROM tasks").fetchone()
        if row and row["last"]:
            detail["last_task_finished_at"] = row["last"]
    except Exception:  # noqa: BLE001
        pass
    try:
        from app.agents import scheduler as sched_mod
    except Exception as exc:  # noqa: BLE001
        return _result("scheduler", "agents", "warning",
                       f"The scheduler module could not be loaded ({exc}).",
                       fix_hint="Scheduled jobs (inbox heartbeat, daily "
                                "summaries) will not run until this is fixed.",
                       fix=None, detail=detail)
    sched = getattr(sched_mod, "_scheduler", None)
    running = bool(sched is not None and getattr(sched, "running", False))
    detail["running"] = running
    if running:
        try:
            detail["jobs"] = [
                {"id": job.id,
                 "next_run": job.next_run_time.isoformat()
                 if getattr(job, "next_run_time", None) else None}
                for job in sched.get_jobs()
            ]
        except Exception:  # noqa: BLE001
            pass
        return _result("scheduler", "agents", "ok",
                       "Scheduler is running (inbox heartbeat, cleanups and "
                       "daily summaries are on schedule).",
                       detail=detail)
    return _result(
        "scheduler", "agents", "warning",
        "The scheduler is not running, so the 15-minute inbox heartbeat and "
        "daily summaries are paused.",
        fix_hint="Run the fix to restart the worker and scheduler.",
        fix="restart_worker", detail=detail)


def check_email_accounts(user_id=None, settings_obj=None) -> dict:
    if user_id is not None:
        from app.email.accounts import list_accounts

        accounts = list_accounts(user_id)
    else:
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT id, label, email_address FROM email_accounts "
                "ORDER BY id").fetchall()
        accounts = [dict(r) for r in rows]
    if not accounts:
        return _result("email_accounts", "email", "warning",
                       "No email account connected yet.",
                       fix_hint="Connect an account under Inbox → Accounts, "
                                "then run a connection re-test.",
                       detail={"accounts": []})
    per_account = []
    failures, untested = [], []
    for acct in accounts:
        aid = acct["id"]
        cache = get_setting(f"email_test:{aid}")
        entry = {"id": aid, "label": acct.get("label") or "",
                 "tested": isinstance(cache, dict)}
        if isinstance(cache, dict):
            entry["at"] = cache.get("at")
            entry["smtp_ok"] = bool((cache.get("smtp") or {}).get("ok"))
            entry["imap_ok"] = bool((cache.get("imap") or {}).get("ok"))
            errs = [str((cache.get(k) or {}).get("error"))
                    for k in ("smtp", "imap")
                    if not (cache.get(k) or {}).get("ok")
                    and (cache.get(k) or {}).get("error")]
            entry["error"] = "; ".join(errs) or None
            if not (entry["smtp_ok"] and entry["imap_ok"]):
                failures.append(entry)
        else:
            untested.append(entry)
        per_account.append(entry)
    if failures:
        names = ", ".join(f"account #{f['id']}" for f in failures)
        first_err = failures[0].get("error") or "connection failed"
        return _result(
            "email_accounts", "email", "error",
            f"Email connection test failed for {names}: {first_err}",
            fix_hint="Re-check the host, port and password/app-password for "
                     "the account, then run a re-test. The Doctor never "
                     "changes credentials.",
            fix=None, detail={"accounts": per_account})
    if untested:
        names = ", ".join(f"account #{u['id']}" for u in untested)
        return _result(
            "email_accounts", "email", "warning",
            f"Email {names} not tested yet — run a re-test to verify the "
            "connection.",
            fix_hint="Use the re-test button (POST "
                     "/api/diagnostics/retest/email/{account_id}).",
            fix=None, detail={"accounts": per_account})
    return _result("email_accounts", "email", "ok",
                   f"All {len(accounts)} email account(s) passed their last "
                   "connection test.",
                   detail={"accounts": per_account})


def check_providers(user_id=None, settings_obj=None) -> dict:
    from ..providers import registry
    from ..providers.cli_bridge import status_fast as cli_status_fast

    # Cached/fast snapshot ONLY: the Doctor runs at startup and on page
    # loads, so it must never spawn fresh --version subprocess probes —
    # versions/installed state come from the cli_bridge caches (filled
    # by the startup pre-warm / Refresh), login state is still fresh.
    statuses = registry.list_provider_status(fast=True)
    clis = cli_status_fast()
    active = next((s for s in statuses if s.get("active")), None)
    active_name = (active or {}).get("name") or registry.get_provider().name
    cli_installed = [c["name"] for c in clis if c.get("installed")]
    key_configured = [s["name"] for s in statuses
                      if s.get("kind") == "byok" and s.get("configured")]
    ollama_ok = any(s.get("name") == "ollama" and s.get("available")
                    for s in statuses)
    detail = {"active": active_name, "cli": clis,
              "providers": [{"name": s.get("name"), "kind": s.get("kind"),
                             "configured": bool(s.get("configured")),
                             "available": bool(s.get("available")),
                             "active": bool(s.get("active"))}
                            for s in statuses],
              "cli_installed": cli_installed, "keys_configured": key_configured,
              "ollama_reachable": ollama_ok}
    if str(active_name).startswith("mock"):
        if cli_installed or key_configured or ollama_ok:
            return _result(
                "providers", "providers", "warning",
                "A real AI provider is available but the app is still "
                "running on the offline mock brain.",
                fix_hint="Open Models & Keys and switch the engine to the "
                         "installed CLI, Ollama, or a configured key.",
                fix=None, detail=detail)
        return _result(
            "providers", "providers", "warning",
            "Running on the offline mock brain — connect a free CLI or add "
            "a key.",
            fix_hint="Install a supported AI CLI (e.g. claude/codex/gemini) "
                     "or add a provider API key under Models & Keys.",
            fix=None, detail=detail)
    return _result("providers", "providers", "ok",
                   f"AI provider '{active_name}' is active.",
                   detail=detail)


def check_search(user_id=None, settings_obj=None) -> dict:
    from app.search.router import provider_status

    status = provider_status()
    available = [name for name, s in status.items() if s.get("configured")]
    detail = {"providers": status, "available": available}
    if not available:
        return _result(
            "search", "search", "error",
            "No web-search lane is available, so lead research cannot run.",
            fix_hint="Add a search provider key (Tavily/Exa/Serper…) or "
                     "point SEARXNG_URL at a SearXNG instance.",
            fix=None, detail=detail)
    near_cap = [n for n, s in status.items()
                if s.get("cap") and s.get("used_this_month", 0) >= s["cap"]]
    msg = (f"Search is available via {', '.join(available)} "
           f"(this month: "
           + ", ".join(f"{n} {s.get('used_this_month', 0)}"
                       + (f"/{s['cap']}" if s.get("cap") else "")
                       for n, s in status.items() if s.get("configured"))
           + ").")
    if near_cap:
        return _result("search", "search", "warning",
                       msg + f" At monthly cap: {', '.join(near_cap)}.",
                       fix_hint="Those lanes reset next month; other lanes "
                                "still work.", fix=None, detail=detail)
    return _result("search", "search", "ok", msg, detail=detail)


def check_external_tools(user_id=None, settings_obj=None) -> dict:
    from app.search.adapters import adapters_status

    status = adapters_status()
    display = {"gosom": "gosom", "theharvester": "theHarvester",
               "jobspy": "JobSpy"}
    absent = [display.get(name, name) for name, s in status.items()
              if not (s or {}).get("available")]
    detail = {"tools": status, "absent": absent}
    if absent:
        return _result(
            "external_tools", "tools", "warning",
            "Optional modules off: " + "/".join(absent) + " not installed.",
            fix_hint="These are optional — install them only if you want "
                     "Maps scraping, OSINT email harvesting, or job search.",
            fix=None, detail=detail)
    return _result("external_tools", "tools", "ok",
                   "All optional external tools are installed.",
                   detail=detail)


def check_disk_space(user_id=None, settings_obj=None) -> dict:
    dd = _data_dir(settings_obj)
    usage = shutil.disk_usage(dd)
    free = usage.free
    detail = {"free_bytes": free, "total_bytes": usage.total,
              "used_bytes": usage.used, "data_dir": str(dd)}
    if free < 200 * 1024 * 1024:
        return _result("disk_space", "storage", "error",
                       f"Only {free // (1024 * 1024)} MB free on the data "
                       "disk — the app may fail to save data.",
                       fix_hint="Free up disk space or move the data folder "
                                "to a bigger disk.", fix=None, detail=detail)
    if free < 1024 * 1024 * 1024:
        return _result("disk_space", "storage", "warning",
                       f"Disk space is low: {free // (1024 * 1024)} MB free.",
                       fix_hint="Free up space soon; backups and attachments "
                                "need room to grow.", fix=None, detail=detail)
    return _result("disk_space", "storage", "ok",
                   f"{free // (1024 * 1024 * 1024)} GB free on the data disk.",
                   detail=detail)


def check_tasks_health(user_id=None, settings_obj=None) -> dict:
    now = _now()
    stuck_cutoff = now - timedelta(minutes=STUCK_TASK_MINUTES)
    day_ago = now - timedelta(hours=24)
    stuck, failed_recent = [], 0
    with get_conn() as conn:
        running = conn.execute(
            "SELECT id, started_at FROM tasks WHERE status = 'running'"
        ).fetchall()
        failed = conn.execute(
            "SELECT id, finished_at, created_at, error FROM tasks "
            "WHERE status = 'failed'").fetchall()
    for row in running:
        started = _parse_ts(row["started_at"])
        if started is not None and started < stuck_cutoff:
            stuck.append(row["id"])
    for row in failed:
        if (row["error"] or "").startswith(DOCTOR_STUCK_ERROR):
            continue  # already handled by the Doctor; don't double-warn
        when = _parse_ts(row["finished_at"]) or _parse_ts(row["created_at"])
        if when is not None and when >= day_ago:
            failed_recent += 1
    detail = {"stuck_running": len(stuck), "stuck_task_ids": stuck,
              "failed_last_24h": failed_recent}
    if stuck:
        return _result(
            "tasks_health", "agents", "error",
            f"{len(stuck)} task(s) have been 'running' for over "
            f"{STUCK_TASK_MINUTES} minutes and are probably stuck.",
            fix_hint="Run the fix to mark stuck tasks as failed so the "
                     "queue can move on.",
            fix="fix_stuck_tasks", detail=detail)
    if failed_recent:
        return _result(
            "tasks_health", "agents", "warning",
            f"{failed_recent} task(s) failed in the last 24 hours.",
            fix_hint="Open Tasks to see the errors; retryable kinds can be "
                     "re-queued with the requeue fix.",
            fix="requeue_failed", detail=detail)
    return _result("tasks_health", "agents", "ok",
                   "No stuck tasks and no failures in the last 24 hours.",
                   detail=detail)


def check_approvals(user_id=None, settings_obj=None) -> dict:
    with get_conn() as conn:
        if user_id is not None:
            drafts = conn.execute(
                "SELECT COUNT(*) AS c FROM email_drafts d JOIN "
                "email_accounts a ON a.id = d.account_id "
                "WHERE d.status = 'pending_approval' AND a.user_id = ?",
                (user_id,)).fetchone()["c"]
        else:
            drafts = conn.execute(
                "SELECT COUNT(*) AS c FROM email_drafts "
                "WHERE status = 'pending_approval'").fetchone()["c"]
        outbox = conn.execute(
            "SELECT COUNT(*) AS c FROM outbox "
            "WHERE status IN ('pending', 'pending_approval')"
        ).fetchone()["c"]
    total = drafts + outbox
    detail = {"pending_drafts": drafts, "pending_outbox": outbox,
              "total": total}
    if total > 50:
        return _result(
            "approvals", "email", "warning",
            f"{total} items are waiting for approval ({drafts} drafts, "
            f"{outbox} outreach) — the queue is backing up.",
            fix_hint="Review and approve or skip items in Inbox/Outreach.",
            fix=None, detail=detail)
    return _result("approvals", "email", "ok",
                   f"{total} item(s) waiting for approval ({drafts} drafts, "
                   f"{outbox} outreach).", detail=detail)


def check_backups(user_id=None, settings_obj=None) -> dict:
    s = settings_obj or global_settings
    backup_dir = (getattr(s, "backup_dir", None)
                  or getattr(s, "backups_dir", None)
                  or _data_dir(settings_obj) / "backups")
    backup_dir = Path(backup_dir)
    detail = {"backup_dir": str(backup_dir)}
    if not backup_dir.is_dir():
        return _result(
            "backups", "storage", "warning",
            "No backups folder exists yet, so there is nowhere for backups "
            "to land.",
            fix_hint="Run the fix to create the backups folder, then take "
                     "a backup (deploy/backup.sh).",
            fix="create_backup_dir", detail=detail)
    files = [p for p in backup_dir.iterdir() if p.is_file()]
    if not files:
        return _result("backups", "storage", "warning",
                       "Backups folder exists but no recent backup was "
                       "found (it is empty).",
                       fix_hint="Run a backup (deploy/backup.sh) so you "
                                "have a restore point.", fix=None,
                       detail=detail)
    newest = max(files, key=lambda p: p.stat().st_mtime)
    age_days = (datetime.now().timestamp() - newest.stat().st_mtime) / 86400
    detail.update({"newest": newest.name, "age_days": round(age_days, 1)})
    if age_days > 7:
        return _result("backups", "storage", "warning",
                       f"No recent backup — the newest is "
                       f"{int(age_days)} days old.",
                       fix_hint="Run a backup (deploy/backup.sh) so you "
                                "have a fresh restore point.", fix=None,
                       detail=detail)
    return _result("backups", "storage", "ok",
                   f"Latest backup '{newest.name}' is "
                   f"{round(age_days, 1)} day(s) old.", detail=detail)


def _fts_count(conn) -> int:
    """Real index entry count. COUNT(*) on an external-content FTS5 table
    is optimised to the content table's count, so count the docsize
    shadow table instead (falling back to COUNT(*) if it is absent)."""
    try:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM memories_fts_docsize").fetchone()["c"]
    except Exception:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM memories_fts").fetchone()["c"]


def check_fts_index(user_id=None, settings_obj=None) -> dict:
    with get_conn() as conn:
        memories = conn.execute(
            "SELECT COUNT(*) AS c FROM memories").fetchone()["c"]
        fts = _fts_count(conn)
    detail = {"memories": memories, "memories_fts": fts}
    if memories != fts:
        return _result(
            "fts_index", "memory", "warning",
            f"Memory search index is out of sync ({fts} indexed vs "
            f"{memories} memories) — some memories won't be found.",
            fix_hint="Run the fix to rebuild the search index.",
            fix="rebuild_fts", detail=detail)
    return _result("fts_index", "memory", "ok",
                   f"Memory search index is in sync ({memories} memories).",
                   detail=detail)


def check_default_config(user_id=None, settings_obj=None) -> dict:
    with get_conn() as conn:
        rows = {r["key"] for r in conn.execute(
            "SELECT key FROM app_settings WHERE key IN ('engine', 'general')"
        ).fetchall()}
    missing = [k for k in ("engine", "general") if k not in rows]
    if missing:
        return _result(
            "default_config", "config", "warning",
            "Default settings are missing for: " + ", ".join(missing) + ".",
            fix_hint="Run the fix to restore the default settings (only "
                     "missing keys are written; your values are untouched).",
            fix="restore_defaults", detail={"missing": missing})
    return _result("default_config", "config", "ok",
                   "Engine and general settings are present.",
                   detail={"missing": []})


def _stale_lock_files(dd: Path) -> list[Path]:
    cutoff = datetime.now().timestamp() - 3600
    out = []
    if not dd.is_dir():
        return out
    for pattern in ("*.lock", "*.pid"):
        for path in dd.glob(pattern):
            try:
                if path.is_file() and path.stat().st_mtime < cutoff:
                    out.append(path)
            except OSError:
                continue
    return out


def check_stale_locks(user_id=None, settings_obj=None) -> dict:
    dd = _data_dir(settings_obj)
    stale = _stale_lock_files(dd)
    detail = {"files": [p.name for p in stale], "data_dir": str(dd)}
    if stale:
        return _result(
            "stale_locks", "storage", "warning",
            f"{len(stale)} stale lock/pid file(s) older than an hour are "
            "sitting in the data folder: " + ", ".join(detail["files"]) + ".",
            fix_hint="Run the fix to delete just those stale lock files.",
            fix="clear_stale_locks", detail=detail)
    return _result("stale_locks", "storage", "ok",
                   "No stale lock files in the data folder.", detail=detail)


def _oversized_logs(dd: Path) -> list[Path]:
    """Oversized *.log files directly in data_dir or in data_dir/logs.

    Deliberately NOT a recursive scan of the whole data dir: the
    attachments/ and cache/ subtrees hold user content, not rotatable
    logs, and must never be swept up by the log check/rotation fix.
    """
    out = []
    if not dd.is_dir():
        return out
    candidates = list(dd.glob("*.log"))
    logs_dir = dd / "logs"
    if logs_dir.is_dir():
        candidates += list(logs_dir.glob("*.log"))
    for path in candidates:
        try:
            if path.is_file() and path.stat().st_size > 10 * 1024 * 1024:
                out.append(path)
        except OSError:
            continue
    return out


def check_logs_size(user_id=None, settings_obj=None) -> dict:
    dd = _data_dir(settings_obj)
    big = _oversized_logs(dd)
    detail = {"files": [{"path": str(p.relative_to(dd)), "size": p.stat().st_size}
                         for p in big]}
    if big:
        return _result(
            "logs_size", "storage", "warning",
            f"{len(big)} log file(s) are larger than 10 MB and eating "
            "disk space.",
            fix_hint="Run the fix to rotate them (old content is kept as "
                     "<name>.log.1, never deleted outright).",
            fix="rotate_logs", detail=detail)
    return _result("logs_size", "storage", "ok",
                   "No oversized log files.", detail=detail)


_CHECKS = [
    ("database", "database", check_database),
    ("data_dir", "storage", check_data_dir),
    ("encryption", "security", check_encryption),
    ("worker", "agents", check_worker),
    ("scheduler", "agents", check_scheduler),
    ("email_accounts", "email", check_email_accounts),
    ("providers", "providers", check_providers),
    ("search", "search", check_search),
    ("external_tools", "tools", check_external_tools),
    ("disk_space", "storage", check_disk_space),
    ("tasks_health", "agents", check_tasks_health),
    ("approvals", "email", check_approvals),
    ("backups", "storage", check_backups),
    ("fts_index", "memory", check_fts_index),
    ("default_config", "config", check_default_config),
    ("stale_locks", "storage", check_stale_locks),
    ("logs_size", "storage", check_logs_size),
]


def run_all_checks(user_id=None, settings_obj=None) -> list[dict]:
    """Run every check; a crashing check becomes an error entry."""
    results: list[dict] = []
    for check_id, category, fn in _CHECKS:
        try:
            results.append(fn(user_id=user_id, settings_obj=settings_obj))
        except Exception as exc:  # noqa: BLE001 — the Doctor must not crash
            results.append(_result(
                check_id, category, "error",
                f"This check itself failed to run: {exc}",
                fix_hint="Restart the app; if it keeps happening, include "
                         "this line in a support report.",
                fix=None, detail={"exception": type(exc).__name__}))
    return results


def summarize(checks: list[dict]) -> dict:
    errors = sum(1 for c in checks if c["status"] == "error")
    warnings = sum(1 for c in checks if c["status"] == "warning")
    status = "error" if errors else "warning" if warnings else "ok"
    return {"status": status, "errors": errors, "warnings": warnings}

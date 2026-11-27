"""Doctor fixes: the safe, reversible repairs the Doctor may run.

Registry: FIXES[fix_id](ctx) -> {fix, ok, message, before, after}
ctx = {"user_id": int|None, "params": dict, "settings": settings object}

HARD LIMITS (enforced by design — no fix here does these):
- never touches credentials/secrets, email messages, memories content,
  leads, or provider/account configuration values.
- clear_stale_locks deletes ONLY *.lock / *.pid files directly in data_dir.
- rotate_logs renames to <name>.N (content kept), never deletes outright;
  a locked file (Windows) falls back to copy+truncate, and if that also
  fails it is reported as skipped/locked rather than silently "rotated".

Every executed fix is audit-logged via run_fix().
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import audit
from ..config import settings as global_settings
from ..db import get_conn, init_db, write_tx
from . import checks as doctor_checks

SAFE_FIXES = {
    "create_dirs", "run_migrations", "rebuild_fts", "fix_stuck_tasks",
    "requeue_failed", "restart_worker", "restore_defaults",
    "create_backup_dir", "clear_stale_locks", "rotate_logs",
    "retest_email", "retest_providers",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _data_dir(ctx) -> Path:
    s = ctx.get("settings") or global_settings
    return Path(s.data_dir)


def _all_subdirs() -> list[str]:
    return doctor_checks.SUBDIRS + ["backups"]


# --------------------------------------------------------------------- fixes
def fix_create_dirs(ctx) -> dict:
    dd = _data_dir(ctx)
    before = [d for d in _all_subdirs() if not (dd / d).is_dir()]
    for name in _all_subdirs():
        (dd / name).mkdir(parents=True, exist_ok=True)
    after = [d for d in _all_subdirs() if not (dd / d).is_dir()]
    return {"fix": "create_dirs", "ok": not after,
            "message": ("Created missing data subfolders: "
                        + (", ".join(before) if before else "none missing")
                        + "."),
            "before": {"missing": before}, "after": {"missing": after}}


def fix_run_migrations(ctx) -> dict:
    with get_conn() as conn:
        before = doctor_checks.missing_columns(conn)
    init_db()
    with get_conn() as conn:
        after = doctor_checks.missing_columns(conn)
    msg = "Database migration (init_db) ran."
    if after:
        msg += (" Still missing: " + ", ".join(after)
                + " — those columns come from a newer build; update the app.")
    return {"fix": "run_migrations", "ok": True, "message": msg,
            "before": {"missing_columns": before},
            "after": {"missing_columns": after}}


def fix_rebuild_fts(ctx) -> dict:
    with write_tx() as conn:
        before = {
            "memories": conn.execute(
                "SELECT COUNT(*) AS c FROM memories").fetchone()["c"],
            "memories_fts": doctor_checks._fts_count(conn),
        }
        try:
            conn.execute("INSERT INTO memories_fts(memories_fts) "
                         "VALUES('rebuild')")
        except Exception:
            # Fallback for SQLite builds without the rebuild command:
            # wipe the index and reinsert from the source table.
            conn.execute("DELETE FROM memories_fts")
            conn.execute(
                "INSERT INTO memories_fts(rowid, title, content) "
                "SELECT id, title, content FROM memories")
        after = {
            "memories": conn.execute(
                "SELECT COUNT(*) AS c FROM memories").fetchone()["c"],
            "memories_fts": doctor_checks._fts_count(conn),
        }
    ok = after["memories"] == after["memories_fts"]
    return {"fix": "rebuild_fts", "ok": ok,
            "message": ("Memory search index rebuilt: "
                        f"{after['memories_fts']} indexed / "
                        f"{after['memories']} memories."),
            "before": before, "after": after}


def _stuck_tasks(conn, cutoff: datetime):
    rows = conn.execute(
        "SELECT id, started_at FROM tasks WHERE status = 'running'"
    ).fetchall()
    out = []
    for row in rows:
        started = doctor_checks._parse_ts(row["started_at"])
        if started is not None and started < cutoff:
            out.append(row["id"])
    return out


def fix_stuck_tasks(ctx) -> dict:
    cutoff = _now() - timedelta(
        minutes=doctor_checks.STUCK_TASK_MINUTES)
    with write_tx() as conn:
        before_ids = _stuck_tasks(conn, cutoff)
        for tid in before_ids:
            conn.execute(
                "UPDATE tasks SET status = 'failed', error = ?, "
                "finished_at = ? WHERE id = ?",
                (doctor_checks.DOCTOR_STUCK_ERROR, _now_iso(), tid))
        after_ids = _stuck_tasks(conn, cutoff)
    return {"fix": "fix_stuck_tasks", "ok": not after_ids,
            "message": f"Marked {len(before_ids)} stuck task(s) as failed.",
            "before": {"stuck_task_ids": before_ids},
            "after": {"stuck_task_ids": after_ids}}


def fix_requeue_failed(ctx) -> dict:
    """Requeue retryable failed tasks from the last 24h (Doctor-marked stuck
    tasks are excluded so a stuck task can't loop forever)."""
    day_ago = _now() - timedelta(hours=24)
    requeued: list[int] = []
    with write_tx() as conn:
        rows = conn.execute(
            "SELECT id, kind, finished_at, created_at, error FROM tasks "
            "WHERE status = 'failed'").fetchall()
        candidates = []
        for row in rows:
            if row["kind"] not in doctor_checks.RETRYABLE_KINDS:
                continue
            if (row["error"] or "").startswith(
                    doctor_checks.DOCTOR_STUCK_ERROR):
                continue
            when = (doctor_checks._parse_ts(row["finished_at"])
                    or doctor_checks._parse_ts(row["created_at"]))
            if when is not None and when >= day_ago:
                candidates.append(row["id"])
        for tid in candidates:
            conn.execute(
                "UPDATE tasks SET status = 'queued', run_at = NULL, "
                "started_at = NULL, finished_at = NULL, error = NULL "
                "WHERE id = ?", (tid,))
            requeued.append(tid)
    return {"fix": "requeue_failed", "ok": True,
            "message": f"Re-queued {len(requeued)} retryable failed task(s).",
            "before": {"failed_retryable_recent": len(requeued)},
            "after": {"requeued_task_ids": requeued}}


def _worker_alive() -> bool:
    try:
        from app.agents import runner

        thread = getattr(runner, "_worker_thread", None)
        return bool(thread is not None and thread.is_alive())
    except Exception:  # noqa: BLE001
        return False


def _scheduler_running() -> bool:
    try:
        from app.agents import scheduler as sched_mod

        sched = getattr(sched_mod, "_scheduler", None)
        return bool(sched is not None and getattr(sched, "running", False))
    except Exception:  # noqa: BLE001
        return False


def fix_restart_worker(ctx) -> dict:
    before = {"worker_alive": _worker_alive(),
              "scheduler_running": _scheduler_running()}
    notes = []
    try:
        from app.agents import runner

        stop = getattr(runner, "stop_worker", None)
        if callable(stop):
            stop()
        start = getattr(runner, "start_worker", None)
        if callable(start):
            start()
        else:
            notes.append("runner has no start_worker()")
    except Exception as exc:  # noqa: BLE001
        notes.append(f"worker restart failed: {exc}")
    try:
        from app.agents import scheduler as sched_mod

        for stop_name in ("shutdown_scheduler", "stop_scheduler"):
            stop_fn = getattr(sched_mod, stop_name, None)
            if callable(stop_fn):
                stop_fn()
                break
        start_fn = getattr(sched_mod, "start_scheduler", None)
        if callable(start_fn):
            start_fn()
    except Exception as exc:  # noqa: BLE001
        notes.append(f"scheduler restart failed: {exc}")
    after = {"worker_alive": _worker_alive(),
             "scheduler_running": _scheduler_running()}
    return {"fix": "restart_worker", "ok": after["worker_alive"],
            "message": ("Worker restarted."
                        + ((" Notes: " + "; ".join(notes)) if notes else "")),
            "before": before, "after": after}


def fix_restore_defaults(ctx) -> dict:
    from ..providers.registry import DEFAULT_PRIORITY

    defaults = {
        "engine": {"priority": list(DEFAULT_PRIORITY), "use_cli": False},
        "general": {"retention_days": 90},
    }
    # ONE serialized BEGIN IMMEDIATE transaction for the whole
    # read-check-write: previously the existence check and each insert ran
    # on separate connections, which raced other writers and could stall
    # on SQLite's writer lock ("database is locked", seen on Windows).
    with write_tx() as conn:
        existing = {r["key"] for r in conn.execute(
            "SELECT key FROM app_settings WHERE key IN ('engine', 'general')"
        ).fetchall()}
        before_missing = [k for k in defaults if k not in existing]
        for key in before_missing:  # ONLY missing keys are written
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, json.dumps(defaults[key], default=str)))
        existing_after = {r["key"] for r in conn.execute(
            "SELECT key FROM app_settings WHERE key IN ('engine', 'general')"
        ).fetchall()}
    after_missing = [k for k in defaults if k not in existing_after]
    return {"fix": "restore_defaults", "ok": not after_missing,
            "message": ("Restored default settings for: "
                        + (", ".join(before_missing) if before_missing
                           else "nothing was missing") + "."),
            "before": {"missing": before_missing},
            "after": {"missing": after_missing}}


def fix_create_backup_dir(ctx) -> dict:
    target = _data_dir(ctx) / "backups"
    before = {"exists": target.is_dir()}
    target.mkdir(parents=True, exist_ok=True)
    return {"fix": "create_backup_dir", "ok": target.is_dir(),
            "message": f"Backups folder ready at {target}.",
            "before": before, "after": {"exists": target.is_dir()}}


def fix_clear_stale_locks(ctx) -> dict:
    dd = _data_dir(ctx)
    stale = doctor_checks._stale_lock_files(dd)
    names = [p.name for p in stale]
    deleted = []
    for path in stale:  # ONLY *.lock / *.pid directly in data_dir, > 1h old
        try:
            path.unlink()
            deleted.append(path.name)
        except OSError:
            pass
    remaining = [p.name for p in doctor_checks._stale_lock_files(dd)]
    return {"fix": "clear_stale_locks", "ok": not remaining,
            "message": f"Deleted {len(deleted)} stale lock file(s).",
            "before": {"files": names}, "after": {"files": remaining}}


def _rotation_target(path: Path) -> Path:
    """First free <name>.N rotation slot. Existing rotations are NEVER
    deleted or overwritten — log content is only ever moved or copied."""
    n = 1
    while True:
        target = path.with_name(f"{path.name}.{n}")
        if not target.exists():
            return target
        n += 1


def fix_rotate_logs(ctx) -> dict:
    dd = _data_dir(ctx)
    big = doctor_checks._oversized_logs(dd)
    before = [{"path": str(p.relative_to(dd)), "size": p.stat().st_size}
              for p in big]
    rotated: list[str] = []
    skipped: list[dict] = []
    for path in big:
        rel = str(path.relative_to(dd))
        target = _rotation_target(path)
        try:
            path.rename(target)
            path.write_text("", encoding="utf-8")  # fresh empty log
            rotated.append(rel)
            continue
        except OSError:
            pass  # fall through to the locked-file path below
        # Rename failed. On Windows an actively-written log file cannot be
        # renamed (PermissionError, WinError 32 — the setup scripts / a
        # running server hold it open). Fall back to copy + truncate: the
        # content is preserved in the rotation copy first, then the live
        # file is emptied in place. If even that fails, the file is
        # reported as skipped/locked — never silently claimed as rotated.
        try:
            shutil.copyfile(path, target)
            with open(path, "r+b") as fh:
                fh.truncate(0)
            rotated.append(rel)
        except OSError as exc:
            skipped.append({
                "path": rel,
                "reason": f"file is locked/inaccessible "
                          f"({type(exc).__name__}: {exc})",
            })
    remaining = [{"path": str(p.relative_to(dd)), "size": p.stat().st_size}
                 for p in doctor_checks._oversized_logs(dd)]
    message = (f"Rotated {len(rotated)} oversized log file(s) "
               "(old content kept as <name>.N, never deleted).")
    if skipped:
        message += (" Skipped " + str(len(skipped)) + " locked file(s) "
                    "that could not be rotated: "
                    + ", ".join(s["path"] for s in skipped) + ".")
    return {"fix": "rotate_logs", "ok": not remaining and not skipped,
            "message": message,
            "before": {"files": before},
            "after": {"files": remaining, "rotated": rotated,
                      "skipped": skipped}}


def fix_retest_email(ctx) -> dict:
    params = ctx.get("params") or {}
    account_id = params.get("account_id")
    if account_id is None:
        return {"fix": "retest_email", "ok": False,
                "message": "retest_email needs an account_id.",
                "before": None, "after": None}
    account_id = int(account_id)
    from app.email import accounts

    before = doctor_checks.get_setting(f"email_test:{account_id}")
    try:
        result = accounts.test_connection(
            account_id=account_id, user_id=ctx.get("user_id"))
    except LookupError as exc:
        return {"fix": "retest_email", "ok": False, "message": str(exc),
                "before": before, "after": None}
    cache = {"at": _now_iso(), "smtp": result.get("smtp", {}),
             "imap": result.get("imap", {})}
    doctor_checks.put_setting(f"email_test:{account_id}", cache)
    ok = bool(cache["smtp"].get("ok") and cache["imap"].get("ok"))
    return {"fix": "retest_email", "ok": ok,
            "message": (f"Email account #{account_id} re-test "
                        + ("passed (SMTP + IMAP)." if ok else
                           "failed — see the stored errors.")),
            "before": before, "after": cache}


def fix_retest_providers(ctx) -> dict:
    from ..providers import registry
    from ..providers.cli_bridge import status as cli_status

    try:
        before = {"active": registry.get_provider().name}
    except Exception:  # noqa: BLE001
        before = {"active": "unknown"}
    registry.clear_cache()
    ollama = registry.ollama_reachable()
    clis = cli_status()
    try:
        active_after = registry.get_provider().name
    except Exception:  # noqa: BLE001
        active_after = "unknown"
    after = {"active": active_after, "ollama_reachable": ollama,
             "cli_installed": [c["name"] for c in clis if c.get("installed")]}
    return {"fix": "retest_providers", "ok": True,
            "message": f"Provider status refreshed; active provider is "
                       f"'{active_after}'.",
            "before": before, "after": after}


FIXES = {
    "create_dirs": fix_create_dirs,
    "run_migrations": fix_run_migrations,
    "rebuild_fts": fix_rebuild_fts,
    "fix_stuck_tasks": fix_stuck_tasks,
    "requeue_failed": fix_requeue_failed,
    "restart_worker": fix_restart_worker,
    "restore_defaults": fix_restore_defaults,
    "create_backup_dir": fix_create_backup_dir,
    "clear_stale_locks": fix_clear_stale_locks,
    "rotate_logs": fix_rotate_logs,
    "retest_email": fix_retest_email,
    "retest_providers": fix_retest_providers,
}


def run_fix(fix_id: str, user_id=None, params: dict | None = None,
            settings_obj=None, audit_action: str = "doctor.fix") -> dict:
    """Run one fix by id, audit-log it, and return its result dict."""
    fn = FIXES.get(fix_id)
    if fn is None:
        result = {"fix": fix_id, "ok": False,
                  "message": f"Unknown fix '{fix_id}'.",
                  "before": None, "after": None}
    else:
        ctx = {"user_id": user_id, "params": params or {},
               "settings": settings_obj}
        try:
            result = fn(ctx)
        except Exception as exc:  # noqa: BLE001 — a fix must not crash us
            result = {"fix": fix_id, "ok": False,
                      "message": f"Fix failed: {exc}",
                      "before": None, "after": None}
    audit.log(user_id, audit_action,
              {"fix": result.get("fix", fix_id), "ok": result.get("ok"),
               "before": result.get("before"), "after": result.get("after")})
    return result


def run_startup_autofix() -> None:
    """Background startup pass: run checks, apply safe fixes, audit each.

    Never raises — startup must not break because the Doctor did.
    """
    try:
        if not doctor_checks.doctor_settings().get("auto_fix_on_startup", True):
            return
        results = doctor_checks.run_all_checks(user_id=None)
        seen: set[str] = set()
        for check in results:
            fix_id = check.get("fix")
            if check["status"] == "ok" or not fix_id:
                continue
            if fix_id not in SAFE_FIXES or fix_id in seen:
                continue
            seen.add(fix_id)
            run_fix(fix_id, user_id=None,
                    audit_action="doctor.autofix.startup")
    except Exception:  # noqa: BLE001
        pass

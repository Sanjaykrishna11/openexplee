"""APScheduler jobs for OpenExplee (Lane 2 scope only).

Jobs:
- heartbeat (every 15 min): queue handle_inbox when unread mail exists,
  queue draft_outreach for segments that have no sequence yet, clean up
  old task logs.
- memory prune (hourly): delete expired memories.
- daily summarize: refresh scope summaries for business/long/email.

start/shutdown are idempotent and safe when APScheduler is not installed.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.agents import tasks as task_store
from app.db import get_conn
from app.memory.store import MemoryStore

try:
    from apscheduler.schedulers.background import BackgroundScheduler
except Exception:  # pragma: no cover - APScheduler optional at import time
    BackgroundScheduler = None

_scheduler = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _has_open_task(kind: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM tasks WHERE kind = ? AND status IN ('queued', 'running')",
            (kind,),
        ).fetchone()
    return bool(row and row["c"])


def heartbeat() -> None:
    """Queue follow-up work in priority order (inbox first, then drafts)."""
    try:
        # 1) Inbox handling first — replies are the highest priority.
        with get_conn() as conn:
            unread = conn.execute(
                "SELECT COUNT(*) AS c FROM email_messages WHERE is_read = 0"
            ).fetchone()["c"]
        if unread and not _has_open_task("handle_inbox"):
            task_store.create_task(
                agent="handler",
                kind="handle_inbox",
                title=f"Handle inbox ({unread} unread)",
                payload={},
                priority=9,
            )
        # 2) Draft outreach for segments that still have no sequence.
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT s.id, s.name FROM segments s
                WHERE NOT EXISTS (
                    SELECT 1 FROM outreach_sequences o WHERE o.segment_id = s.id
                )
                ORDER BY s.id ASC LIMIT 3
                """
            ).fetchall()
            open_drafts = conn.execute(
                "SELECT payload FROM tasks WHERE kind = 'draft_outreach' "
                "AND status IN ('queued', 'running')"
            ).fetchall()
        busy_segments = set()
        for r in open_drafts:
            try:
                import json

                busy_segments.add(json.loads(r["payload"] or "{}").get("segment_id"))
            except Exception:
                pass
        for seg in rows:
            if seg["id"] in busy_segments:
                continue
            task_store.create_task(
                agent="writer",
                kind="draft_outreach",
                title=f"Draft outreach for segment {seg['name'] or seg['id']}",
                payload={"segment_id": seg["id"]},
                priority=5,
            )
        # 3) Cleanup: drop task logs older than 30 days.
        cutoff = (_now() - timedelta(days=30)).isoformat()
        with get_conn() as conn:
            conn.execute("DELETE FROM task_logs WHERE created_at < ?", (cutoff,))
            conn.commit()
    except Exception:
        # Scheduler jobs must never crash the scheduler.
        pass


def prune_memories() -> None:
    try:
        MemoryStore().prune_expired()
    except Exception:
        pass


def daily_summarize() -> None:
    try:
        store = MemoryStore()
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT DISTINCT scope, owner FROM memories "
                "WHERE scope IN ('business', 'long', 'email') AND kind != 'summary'"
            ).fetchall()
        for row in rows:
            try:
                store.summarize_scope(row["scope"], row["owner"])
            except Exception:
                continue
    except Exception:
        pass


def start_scheduler() -> bool:
    """Start the background scheduler. Idempotent; False if unavailable."""
    global _scheduler
    if BackgroundScheduler is None:
        return False
    if _scheduler is not None and getattr(_scheduler, "running", False):
        return True
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(heartbeat, "interval", minutes=15, id="heartbeat",
                      replace_existing=True, max_instances=1)
    scheduler.add_job(prune_memories, "interval", hours=1, id="memory_prune",
                      replace_existing=True, max_instances=1)
    scheduler.add_job(daily_summarize, "cron", hour=3, minute=15,
                      id="daily_summarize", replace_existing=True, max_instances=1)
    scheduler.start()
    _scheduler = scheduler
    return True


def shutdown_scheduler() -> bool:
    global _scheduler
    if _scheduler is None:
        return False
    try:
        _scheduler.shutdown(wait=False)
    except Exception:
        pass
    _scheduler = None
    return True

"""Task queue over the `tasks` / `task_logs` tables."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from app.db import get_conn, write_tx


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_json_field(value):
    if value is None or isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value


def _task_to_dict(row) -> dict | None:
    if row is None:
        return None
    task = dict(row)
    task["payload"] = _parse_json_field(task.get("payload")) or {}
    task["result"] = _parse_json_field(task.get("result"))
    return task


# --------------------------------------------------------------------- logs
def log_task(task_id: int, level: str, message: str) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO task_logs (task_id, level, message, created_at) VALUES (?, ?, ?, ?)",
            (task_id, level, str(message), _now()),
        )
        conn.commit()
        return int(cur.lastrowid)


def get_task_logs(task_id: int, limit: int = 200) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM task_logs WHERE task_id = ? ORDER BY id ASC LIMIT ?",
            (task_id, int(limit)),
        ).fetchall()
    return [dict(r) for r in rows]


# -------------------------------------------------------------------- tasks
def create_task(
    agent: str,
    kind: str,
    title: str,
    payload: dict | None = None,
    priority: int = 5,
    run_at: str | None = None,
) -> int:
    now = _now()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks (agent, kind, title, payload, status, priority, run_at, created_at)
            VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)
            """,
            (agent, kind, title, json.dumps(payload or {}), int(priority), run_at, now),
        )
        conn.commit()
        task_id = int(cur.lastrowid)
    log_task(task_id, "info", f"Task created: {kind} for agent {agent}")
    return task_id


def get_task(task_id: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _task_to_dict(row)


def list_tasks(
    agent: str | None = None,
    kind: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    clauses, params = [], []
    if agent:
        clauses.append("agent = ?")
        params.append(agent)
    if kind:
        clauses.append("kind = ?")
        params.append(kind)
    if status:
        clauses.append("status = ?")
        params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS c FROM tasks{where}", params).fetchone()["c"]
        rows = conn.execute(
            f"SELECT * FROM tasks{where} ORDER BY priority DESC, id DESC LIMIT ? OFFSET ?",
            params + [int(limit), int(offset)],
        ).fetchall()
    return {"items": [_task_to_dict(r) for r in rows], "total": int(total)}


def claim_next() -> dict | None:
    """Atomically flip the highest-priority due queued task to running.

    Runs inside db.write_tx() (process write lock + BEGIN IMMEDIATE) so
    concurrent worker/scheduler writers queue on the lock instead of
    stalling on SQLite's single-writer lock (audit P1-8)."""
    now = _now()
    with write_tx() as conn:
        row = conn.execute(
            """
            UPDATE tasks
            SET status = 'running', started_at = ?
            WHERE id = (
                SELECT id FROM tasks
                WHERE status = 'queued' AND (run_at IS NULL OR run_at <= ?)
                ORDER BY priority DESC, created_at ASC, id ASC
                LIMIT 1
            ) AND status = 'queued'
            RETURNING *
            """,
            (now, now),
        ).fetchone()
    if row is None:
        return None
    task = _task_to_dict(row)
    log_task(task["id"], "info", "Task claimed by worker")
    return task


def mark_running(task_id: int) -> dict | None:
    now = _now()
    with get_conn() as conn:
        conn.execute(
            "UPDATE tasks SET status = 'running', started_at = ?, error = NULL WHERE id = ?",
            (now, task_id),
        )
        conn.commit()
    return get_task(task_id)


def complete_task(task_id: int, result) -> dict | None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE tasks SET status = 'done', result = ?, error = NULL, finished_at = ? WHERE id = ?",
            (json.dumps(result, default=str), _now(), task_id),
        )
        conn.commit()
    log_task(task_id, "info", "Task completed")
    return get_task(task_id)


def fail_task(task_id: int, error: str) -> dict | None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE tasks SET status = 'failed', error = ?, finished_at = ? WHERE id = ?",
            (str(error), _now(), task_id),
        )
        conn.commit()
    log_task(task_id, "error", f"Task failed: {error}")
    return get_task(task_id)


def cancel_task(task_id: int) -> dict | None:
    task = get_task(task_id)
    if task is None:
        return None
    if task["status"] in ("queued", "running"):
        with get_conn() as conn:
            conn.execute(
                "UPDATE tasks SET status = 'cancelled', finished_at = ? WHERE id = ?",
                (_now(), task_id),
            )
            conn.commit()
        log_task(task_id, "info", "Task cancelled")
    return get_task(task_id)

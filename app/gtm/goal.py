"""Per-project conversion goal (one row per project)."""
from __future__ import annotations

from ._common import now, rowdict

GOAL_TYPES = ("call", "writing", "signup", "meeting", "link")

# Friendly names the frontend / users may send; stored value stays canonical.
GOAL_ALIASES = {"book_call": "call", "get_replies": "writing",
                "get_signups": "signup"}


def get_goal(project_id: int) -> dict | None:
    from app.db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM goals WHERE project_id = ?", (project_id,)).fetchone()
    return rowdict(row)


def set_goal(project_id: int, goal_type: str, goal_text: str = "", link: str = "",
             surface: str = "") -> dict:
    from app.db import get_conn
    goal_type = GOAL_ALIASES.get(goal_type, goal_type)
    if goal_type not in GOAL_TYPES:
        raise ValueError(f"goal_type must be one of {GOAL_TYPES}, got {goal_type!r}")
    ts = now()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO goals (project_id, goal_type, goal_text, link, surface, created_at, "
            "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(project_id) DO UPDATE SET "
            "goal_type = excluded.goal_type, goal_text = excluded.goal_text, "
            "link = excluded.link, surface = excluded.surface, updated_at = excluded.updated_at",
            (project_id, goal_type, goal_text, link, surface, ts, ts),
        )
    return get_goal(project_id)

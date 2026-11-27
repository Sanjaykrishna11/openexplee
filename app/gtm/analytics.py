"""Pipeline analytics: funnel counts (projects -> segments -> leads ->
contacted -> replies -> meetings/goal conversions), per-segment stats, and
search usage."""
from __future__ import annotations


def _count(conn, sql: str, params: tuple = ()) -> int:
    row = conn.execute(sql, params).fetchone()
    return int(row[0]) if row else 0


def funnel(project_id: int | None = None) -> dict:
    from app.db import get_conn
    with get_conn() as conn:
        if project_id is not None:
            seg_ids = [r["id"] for r in conn.execute(
                "SELECT id FROM segments WHERE project_id = ?", (project_id,)).fetchall()]
            projects = 1
            segments = len(seg_ids)
        else:
            seg_ids = [r["id"] for r in conn.execute("SELECT id FROM segments").fetchall()]
            projects = _count(conn, "SELECT COUNT(*) FROM projects")
            segments = len(seg_ids)
        if seg_ids:
            marks = ",".join("?" for _ in seg_ids)
            leads = _count(conn, f"SELECT COUNT(*) FROM leads WHERE segment_id IN ({marks})",
                           tuple(seg_ids))
            contacted = _count(
                conn,
                "SELECT COUNT(DISTINCT o.lead_id) FROM outbox o JOIN leads l "
                f"ON l.id = o.lead_id WHERE l.segment_id IN ({marks}) AND o.status = 'sent'",
                tuple(seg_ids))
        else:
            leads, contacted = 0, 0
        replies = _count(
            conn, "SELECT COUNT(*) FROM email_messages WHERE ai_category IS NOT NULL "
                  "AND ai_category != 'other'")
        meetings = _count(
            conn, "SELECT COUNT(*) FROM email_messages WHERE ai_category = 'meeting_booked'")
        interested = _count(
            conn, "SELECT COUNT(*) FROM email_messages WHERE ai_category = 'interested'")
    return {"projects": projects, "segments": segments, "leads": leads,
            "contacted": contacted, "replies": replies, "interested": interested,
            "meetings": meetings, "goal_conversions": meetings}


def per_segment_stats() -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT s.id, s.project_id, s.name, s.status, "
            "(SELECT COUNT(*) FROM leads l WHERE l.segment_id = s.id) AS lead_count, "
            "(SELECT COALESCE(AVG(l2.score), 0) FROM leads l2 WHERE l2.segment_id = s.id) "
            "AS avg_score, "
            "(SELECT COUNT(*) FROM outbox o JOIN leads l3 ON l3.id = o.lead_id "
            "WHERE l3.segment_id = s.id AND o.status = 'sent') AS sent_count, "
            "(SELECT COUNT(*) FROM outbox o2 JOIN leads l4 ON l4.id = o2.lead_id "
            "WHERE l4.segment_id = s.id AND o2.status = 'pending_approval') AS pending_count "
            "FROM segments s ORDER BY s.id DESC").fetchall()
    return [dict(r) for r in rows]


def search_usage_summary() -> dict:
    from ..search.router import provider_status
    return provider_status()


def analytics(project_id: int | None = None) -> dict:
    return {"funnel": funnel(project_id), "segments": per_segment_stats(),
            "search_usage": search_usage_summary()}

"""Segment CRUD + build-from-chat. Segments start as drafts and become
active via the approve step (status draft -> active)."""
from __future__ import annotations

from ._common import jdump, jload, now, parse_json, provider, rowdict

LIST_FIELDS = ("keywords", "positive_criteria", "negative_criteria", "example_clients")
SCALAR_FIELDS = ("name", "pain", "use_case", "decision_maker", "target_geo",
                 "target_company_size", "daily_limit_usd", "target_lead_count",
                 "max_rounds", "min_new_leads", "status")
DEFAULTS = {"target_lead_count": 50, "max_rounds": 5, "min_new_leads": 5,
            "daily_limit_usd": 0, "status": "draft"}


def _decode(row) -> dict | None:
    d = rowdict(row)
    if d is None:
        return None
    for f in LIST_FIELDS:
        d[f] = jload(d.get(f), [])
    return d


def create_segment(project_id: int, data: dict) -> dict:
    from app.db import get_conn
    vals = dict(DEFAULTS)
    for f in SCALAR_FIELDS + LIST_FIELDS:
        if data.get(f) is not None:
            vals[f] = data[f]
    ts = now()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO segments (project_id, name, pain, use_case, keywords, "
            "positive_criteria, negative_criteria, example_clients, decision_maker, "
            "target_geo, target_company_size, daily_limit_usd, target_lead_count, "
            "max_rounds, min_new_leads, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (project_id, vals.get("name", ""), vals.get("pain", ""), vals.get("use_case", ""),
             jdump(vals.get("keywords", [])), jdump(vals.get("positive_criteria", [])),
             jdump(vals.get("negative_criteria", [])), jdump(vals.get("example_clients", [])),
             vals.get("decision_maker", ""), vals.get("target_geo", ""),
             vals.get("target_company_size", ""), vals.get("daily_limit_usd", 0),
             vals.get("target_lead_count", 50), vals.get("max_rounds", 5),
             vals.get("min_new_leads", 5), vals.get("status", "draft"), ts, ts),
        )
        sid = cur.lastrowid
    return get_segment(sid)


def get_segment(segment_id: int) -> dict | None:
    from app.db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM segments WHERE id = ?", (segment_id,)).fetchone()
    return _decode(row)


def list_segments(project_id: int | None = None) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        if project_id is None:
            rows = conn.execute("SELECT * FROM segments ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM segments WHERE project_id = ? ORDER BY id DESC",
                (project_id,)).fetchall()
    return [_decode(r) for r in rows]


def update_segment(segment_id: int, data: dict) -> dict | None:
    from app.db import get_conn
    updates = {}
    for f in SCALAR_FIELDS:
        if data.get(f) is not None:
            updates[f] = data[f]
    for f in LIST_FIELDS:
        if data.get(f) is not None:
            updates[f] = jdump(data[f])
    if not updates:
        return get_segment(segment_id)
    updates["updated_at"] = now()
    set_sql = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        conn.execute(f"UPDATE segments SET {set_sql} WHERE id = ?",
                     (*updates.values(), segment_id))
    return get_segment(segment_id)


def delete_segment(segment_id: int) -> bool:
    from app.db import get_conn
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM segments WHERE id = ?", (segment_id,))
    return cur.rowcount > 0


def approve_segment(segment_id: int) -> dict | None:
    return update_segment(segment_id, {"status": "active"})


def segment_from_provider_data(data: dict) -> dict:
    """Normalise a provider segment proposal into create_segment fields."""
    out = {
        "name": data.get("name", ""),
        "pain": data.get("pain", ""),
        "use_case": data.get("use_case", ""),
        "keywords": data.get("keywords") or [],
        "positive_criteria": data.get("positive_criteria") or data.get("criteria") or [],
        "negative_criteria": data.get("negative_criteria") or [],
        "example_clients": data.get("example_clients") or [],
        "decision_maker": data.get("decision_maker", ""),
        "target_geo": data.get("target_geo") or data.get("geo", ""),
        "target_company_size": data.get("target_company_size") or data.get("company_size", ""),
    }
    for f in ("target_lead_count", "max_rounds", "min_new_leads", "daily_limit_usd"):
        if isinstance(data.get(f), (int, float)):
            out[f] = data[f]
    return out


def build_segment_from_chat(project_id: int, messages: list[dict], prov=None) -> dict:
    """Ask the provider to turn a chat transcript into a structured segment;
    stores it as a DRAFT segment for the approve/edit flow."""
    prov = prov or provider()
    transcript = "\n".join(
        f"{m.get('role', 'user')}: {m.get('content', '')}" for m in messages or []
    )
    prompt = (
        "You are a GTM strategist. From the conversation below, build ONE target "
        "segment. Return ONLY a JSON segment object with keys: name, pain, "
        "use_case, keywords (list), positive_criteria (list), negative_criteria "
        "(list), example_clients (list), decision_maker, target_geo, "
        "target_company_size.\n\nConversation:\n" + transcript
    )
    raw = prov.chat([{"role": "user", "content": prompt}], json_mode=True)
    data = parse_json(raw) or {}
    fields = segment_from_provider_data(data)
    if not fields["name"]:
        fields["name"] = "Untitled segment"
    fields["status"] = "draft"
    segment = create_segment(project_id, fields)
    return {"segment": segment, "raw": raw}

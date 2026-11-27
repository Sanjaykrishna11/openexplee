"""GTM chat: sessions + messages persisted in chat_sessions/chat_messages.

post_message runs the provider with project + segment context. When the
provider reply parses as a segment proposal JSON, it is stored as a DRAFT
segment and returned in the message meta so the UI can offer Approve/Edit.
"""
from __future__ import annotations

from ._common import jdump, jload, now, parse_json, provider, rowdict


def create_session(project_id: int | None, segment_id: int | None = None,
                   title: str = "") -> dict:
    from app.db import get_conn
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO chat_sessions (project_id, segment_id, title, created_at) "
            "VALUES (?, ?, ?, ?)",
            (project_id, segment_id, title or "GTM chat", now()),
        )
        sid = cur.lastrowid
    return get_session(sid)


def get_session(session_id: int) -> dict | None:
    from app.db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
    return rowdict(row)


def list_sessions(project_id: int | None = None) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        if project_id is None:
            rows = conn.execute("SELECT * FROM chat_sessions ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM chat_sessions WHERE project_id = ? ORDER BY id DESC",
                (project_id,)).fetchall()
    return [dict(r) for r in rows]


def list_messages(session_id: int) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["meta"] = jload(d.get("meta"), {})
        out.append(d)
    return out


def _add_message(session_id: int, role: str, content: str, meta: dict | None = None) -> dict:
    from app.db import get_conn
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO chat_messages (session_id, role, content, meta, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (session_id, role, content, jdump(meta or {}), now()),
        )
        mid = cur.lastrowid
        row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (mid,)).fetchone()
    d = dict(row)
    d["meta"] = jload(d.get("meta"), {})
    return d


def post_message(session_id: int, content: str, prov=None) -> dict:
    """Persist the user message, run the provider, persist the reply.

    Returns {"user_message", "assistant_message", "segment_proposal"?}.
    """
    from . import projects as projects_mod
    from . import segments as segments_mod

    prov = prov or provider()
    session = get_session(session_id)
    if session is None:
        raise ValueError(f"chat session {session_id} not found")
    user_msg = _add_message(session_id, "user", content)

    history = list_messages(session_id)
    context_parts = []
    project = None
    if session.get("project_id"):
        project = projects_mod.get_project(session["project_id"])
        if project:
            context_parts.append(
                f"Project: {project.get('name')} — {project.get('description', '')} "
                f"(website: {project.get('website_url', '')})"
            )
    if session.get("segment_id"):
        seg = segments_mod.get_segment(session["segment_id"])
        if seg:
            context_parts.append(f"Current segment: {seg.get('name')} — pain: {seg.get('pain')}")

    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in history[-12:])
    prompt = (
        "You are the OpenExplee GTM assistant helping define a go-to-market "
        "segment for this project. If the conversation now contains enough "
        "detail to define a segment, return ONLY a JSON segment object with "
        "keys: name, pain, use_case, keywords (list), positive_criteria (list), "
        "negative_criteria (list), example_clients (list), decision_maker, "
        "target_geo, target_company_size. Otherwise reply with a short helpful "
        "question in plain text.\n\n"
        + ("\n".join(context_parts) + "\n\n" if context_parts else "")
        + "Conversation:\n" + transcript
    )
    raw = prov.chat([{"role": "user", "content": prompt}], json_mode=True)

    meta: dict = {}
    proposal = parse_json(raw)
    segment = None
    if proposal and (proposal.get("name") or proposal.get("keywords") or proposal.get("pain")):
        fields = segments_mod.segment_from_provider_data(proposal)
        fields["status"] = "draft"
        if session.get("project_id"):
            segment = segments_mod.create_segment(session["project_id"], fields)
            meta = {"segment_proposal": proposal, "segment_id": segment["id"],
                    "segment_status": "draft"}
            reply_text = (
                f"I drafted a segment: '{segment['name']}'. Review it and use "
                "Approve to activate it, or Edit to adjust the criteria first."
            )
        else:
            meta = {"segment_proposal": proposal}
            reply_text = "Here is a segment proposal — attach this chat to a project to save it."
    else:
        # Not a segment proposal: get a plain-text reply for the user.
        try:
            reply_text = prov.chat([{"role": "user", "content": prompt}], json_mode=False)
        except Exception:  # noqa: BLE001
            reply_text = raw
    assistant_msg = _add_message(session_id, "assistant", reply_text, meta)
    out = {"user_message": user_msg, "assistant_message": assistant_msg}
    if segment is not None:
        out["segment_proposal"] = segment
    elif meta.get("segment_proposal"):
        out["segment_proposal"] = meta["segment_proposal"]
    return out

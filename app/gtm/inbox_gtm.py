"""GTM inbox: classify stored email_messages as outreach replies using the
provider (SalesGPT-style stages + intent category), and list the results."""
from __future__ import annotations

from ._common import jload, parse_json, provider

REPLY_CATEGORIES = ("interested", "meeting_booked", "objection", "not_interested",
                    "unsubscribe", "out_of_office", "referral", "other")

# SalesGPT-style conversation stage label per reply category (Feat-7).
STAGE_BY_CATEGORY = {
    "interested": "Evaluating — interested",
    "meeting_booked": "Close — meeting booked",
    "objection": "Objection handling",
    "not_interested": "End — not interested",
    "unsubscribe": "End — unsubscribed",
    "out_of_office": "Paused — out of office",
    "referral": "Referred — new contact",
    "other": "Unclassified",
}


def classify_message(message_id: int, prov=None) -> dict | None:
    from app.db import get_conn
    prov = prov or provider()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM email_messages WHERE id = ?",
                           (message_id,)).fetchone()
    if row is None:
        return None
    msg = dict(row)
    prompt = (
        "Classify this email reply (reply classification). Return ONLY JSON "
        "{\"category\": one of interested|meeting_booked|objection|not_interested|"
        "unsubscribe|out_of_office|referral|other, \"stage\": conversation stage, "
        "\"confidence\": 0-1, \"summary\": one line}.\n"
        f"Subject: {msg.get('subject', '')}\nFrom: {msg.get('from_addr', '')}\n"
        f"Body: {(msg.get('body_text') or msg.get('snippet') or '')[:2000]}"
    )
    try:
        data = parse_json(prov.chat([{"role": "user", "content": prompt}], json_mode=True)) or {}
    except Exception:  # noqa: BLE001
        data = {}
    category = data.get("category") if data.get("category") in REPLY_CATEGORIES else "other"
    summary = str(data.get("summary") or data.get("reason") or "")[:500]
    with get_conn() as conn:
        conn.execute(
            "UPDATE email_messages SET ai_category = ?, ai_summary = ? WHERE id = ?",
            (category, summary, message_id),
        )
        row = conn.execute("SELECT * FROM email_messages WHERE id = ?",
                           (message_id,)).fetchone()
    out = dict(row)
    out["stage"] = data.get("stage", "")
    out["stage_label"] = STAGE_BY_CATEGORY.get(category, "Unclassified")
    out["confidence"] = data.get("confidence")
    return out


def classify_pending(limit: int = 25) -> dict:
    """Classify stored messages that have no ai_category yet (heartbeat step 1).
    Returns counts, flagging likely replies (interested/meeting) first."""
    from app.db import get_conn
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id FROM email_messages WHERE ai_category IS NULL ORDER BY id ASC LIMIT ?",
            (limit,)).fetchall()
    classified, flagged = 0, []
    for r in rows:
        res = classify_message(r["id"])
        if res is not None:
            classified += 1
            if res.get("ai_category") in ("interested", "meeting_booked"):
                flagged.append(res["id"])
    return {"classified": classified, "flagged_reply_ids": flagged}


def list_classified(category: str | None = None, limit: int = 100) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        if category:
            rows = conn.execute(
                "SELECT * FROM email_messages WHERE ai_category = ? ORDER BY id DESC LIMIT ?",
                (category, limit)).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM email_messages WHERE ai_category IS NOT NULL "
                "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["to_addrs"] = jload(d.get("to_addrs"), [])
        d["stage_label"] = STAGE_BY_CATEGORY.get(d.get("ai_category"), "Unclassified")
        out.append(d)
    return out

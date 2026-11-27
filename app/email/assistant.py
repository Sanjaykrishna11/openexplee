"""AI email assistant: thread summaries, reply drafts, action-item
extraction and reply classification.

Approval-first: draft_reply only ever creates an email_drafts row with
status 'pending_approval'. Sending happens exclusively in approve_draft().

Memory integration is best-effort: app.memory.service is imported lazily and
any absence/failure simply means the feature proceeds without memory.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..db import get_conn
from . import workspace
from .accounts import account_with_password
from .send import send_message

CATEGORIES = ("interested", "objection", "question", "spam", "other")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _provider():
    try:
        from ..providers.registry import get_provider
        return get_provider()
    except Exception:
        from ..providers.mock import MockProvider
        return MockProvider()


def _chat_json(prompt: str) -> dict:
    """Call the provider in json_mode and parse a JSON object; {} on failure."""
    try:
        raw = _provider().chat(
            [{"role": "user", "content": prompt}], json_mode=True)
    except Exception:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        start = str(raw).find("{")
        end = str(raw).rfind("}")
        if start >= 0 and end > start:
            parsed = json.loads(str(raw)[start:end + 1])
            return parsed if isinstance(parsed, dict) else {}
    except (ValueError, TypeError):
        pass
    return {}


def _chat_text(prompt: str) -> str:
    try:
        return str(_provider().chat([{"role": "user", "content": prompt}]))
    except Exception:
        return ""


# ------------------------------------------------------------- memory glue
def _memory_write(scope: str, title: str, content: str, kind: str = "note") -> None:
    try:
        from ..memory import service as mem
    except Exception:
        return
    for fn_name in ("remember", "write_memory", "add_memory", "store_memory",
                    "create_memory", "save_memory"):
        fn = getattr(mem, fn_name, None)
        if fn is None:
            continue
        try:
            fn(scope=scope, title=title, content=content, kind=kind,
               source="email-assistant")
            return
        except TypeError:
            try:
                fn(scope, title, content)
                return
            except Exception:
                continue
        except Exception:
            continue


def _memory_recall(query: str, scopes: tuple[str, ...] = ("business", "website"),
                   limit: int = 5) -> list[str]:
    try:
        from ..memory import service as mem
    except Exception:
        return []
    out: list[str] = []
    for fn_name in ("recall", "search_memories", "search", "query_memories"):
        fn = getattr(mem, fn_name, None)
        if fn is None:
            continue
        for scope in scopes:
            try:
                results = fn(query, scope=scope, limit=limit)
            except TypeError:
                try:
                    results = fn(query)
                except Exception:
                    results = None
            except Exception:
                results = None
            for item in results or []:
                if isinstance(item, dict):
                    text = item.get("content") or item.get("title") or ""
                else:
                    text = str(item)
                if text:
                    out.append(str(text))
        if out:
            break
    return out[:limit]


def _thread_text(messages: list[dict], max_chars: int = 6000) -> str:
    parts = []
    for m in messages:
        parts.append(
            f"From: {m.get('from_addr', '')}\nSubject: {m.get('subject', '')}\n"
            f"Date: {m.get('date', '')}\n{(m.get('body_text') or '')[:1500]}"
        )
    return "\n\n---\n\n".join(parts)[:max_chars]


# --------------------------------------------------------------- summaries
def summarize_thread(thread_key: str, user_id: int | None = None) -> str:
    """Summarize a thread, store ai_summary on its messages, remember it."""
    messages = workspace.get_thread(thread_key, user_id=user_id)
    if not messages:
        raise LookupError(f"Thread {thread_key} not found")
    prompt = (
        "Summarize this email thread in 2-4 sentences: who wants what, the "
        "current status, and any open questions or deadlines.\n\n"
        + _thread_text(messages)
    )
    summary = _chat_text(prompt).strip()
    if not summary:
        summary = (messages[-1].get("snippet") or "")[:300]
    with get_conn() as conn:
        conn.execute(
            "UPDATE email_messages SET ai_summary = ? WHERE thread_key = ?",
            (summary, thread_key),
        )
    subject = messages[0].get("subject") or thread_key
    _memory_write("email", f"Thread summary: {subject}", summary, kind="summary")
    return summary


# ------------------------------------------------------------------ drafts
def create_draft(account_id: int | None, to_addrs, subject: str, body: str,
                 cc_addrs=None, in_reply_to: str | None = None,
                 status: str = "draft", created_by: str = "user") -> dict:
    now = _now()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO email_drafts (account_id, to_addrs, cc_addrs, subject, "
            "body, in_reply_to, status, created_by, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                account_id,
                json.dumps(to_addrs if isinstance(to_addrs, list) else [to_addrs]),
                json.dumps(cc_addrs or []),
                subject or "", body or "", in_reply_to, status, created_by,
                now, now,
            ),
        )
        draft_id = cur.lastrowid
        row = conn.execute("SELECT * FROM email_drafts WHERE id = ?",
                           (draft_id,)).fetchone()
    return _draft_to_dict(row)


def _draft_to_dict(row) -> dict:
    d = dict(row)
    for key in ("to_addrs", "cc_addrs"):
        try:
            d[key] = json.loads(d.get(key) or "[]")
        except (ValueError, TypeError):
            d[key] = []
    return d


def list_drafts(user_id: int | None = None, status: str | None = None) -> list[dict]:
    where = []
    params: list = []
    if user_id is not None:
        where.append("account_id IN (SELECT id FROM email_accounts WHERE user_id = ?)")
        params.append(user_id)
    if status:
        where.append("status = ?")
        params.append(status)
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM email_drafts{where_sql} ORDER BY id DESC", params
        ).fetchall()
    return [_draft_to_dict(r) for r in rows]


def get_draft(draft_id: int) -> dict | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM email_drafts WHERE id = ?",
                           (draft_id,)).fetchone()
    return _draft_to_dict(row) if row else None


def draft_reply(message_id: int, tone: str = "professional",
                user_id: int | None = None) -> dict:
    """Draft a reply with the provider; stored as pending_approval, NOT sent."""
    original = workspace.get_message(message_id, user_id=user_id, mark_read=False)
    if original is None:
        raise LookupError(f"Message {message_id} not found")
    thread = workspace.get_thread(original.get("thread_key") or "",
                                  user_id=user_id)
    memories = _memory_recall(
        f"{original.get('subject', '')} {original.get('from_addr', '')}",
        scopes=("business", "website", "email"),
    )
    contact_ctx = ""
    sender = original.get("from_addr") or ""
    with get_conn() as conn:
        contact = conn.execute(
            "SELECT name, company, role, notes FROM contacts WHERE email LIKE ? "
            "LIMIT 1",
            (f"%{sender.split('<')[-1].strip('> ')}%",),
        ).fetchone() if sender else None
    if contact:
        contact_ctx = (f"Known contact: {contact['name'] or ''} "
                       f"({contact['company'] or ''}, {contact['role'] or ''}). "
                       f"Notes: {contact['notes'] or ''}")
    prompt = (
        f"Draft a reply email in a {tone} tone. Use the thread context, any "
        "business context, and contact history. Respond with JSON containing "
        "\"subject\" and \"body\".\n\n"
        f"Business context:\n{chr(10).join(memories) or '(none)'}\n\n"
        f"{contact_ctx}\n\n"
        f"Thread:\n{_thread_text(thread or [original])}"
    )
    data = _chat_json(prompt)
    body = (data.get("body") or "").strip()
    subject = (data.get("subject") or "").strip()
    if not body:
        body = _chat_text(prompt).strip()
    if not subject:
        subj = original.get("subject") or ""
        subject = subj if subj.lower().startswith("re:") else f"Re: {subj}"
    recipient = sender
    # Prefer the bare address when From is 'Name <addr>'.
    if "<" in sender and ">" in sender:
        recipient = sender.split("<")[-1].split(">")[0].strip() or sender
    return create_draft(
        account_id=original.get("account_id"),
        to_addrs=[recipient] if recipient else [],
        subject=subject,
        body=body,
        in_reply_to=original.get("message_id"),
        status="pending_approval",
        created_by="agent",
    )


def approve_draft(draft_id: int, user_id: int | None = None) -> dict:
    """Approve AND send a draft. This is the only path that sends agent mail."""
    draft = get_draft(draft_id)
    if draft is None:
        raise LookupError(f"Draft {draft_id} not found")
    if draft["status"] == "sent":
        raise ValueError("Draft already sent")
    account_id = draft.get("account_id")
    if not account_id and user_id is not None:
        from .accounts import get_default_account
        acct = get_default_account(user_id)
        account_id = acct.get("id") if acct else None
    acct = account_with_password(account_id, user_id) if account_id else None
    if acct is None:
        raise LookupError("No email account available to send this draft")
    with get_conn() as conn:
        conn.execute(
            "UPDATE email_drafts SET status = 'approved', updated_at = ? WHERE id = ?",
            (_now(), draft_id),
        )
    message_id = send_message(
        acct,
        to=draft.get("to_addrs") or [],
        cc=draft.get("cc_addrs") or [],
        subject=draft.get("subject") or "",
        body_text=draft.get("body") or "",
        in_reply_to=draft.get("in_reply_to"),
        references=draft.get("in_reply_to"),
    )
    with get_conn() as conn:
        conn.execute(
            "UPDATE email_drafts SET status = 'sent', updated_at = ? WHERE id = ?",
            (_now(), draft_id),
        )
    out = get_draft(draft_id)
    out["sent_message_id"] = message_id
    return out


def reject_draft(draft_id: int) -> dict:
    draft = get_draft(draft_id)
    if draft is None:
        raise LookupError(f"Draft {draft_id} not found")
    if draft["status"] == "sent":
        raise ValueError("Cannot reject a draft that was already sent")
    with get_conn() as conn:
        conn.execute(
            "UPDATE email_drafts SET status = 'rejected', updated_at = ? WHERE id = ?",
            (_now(), draft_id),
        )
    return get_draft(draft_id)


# ------------------------------------------------------- extract & classify
def extract_action_items(message_id: int, user_id: int | None = None) -> dict:
    """Return {names, deadlines, requests} extracted from a message."""
    msg = workspace.get_message(message_id, user_id=user_id, mark_read=False)
    if msg is None:
        raise LookupError(f"Message {message_id} not found")
    prompt = (
        "Extract action items from this email. Respond with JSON: "
        "{\"names\": [people mentioned], \"deadlines\": [dates/deadlines as "
        "strings], \"requests\": [things being asked for]}.\n\n"
        f"Subject: {msg.get('subject', '')}\nFrom: {msg.get('from_addr', '')}\n\n"
        f"{(msg.get('body_text') or '')[:4000]}"
    )
    data = _chat_json(prompt)

    def _list(key: str) -> list:
        value = data.get(key)
        if isinstance(value, list):
            return [str(v) for v in value]
        if value:
            return [str(value)]
        return []

    names = _list("names")
    if not names and isinstance(data.get("contacts"), list):
        for c in data["contacts"]:
            if isinstance(c, dict) and c.get("name"):
                names.append(str(c["name"]))
            elif isinstance(c, str):
                names.append(c)
    return {
        "names": names,
        "deadlines": _list("deadlines"),
        "requests": _list("requests"),
    }


def classify_message(message_id: int, user_id: int | None = None) -> str:
    """Classify into interested/objection/question/spam/other; store + return."""
    msg = workspace.get_message(message_id, user_id=user_id, mark_read=False)
    if msg is None:
        raise LookupError(f"Message {message_id} not found")
    prompt = (
        "Classify this email reply into exactly one category: interested, "
        "objection, question, spam, or other. Respond with JSON "
        "{\"category\": \"...\"}.\n\n"
        f"Subject: {msg.get('subject', '')}\nFrom: {msg.get('from_addr', '')}\n\n"
        f"{(msg.get('body_text') or msg.get('snippet') or '')[:3000]}"
    )
    data = _chat_json(prompt)
    category = str(data.get("category") or "other").strip().lower()
    if category not in CATEGORIES:
        category = "other"
    with get_conn() as conn:
        conn.execute(
            "UPDATE email_messages SET ai_category = ? WHERE id = ?",
            (category, message_id),
        )
    return category

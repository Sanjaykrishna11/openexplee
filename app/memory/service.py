"""Higher-level memory helpers that agents and APIs use.

Thin layer over MemoryStore plus contact upserts into the `contacts` table.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from app.db import get_conn
from app.memory.store import MemoryStore


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _store() -> MemoryStore:
    return MemoryStore()


# ------------------------------------------------------------- business facts
def remember_business_fact(
    title: str,
    content: str,
    owner: str = "default",
    agent: str = "gtm",
    source: str = "",
) -> int:
    """Store a durable fact about the user's business (scope='business')."""
    return _store().add(
        scope="business",
        owner=owner,
        agent=agent,
        kind="fact",
        title=title,
        content=content,
        source=source,
    )


# -------------------------------------------------------------- email threads
def remember_email_thread(
    thread_key: str,
    summary: str,
    participants,
    owner: str = "default",
    agent: str = "handler",
) -> int:
    """Store a summary of an email thread (scope='email', kind='thread')."""
    if isinstance(participants, (list, tuple)):
        who = ", ".join(str(p) for p in participants)
    else:
        who = str(participants or "")
    content = summary.strip()
    if who:
        content = f"{content}\n\nParticipants: {who}"
    return _store().add(
        scope="email",
        owner=owner,
        agent=agent,
        kind="thread",
        title=f"Thread {thread_key}",
        content=content,
        source=f"thread:{thread_key}",
    )


# ------------------------------------------------------------ context recall
def recall_for_context(
    query: str,
    scopes: list[str] | None = None,
    limit: int = 10,
    owner: str | None = None,
) -> str:
    """Search memories and build a compact context string for an LLM prompt."""
    store = _store()
    scopes = scopes or ["business", "long", "user_pref", "email", "contact", "website"]
    per_scope = max(1, limit // max(1, len(scopes)))
    lines: list[str] = []
    seen: set[int] = set()
    for scope in scopes:
        for hit in store.search(query, scope=scope, limit=per_scope):
            if hit["id"] in seen:
                continue
            if owner is not None and hit.get("owner") not in (owner, ""):
                continue
            seen.add(hit["id"])
            content = (hit.get("content") or "").strip().replace("\n", " ")
            if len(content) > 400:
                content = content[:400] + "…"
            lines.append(
                f"- [{hit.get('scope')}/{hit.get('kind')}] {hit.get('title')}: {content}"
            )
            if len(lines) >= limit:
                break
        if len(lines) >= limit:
            break
    if not lines:
        return ""
    return "Relevant memory:\n" + "\n".join(lines)


# ------------------------------------------------------------------ contacts
def save_contact_memory(contact: dict) -> int:
    """Upsert a contact into the contacts table (by email, else name+company)
    and store a matching scope='contact' memory. Returns the contact id."""
    name = (contact.get("name") or "").strip()
    email = (contact.get("email") or "").strip()
    company = (contact.get("company") or "").strip()
    role = (contact.get("role") or "").strip()
    notes = (contact.get("notes") or "").strip()
    now = _now()
    contact_id: int | None = None
    with get_conn() as conn:
        existing = None
        if email:
            existing = conn.execute(
                "SELECT id FROM contacts WHERE lower(email) = lower(?)", (email,)
            ).fetchone()
        if existing is None and name:
            existing = conn.execute(
                "SELECT id FROM contacts WHERE name = ? AND company = ?",
                (name, company),
            ).fetchone()
        if existing:
            contact_id = int(existing["id"])
            conn.execute(
                """
                UPDATE contacts SET name = ?, email = ?, company = ?, role = ?,
                    notes = ?, updated_at = ? WHERE id = ?
                """,
                (name, email, company, role, notes, now, contact_id),
            )
        else:
            cur = conn.execute(
                """
                INSERT INTO contacts (name, email, company, role, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (name, email, company, role, notes, now, now),
            )
            contact_id = int(cur.lastrowid)
        conn.commit()

    title = name or email or f"Contact #{contact_id}"
    details = {
        "contact_id": contact_id,
        "name": name,
        "email": email,
        "company": company,
        "role": role,
        "notes": notes,
    }
    _store().add(
        scope="contact",
        owner=email or name,
        agent="scout",
        kind="contact",
        title=title,
        content=json.dumps(details, ensure_ascii=False),
        source="save_contact_memory",
    )
    return contact_id

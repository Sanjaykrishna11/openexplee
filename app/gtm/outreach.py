"""Outreach: sequences, approval-gated outbox, sending, and the heartbeat.

Heartbeat priority (Sellbird pattern, reimplemented): 1) handle replies,
2) send approved due items, 3) create drafts (build outbox for sequences
that have none). Sending goes through Lane 3's email module when importable;
otherwise the failure is reported clearly and items stay approved.
"""
from __future__ import annotations

from ._common import jload, now, parse_json, provider, rowdict


# ------------------------------------------------------------------ sequences
def _decode_seq(row) -> dict | None:
    d = rowdict(row)
    if d is None:
        return None
    d["steps"] = jload(d.get("steps"), [])
    return d


def create_sequence(segment_id: int, name: str, steps: list[dict],
                    status: str = "active") -> dict:
    from app.db import get_conn
    import json
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO outreach_sequences (segment_id, name, status, steps, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (segment_id, name, status, json.dumps(steps, default=str), now()),
        )
        sid = cur.lastrowid
    return get_sequence(sid)


def get_sequence(sequence_id: int) -> dict | None:
    from app.db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM outreach_sequences WHERE id = ?",
                           (sequence_id,)).fetchone()
    return _decode_seq(row)


def list_sequences(segment_id: int | None = None) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        if segment_id is None:
            rows = conn.execute("SELECT * FROM outreach_sequences ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM outreach_sequences WHERE segment_id = ? ORDER BY id DESC",
                (segment_id,)).fetchall()
    return [_decode_seq(r) for r in rows]


def update_sequence(sequence_id: int, data: dict) -> dict | None:
    from app.db import get_conn
    import json
    updates = {}
    if data.get("name") is not None:
        updates["name"] = data["name"]
    if data.get("status") is not None:
        updates["status"] = data["status"]
    if data.get("steps") is not None:
        updates["steps"] = json.dumps(data["steps"], default=str)
    if not updates:
        return get_sequence(sequence_id)
    set_sql = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        conn.execute(f"UPDATE outreach_sequences SET {set_sql} WHERE id = ?",
                     (*updates.values(), sequence_id))
    return get_sequence(sequence_id)


def delete_sequence(sequence_id: int) -> bool:
    from app.db import get_conn
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM outreach_sequences WHERE id = ?", (sequence_id,))
    return cur.rowcount > 0


def generate_sequence(segment_id: int, prov=None) -> dict:
    """Generate a 3-step sequence via the provider and store it."""
    from . import projects as projects_mod
    from . import segments as segments_mod
    prov = prov or provider()
    segment = segments_mod.get_segment(segment_id)
    if segment is None:
        raise ValueError(f"segment {segment_id} not found")
    project = projects_mod.get_project(segment["project_id"]) if segment.get("project_id") else None
    goal = None
    profile = None
    if project is not None:
        profile = project.get("research_profile") or None
        try:
            from . import goal as goal_mod
            goal = goal_mod.get_goal(project["id"])
        except Exception:  # noqa: BLE001 - goal is prompt context, never fatal
            goal = None
    goal_line = ""
    if goal:
        goal_line = (f"\nProject goal: {goal.get('goal_type', '')} — "
                     f"{goal.get('goal_text', '')}"
                     + (f" ({goal.get('link')})" if goal.get("link") else "")
                     + " — every step should move the reader toward this goal.")
    profile_line = ""
    if isinstance(profile, dict) and profile:
        profile_line = (
            f"\nSender research profile: summary: {profile.get('summary', '')}; "
            f"ICP: {profile.get('icp', '')}; "
            f"services: {', '.join(str(s) for s in (profile.get('services') or []))}")
    prompt = (
        "Write a 3-step outreach email sequence for this segment. Return ONLY "
        "JSON {\"name\": str, \"steps\": [{\"delay_days\": int, \"subject\": str, "
        "\"body_template\": str}, ...]} — body templates may use {first_name} "
        "and {company} placeholders. This is an email sequence generation task.\n"
        f"Segment: {segment.get('name')} — pain: {segment.get('pain')}; "
        f"use_case: {segment.get('use_case')}\n"
        f"Sending project: {(project or {}).get('name', '')} — "
        f"{(project or {}).get('description', '')}"
        + goal_line + profile_line
    )
    steps: list[dict] = []
    name = f"Sequence — {segment.get('name', '')}"
    try:
        data = parse_json(prov.chat([{"role": "user", "content": prompt}], json_mode=True))
    except Exception:  # noqa: BLE001
        data = None
    if data and isinstance(data.get("steps"), list) and data["steps"]:
        steps = [{"delay_days": int(s.get("delay_days", i * 3)),
                  "subject": str(s.get("subject", "")),
                  "body_template": str(s.get("body_template") or s.get("body", ""))}
                 for i, s in enumerate(data["steps"]) if isinstance(s, dict)]
        if data.get("name"):
            name = str(data["name"])
    if not steps:
        # Fallback (incl. mock provider, which answers with a single draft):
        subject, body = "Quick idea for {company}", (
            "Hi {first_name},\n\nNoticed {company} might be dealing with "
            f"{segment.get('pain') or 'manual prospecting'}. We help with "
            f"{segment.get('use_case') or 'automating outreach'}.\n\nOpen to a short call?"
        )
        if data and (data.get("subject") or data.get("body")):
            subject = str(data.get("subject") or subject)
            body = str(data.get("body") or body)
        steps = [
            {"delay_days": 0, "subject": subject, "body_template": body},
            {"delay_days": 3, "subject": f"Re: {subject}",
             "body_template": "Hi {first_name}, just floating this back up — worth a look for {company}?"},
            {"delay_days": 7, "subject": "Should I close the loop?",
             "body_template": "Hi {first_name}, I'll close the loop for now — happy to reconnect if priorities change."},
        ]
    return create_sequence(segment_id, name, steps)


# --------------------------------------------------------------------- outbox
def _render(template: str, lead: dict) -> str:
    first = (lead.get("name") or "").split(" ")[0] if lead.get("kind") == "person" else "there"
    company = lead.get("company_name") or lead.get("name") or ""
    out = template or ""
    for key, val in (("{first_name}", first), ("{company}", company),
                     ("{name}", lead.get("name") or ""), ("{domain}", lead.get("domain") or "")):
        out = out.replace(key, val)
    return out


def build_outbox(sequence_id: int) -> dict:
    """Create pending_approval outbox rows (step 0) for segment leads that
    have an email address and no existing row for this sequence."""
    from app.db import get_conn
    from . import leads as leads_mod
    seq = get_sequence(sequence_id)
    if seq is None:
        raise ValueError(f"sequence {sequence_id} not found")
    steps = seq.get("steps") or []
    if not steps:
        return {"sequence_id": sequence_id, "created": 0, "skipped_no_email": 0,
                "note": "sequence has no steps"}
    step = steps[0]
    leads = leads_mod.list_leads(segment_id=seq["segment_id"])
    created, skipped = 0, 0
    ts = now()
    with get_conn() as conn:
        for lead in leads:
            if not lead.get("email"):
                skipped += 1
                continue
            exists = conn.execute(
                "SELECT id FROM outbox WHERE lead_id = ? AND sequence_id = ? AND step_index = 0",
                (lead["id"], sequence_id)).fetchone()
            if exists:
                continue
            conn.execute(
                "INSERT INTO outbox (lead_id, sequence_id, step_index, to_addr, subject, "
                "body, status, scheduled_at, sent_at, created_at) "
                "VALUES (?, ?, 0, ?, ?, ?, 'pending_approval', ?, NULL, ?)",
                (lead["id"], sequence_id, lead["email"],
                 _render(step.get("subject", ""), lead),
                 _render(step.get("body_template", ""), lead), ts, ts),
            )
            created += 1
    return {"sequence_id": sequence_id, "created": created, "skipped_no_email": skipped}


def list_outbox(status: str | None = None, sequence_id: int | None = None) -> list[dict]:
    from app.db import get_conn
    sql = "SELECT * FROM outbox"
    clauses, params = [], []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if sequence_id is not None:
        clauses.append("sequence_id = ?")
        params.append(sequence_id)
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def _set_outbox_status(outbox_id: int, status: str) -> dict | None:
    from app.db import get_conn
    with get_conn() as conn:
        conn.execute("UPDATE outbox SET status = ? WHERE id = ?", (status, outbox_id))
        row = conn.execute("SELECT * FROM outbox WHERE id = ?", (outbox_id,)).fetchone()
    return rowdict(row)


def approve_outbox(outbox_id: int) -> dict | None:
    return _set_outbox_status(outbox_id, "approved")


def reject_outbox(outbox_id: int) -> dict | None:
    return _set_outbox_status(outbox_id, "skipped")


def _outbox_project(item: dict) -> tuple[int | None, int | None]:
    """Resolve an outbox item's (project_id, user_id) via
    sequence -> segment -> project. (None, None) when the chain is broken."""
    from app.db import get_conn
    with get_conn() as conn:
        row = conn.execute(
            "SELECT p.id AS project_id, p.user_id AS user_id FROM outbox o "
            "LEFT JOIN outreach_sequences s ON s.id = o.sequence_id "
            "LEFT JOIN segments seg ON seg.id = s.segment_id "
            "LEFT JOIN projects p ON p.id = seg.project_id WHERE o.id = ?",
            (item["id"],)).fetchone()
    if row is None:
        return None, None
    return row["project_id"], row["user_id"]


def send_approved(limit: int = 50) -> dict:
    """Send approved, due outbox items via Lane 3 (app.email) when importable.

    Lane 3 contract attempts, in order: app.email.send.send_email(...) /
    .send_message(...) / app.email.service equivalents. When no sender is
    available the error is reported in the summary and rows stay 'approved'
    (nothing is silently dropped or fake-sent).

    The sending account is resolved PER ITEM from the item's project
    (outbox -> sequence -> segment -> project): an account bound to that
    project wins, otherwise the project owner's default account is used.
    Items whose project owner has no resolvable account stay 'approved'
    and are counted in the summary with an error note.
    """
    from app.db import get_conn
    ts = now()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM outbox WHERE status = 'approved' AND "
            "(scheduled_at IS NULL OR scheduled_at <= ?) ORDER BY id ASC LIMIT ?",
            (ts, limit)).fetchall()
    items = [dict(r) for r in rows]
    if not items:
        return {"sent": 0, "failed": 0, "pending": 0, "note": "no approved due items"}
    send_fn = None
    try:
        import importlib
        for mod_name in ("app.email.send", "app.email.service", "app.email"):
            try:
                mod = importlib.import_module(mod_name)
            except Exception:  # noqa: BLE001
                continue
            for fn_name in ("send_email", "send_message", "send"):
                fn = getattr(mod, fn_name, None)
                if callable(fn):
                    send_fn = fn
                    break
            if send_fn:
                break
    except Exception:  # noqa: BLE001
        send_fn = None
    if send_fn is None:
        return {"sent": 0, "failed": 0, "pending": len(items),
                "error": "Lane 3 email sender (app.email.send) not available yet; "
                         "items remain approved and unsent"}
    try:
        from app.email import accounts as accounts_mod
    except Exception:  # noqa: BLE001
        accounts_mod = None
    account_cache: dict = {}

    def _account_for(item: dict):
        project_id, user_id = _outbox_project(item)
        key = (user_id, project_id)
        if key not in account_cache:
            acct = None
            if accounts_mod is not None and user_id is not None:
                try:
                    acct = accounts_mod.resolve_account_for_project(user_id, project_id)
                except Exception:  # noqa: BLE001
                    acct = None
            account_cache[key] = acct
        return account_cache[key]

    sent, failed, no_account = 0, 0, 0
    for item in items:
        account = _account_for(item)
        if account is None:
            # Graceful degradation: no project-bound or default account —
            # the item stays approved for a later run.
            no_account += 1
            continue
        try:
            try:
                send_fn(account=account, to=item["to_addr"], subject=item["subject"],
                        body=item["body"])
            except TypeError:
                send_fn(account, item["to_addr"], item["subject"], item["body"])
            with get_conn() as conn:
                conn.execute("UPDATE outbox SET status = 'sent', sent_at = ? WHERE id = ?",
                             (now(), item["id"]))
            sent += 1
        except Exception:  # noqa: BLE001
            with get_conn() as conn:
                conn.execute("UPDATE outbox SET status = 'failed' WHERE id = ?",
                             (item["id"],))
            failed += 1
    result = {"sent": sent, "failed": failed, "pending": no_account}
    if no_account:
        result["error"] = (
            f"{no_account} approved item(s) have no email account for their "
            "project (none bound and no default); they remain approved")
    return result


def heartbeat() -> dict:
    """15-minute loop, strict priority: replies > send approved > drafts."""
    from . import inbox_gtm
    summary: dict = {"replies": {}, "send": {}, "drafts": {}}
    # 1) Replies first: classify any unclassified inbox messages.
    try:
        summary["replies"] = inbox_gtm.classify_pending(limit=25)
    except Exception as exc:  # noqa: BLE001
        summary["replies"] = {"error": str(exc)}
    # 2) Send approved, due outbox items.
    try:
        summary["send"] = send_approved()
    except Exception as exc:  # noqa: BLE001
        summary["send"] = {"error": str(exc)}
    # 3) Create drafts: build outbox for active sequences that have none.
    drafts_created = 0
    try:
        for seq in list_sequences():
            if seq.get("status") not in ("active", None):
                continue
            existing = list_outbox(sequence_id=seq["id"])
            if not existing:
                res = build_outbox(seq["id"])
                drafts_created += res.get("created", 0)
        summary["drafts"] = {"created": drafts_created}
    except Exception as exc:  # noqa: BLE001
        summary["drafts"] = {"error": str(exc)}
    return summary

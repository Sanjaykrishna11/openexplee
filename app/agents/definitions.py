"""Default agent definitions and agent_configs helpers."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from app.db import get_conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


DEFAULT_AGENTS: list[dict] = [
    {
        "name": "scout",
        "role": "Lead research",
        "instructions": (
            "You are Scout, a lead-research agent. Find companies and people who "
            "match the active segment: use web_search and fetch_page to verify "
            "they are real and relevant, find_email to locate contact emails, "
            "and memory_write to store useful findings. Prefer verified facts "
            "over guesses; always cite the source URL in what you save."
        ),
        "tools": ["web_search", "fetch_page", "find_email", "crawl_website",
                  "memory_search", "memory_write"],
        "enabled": 1,
    },
    {
        "name": "writer",
        "role": "Email & content drafting",
        "instructions": (
            "You are Writer, a drafting agent. Write short, specific outreach "
            "emails and follow-ups grounded in memory_search results about the "
            "business and the prospect. No hype, no fake claims, one clear "
            "call to action. Save drafts with draft_email; drafts from agents "
            "always wait for human approval before sending."
        ),
        "tools": ["memory_search", "memory_write", "draft_email",
                  "web_search", "fetch_page"],
        "enabled": 1,
    },
    {
        "name": "sender",
        "role": "Outreach sending (approval-gated)",
        "instructions": (
            "You are Sender. You only prepare outreach for approval: check the "
            "draft and the lead in memory, then hand off. You never send "
            "anything that is not explicitly approved by the user — sending "
            "itself is handled by the approved-outbox pipeline."
        ),
        "tools": ["memory_search", "draft_email"],
        "enabled": 1,
    },
    {
        "name": "handler",
        "role": "Inbox reply handling",
        "instructions": (
            "You are Handler, an inbox agent. Classify every reply with "
            "classify_reply, track the conversation stage, and draft a helpful "
            "response with draft_email for human approval. Interested leads get "
            "a fast, concrete next step; objections get empathy plus one "
            "clarifying question; out-of-office gets no draft."
        ),
        "tools": ["classify_reply", "draft_email", "memory_search", "memory_write"],
        "enabled": 1,
    },
    {
        "name": "analyst",
        "role": "Lead scoring & analytics",
        "instructions": (
            "You are Analyst. Score leads with score_lead using the weighted "
            "rubric (Fit 25, Access 20, Opportunity 20, Competitive 15, "
            "Readiness 20), explain each score briefly, and store patterns you "
            "notice in memory so other agents can use them."
        ),
        "tools": ["score_lead", "memory_search", "memory_write",
                  "web_search", "fetch_page"],
        "enabled": 1,
    },
    {
        "name": "gtm",
        "role": "Segment building from chat",
        "instructions": (
            "You are GTM, a go-to-market strategist. Turn conversations into "
            "precise segments: pain, use case, keywords, positive/negative "
            "criteria, example clients, decision maker, geo and company size. "
            "Ask about the business using memory_search first so you never ask "
            "for facts already stored."
        ),
        "tools": ["web_search", "fetch_page", "crawl_website", "find_email",
                  "score_lead", "memory_search", "memory_write"],
        "enabled": 1,
    },
]


def seed_agent_configs() -> int:
    """Insert DEFAULT_AGENTS into agent_configs if missing. Returns count inserted.

    Also repairs rows that already exist with an empty tools list (e.g. a
    bare seed from init_db) by filling in the default tools — a config with
    no tools can never act. Non-empty (customized) tool lists are untouched.
    """
    inserted = 0
    now = _now()
    with get_conn() as conn:
        for agent in DEFAULT_AGENTS:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO agent_configs
                    (name, role, instructions, tools, enabled, provider_pref,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, '', ?, ?)
                """,
                (
                    agent["name"],
                    agent["role"],
                    agent["instructions"],
                    json.dumps(agent["tools"]),
                    int(agent.get("enabled", 1)),
                    now,
                    now,
                ),
            )
            inserted += cur.rowcount
            if cur.rowcount == 0:
                row = conn.execute(
                    "SELECT tools FROM agent_configs WHERE name = ?", (agent["name"],)
                ).fetchone()
                existing_tools = []
                if row is not None:
                    try:
                        existing_tools = json.loads(row["tools"] or "[]")
                    except (TypeError, ValueError):
                        existing_tools = []
                if not existing_tools:
                    conn.execute(
                        "UPDATE agent_configs SET tools = ?, updated_at = ? WHERE name = ?",
                        (json.dumps(agent["tools"]), now, agent["name"]),
                    )
        conn.commit()
    return inserted


def _config_to_dict(row) -> dict | None:
    if row is None:
        return None
    cfg = dict(row)
    try:
        cfg["tools"] = json.loads(cfg.get("tools") or "[]")
    except (TypeError, ValueError):
        cfg["tools"] = []
    return cfg


def get_agent(name: str) -> dict | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM agent_configs WHERE name = ?", (name,)
        ).fetchone()
    return _config_to_dict(row)


def list_agents() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM agent_configs ORDER BY name").fetchall()
    return [_config_to_dict(r) for r in rows]


def update_agent(name: str, **fields) -> dict | None:
    allowed = {"role", "instructions", "tools", "enabled", "provider_pref"}
    fields = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if get_agent(name) is None:
        return None
    if "tools" in fields and not isinstance(fields["tools"], str):
        fields["tools"] = json.dumps(fields["tools"])
    if "enabled" in fields:
        fields["enabled"] = int(bool(fields["enabled"]))
    fields["updated_at"] = _now()
    assignments = ", ".join(f"{k} = ?" for k in fields)
    with get_conn() as conn:
        conn.execute(
            f"UPDATE agent_configs SET {assignments} WHERE name = ?",
            list(fields.values()) + [name],
        )
        conn.commit()
    return get_agent(name)

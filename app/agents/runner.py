"""Task runner: executes agent tasks by kind.

Chat protocol (simple, provider-agnostic): the provider is asked in
json_mode to answer with either {"tool": <name>, "args": {...}} to call a
tool or {"final": <text>} to finish. Non-JSON replies are treated as the
final answer. Up to 5 tool-call rounds per chat.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone
from urllib.parse import urlparse

from app.agents import tasks as task_store
from app.agents.definitions import get_agent
from app.agents.tools import run_tool, _parse_json
from app.db import get_conn

MAX_TOOL_ROUNDS = 5


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _provider():
    from app.providers.registry import get_provider

    return get_provider()


# ------------------------------------------------------------------ chat core
def agent_chat(agent_name: str, user_message: str, history: list[dict] | None = None) -> str:
    """Run one agent conversation turn (with the tool loop) and return text."""
    cfg = get_agent(agent_name) or {}
    provider = _provider()
    system = cfg.get("instructions") or f"You are the {agent_name} agent."
    system += (
        "\n\nTool protocol: when you need a tool, reply with ONLY a JSON object "
        '{"tool": "<tool_name>", "args": {...}}. When you can answer, reply '
        'with ONLY {"final": "<your answer>"}. Available tools: '
        + ", ".join(cfg.get("tools") or [])
    )
    messages: list[dict] = [{"role": "system", "content": system}]
    for msg in history or []:
        if msg.get("role") in ("user", "assistant") and msg.get("content"):
            messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": user_message})

    for _round in range(MAX_TOOL_ROUNDS):
        raw = provider.chat(messages, json_mode=True)
        data = _parse_json(raw)
        if data is None:
            return (raw or "").strip()
        if isinstance(data.get("final"), str):
            return data["final"].strip()
        tool_name = data.get("tool")
        if tool_name:
            result = run_tool(tool_name, data.get("args") or {}, agent=agent_name)
            messages.append({"role": "assistant", "content": raw})
            messages.append(
                {
                    "role": "user",
                    "content": f"Tool result for {tool_name}: "
                    + json.dumps(result, default=str)[:4000],
                }
            )
            continue
        # JSON without tool/final: use a text-ish field if present, else raw.
        for key in ("response", "text", "content", "reply", "message"):
            if isinstance(data.get(key), str):
                return data[key].strip()
        return (raw or "").strip()
    # Tool budget exhausted: one plain final attempt.
    messages.append(
        {"role": "user", "content": "Tool budget exhausted. Give your final answer now."}
    )
    return (provider.chat(messages) or "").strip()


# ------------------------------------------------------------------- handlers
def _handle_chat(task: dict) -> dict:
    payload = task.get("payload") or {}
    message = payload.get("message", "")
    if not message:
        raise ValueError("chat task requires payload.message")
    session_id = payload.get("session_id")
    history: list[dict] = []
    if session_id:
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT role, content FROM chat_messages WHERE session_id = ? "
                "ORDER BY id ASC LIMIT 50",
                (session_id,),
            ).fetchall()
        history = [dict(r) for r in rows]
    reply = agent_chat(task["agent"], message, history=history)
    if session_id:
        now = _now()
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO chat_messages (session_id, role, content, meta, created_at) "
                "VALUES (?, 'user', ?, '{}', ?)",
                (session_id, message, now),
            )
            conn.execute(
                "INSERT INTO chat_messages (session_id, role, content, meta, created_at) "
                "VALUES (?, 'assistant', ?, '{}', ?)",
                (session_id, reply, now),
            )
            conn.commit()
    return {"reply": reply}


_SEGMENT_FIELDS = [
    "name", "pain", "use_case", "keywords", "positive_criteria",
    "negative_criteria", "example_clients", "decision_maker", "target_geo",
    "target_company_size", "daily_limit_usd", "target_lead_count",
    "max_rounds", "min_new_leads",
]
_SEGMENT_LIST_FIELDS = {"keywords", "positive_criteria", "negative_criteria", "example_clients"}


def _handle_segment_build(task: dict) -> dict:
    payload = task.get("payload") or {}
    session_id = payload.get("session_id")
    project_id = payload.get("project_id")
    transcript = payload.get("transcript", "")
    messages = payload.get("messages")
    if session_id:
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT role, content FROM chat_messages WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
            sess = conn.execute(
                "SELECT project_id FROM chat_sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if sess and sess["project_id"]:
            project_id = project_id or sess["project_id"]
        transcript = "\n".join(f"{r['role']}: {r['content']}" for r in rows)
    elif isinstance(messages, list):
        transcript = "\n".join(
            f"{m.get('role', 'user')}: {m.get('content', '')}" for m in messages
        )
    if not transcript:
        raise ValueError("segment_build requires payload.session_id, messages or transcript")

    provider = _provider()
    raw = provider.chat(
        [
            {
                "role": "system",
                "content": (
                    "Extract a lead segment definition from this conversation. "
                    "Reply with ONLY JSON with keys: name, pain, use_case, "
                    "keywords (list), positive_criteria (list), "
                    "negative_criteria (list), example_clients (list), "
                    "decision_maker, target_geo, target_company_size, "
                    "target_lead_count (int). Use empty string/list when unknown."
                ),
            },
            {"role": "user", "content": transcript[:10000]},
        ],
        json_mode=True,
    )
    data = _parse_json(raw) or {}
    values: dict = {}
    for field in _SEGMENT_FIELDS:
        val = data.get(field)
        if field in _SEGMENT_LIST_FIELDS:
            if isinstance(val, str):
                val = [v.strip() for v in val.split(",") if v.strip()]
            values[field] = json.dumps(val or [])
        elif field in ("daily_limit_usd",):
            try:
                values[field] = float(val) if val not in (None, "") else None
            except (TypeError, ValueError):
                values[field] = None
        elif field in ("target_lead_count", "max_rounds", "min_new_leads"):
            try:
                values[field] = int(val) if val not in (None, "") else None
            except (TypeError, ValueError):
                values[field] = None
        else:
            values[field] = str(val) if val not in (None, "") else None
    if not values.get("name"):
        values["name"] = "Untitled segment"
    now = _now()
    with get_conn() as conn:
        cur = conn.execute(
            f"""
            INSERT INTO segments
                (project_id, {', '.join(_SEGMENT_FIELDS)}, status, created_at, updated_at)
            VALUES (?, {', '.join('?' for _ in _SEGMENT_FIELDS)}, 'draft', ?, ?)
            """,
            [project_id] + [values[f] for f in _SEGMENT_FIELDS] + [now, now],
        )
        conn.commit()
        segment_id = int(cur.lastrowid)
    return {"segment_id": segment_id, "segment": {f: values[f] for f in _SEGMENT_FIELDS}}


def _handle_score_leads(task: dict) -> dict:
    payload = task.get("payload") or {}
    segment_id = payload.get("segment_id")
    if not segment_id:
        raise ValueError("score_leads requires payload.segment_id")
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM leads WHERE segment_id = ? AND score IS NULL ORDER BY id ASC LIMIT 50",
            (segment_id,),
        ).fetchall()
    scored = []
    for row in rows:
        lead = dict(row)
        result = run_tool(
            "score_lead", {"lead": lead, "lead_id": lead["id"]}, agent=task["agent"]
        )
        if "error" not in result:
            scored.append(lead["id"])
    return {"scored": len(scored), "lead_ids": scored}


def _handle_draft_outreach(task: dict) -> dict:
    payload = task.get("payload") or {}
    segment_id = payload.get("segment_id")
    if not segment_id:
        raise ValueError("draft_outreach requires payload.segment_id")
    with get_conn() as conn:
        seg = conn.execute("SELECT * FROM segments WHERE id = ?", (segment_id,)).fetchone()
    if seg is None:
        raise ValueError(f"segment {segment_id} not found")
    seg = dict(seg)
    provider = _provider()
    raw = provider.chat(
        [
            {
                "role": "system",
                "content": (
                    "Draft a 3-step cold outreach sequence for this segment. "
                    "Reply with ONLY JSON: {\"name\": str, \"steps\": "
                    "[{\"delay_days\": int, \"subject\": str, \"body_template\": str}]}. "
                    "Use {name} and {company} placeholders in body_template. "
                    "Short, specific, no hype."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {k: seg.get(k) for k in ("name", "pain", "use_case", "decision_maker",
                                             "target_geo", "keywords")},
                    default=str,
                ),
            },
        ],
        json_mode=True,
    )
    data = _parse_json(raw) or {}
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        steps = [
            {
                "delay_days": 0,
                "subject": f"Quick idea for {{company}}",
                "body_template": (
                    "Hi {name},\n\nNoticed {company} may be dealing with "
                    f"{seg.get('pain') or 'growth challenges'}. We help teams "
                    "like yours fix exactly that.\n\nOpen to a short intro call?\n"
                ),
            }
        ]
    clean_steps = []
    for step in steps[:5]:
        if not isinstance(step, dict):
            continue
        try:
            delay = int(step.get("delay_days", 0))
        except (TypeError, ValueError):
            delay = 0
        clean_steps.append(
            {
                "delay_days": delay,
                "subject": str(step.get("subject", "")),
                "body_template": str(step.get("body_template", "")),
            }
        )
    now = _now()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO outreach_sequences (segment_id, name, status, steps, created_at) "
            "VALUES (?, ?, 'draft', ?, ?)",
            (
                segment_id,
                str(data.get("name") or f"Outreach — {seg.get('name') or segment_id}"),
                json.dumps(clean_steps),
                now,
            ),
        )
        conn.commit()
        sequence_id = int(cur.lastrowid)
    return {"sequence_id": sequence_id, "steps": len(clean_steps)}


def _handle_handle_inbox(task: dict) -> dict:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM email_messages WHERE is_read = 0 ORDER BY date ASC LIMIT 25"
        ).fetchall()
    processed = 0
    drafts = 0
    for row in rows:
        msg = dict(row)
        text = msg.get("body_text") or msg.get("snippet") or ""
        result = run_tool("classify_reply", {"text": text}, agent=task["agent"])
        category = result.get("category", "other")
        summary = result.get("summary", "")
        with get_conn() as conn:
            conn.execute(
                "UPDATE email_messages SET ai_category = ?, ai_summary = ?, is_read = 1 WHERE id = ?",
                (category, summary, msg["id"]),
            )
            conn.commit()
        processed += 1
        if category in ("interested", "question", "objection"):
            provider = _provider()
            reply_body = provider.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "Draft a short, helpful reply to this email. Plain "
                            "text only, no subject line, no placeholders."
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Subject: {msg.get('subject', '')}\n\n{text[:3000]}",
                    },
                ]
            )
            drafted = run_tool(
                "draft_email",
                {
                    "to": msg.get("from_addr", ""),
                    "subject": f"Re: {msg.get('subject', '')}",
                    "body": (reply_body or "").strip(),
                    "account_id": msg.get("account_id"),
                    "in_reply_to": msg.get("message_id", ""),
                },
                agent=task["agent"],
            )
            if "draft_id" in drafted:
                drafts += 1
    return {"processed": processed, "drafts": drafts}


def _handle_prospect(task: dict) -> dict:
    payload = task.get("payload") or {}
    segment_id = payload.get("segment_id")
    query = payload.get("query", "")
    seg = None
    if segment_id:
        with get_conn() as conn:
            row = conn.execute("SELECT * FROM segments WHERE id = ?", (segment_id,)).fetchone()
        if row is None:
            raise ValueError(f"segment {segment_id} not found")
        seg = dict(row)
        if not query:
            keywords = seg.get("keywords") or "[]"
            try:
                kw = json.loads(keywords)
            except (TypeError, ValueError):
                kw = []
            query = " ".join(kw) or (seg.get("name") or "")
    if not query:
        raise ValueError("prospect requires payload.query or a segment with keywords")
    result = run_tool(
        "web_search", {"query": query, "limit": int(payload.get("limit", 10))},
        agent=task["agent"],
    )
    if "error" in result:
        raise RuntimeError(result["error"])
    items = result.get("results") or result.get("items") or []
    created = 0
    now = _now()
    with get_conn() as conn:
        for item in items[:25]:
            if not isinstance(item, dict):
                continue
            url = item.get("url") or item.get("link") or ""
            name = item.get("title") or item.get("name") or url
            if not name:
                continue
            domain = ""
            if url:
                domain = (urlparse(url).hostname or "").removeprefix("www.")
            conn.execute(
                """
                INSERT INTO leads
                    (segment_id, kind, name, domain, website, source, raw, status,
                     created_at, updated_at)
                VALUES (?, 'company', ?, ?, ?, 'web_search', ?, 'new', ?, ?)
                """,
                (segment_id, str(name)[:200], domain, url,
                 json.dumps(item, default=str), now, now),
            )
            created += 1
        conn.commit()
    return {"leads_created": created, "query": query}


def _handle_lead_hunt(task: dict) -> dict:
    payload = task.get("payload") or {}
    segment_id = payload.get("segment_id")
    if not segment_id:
        raise ValueError("lead_hunt requires payload.segment_id")
    from app.search.parallel_hunt import run_hunt

    return run_hunt(int(segment_id), engines=payload.get("engines"),
                    task_id=task["id"])


def _handle_project_research(task: dict) -> dict:
    payload = task.get("payload") or {}
    project_id = payload.get("project_id")
    if not project_id:
        raise ValueError("project_research requires payload.project_id")
    from app.gtm.research import run_project_research

    return run_project_research(int(project_id))


def _handle_website_index(task: dict) -> dict:
    payload = task.get("payload") or {}
    website_id = payload.get("website_id")
    if not website_id:
        raise ValueError("website_index requires payload.website_id")
    from app.crawl.knowledge import _handle_website_index_task

    return _handle_website_index_task(task)


_HANDLERS = {
    "chat": _handle_chat,
    "segment_build": _handle_segment_build,
    "score_leads": _handle_score_leads,
    "draft_outreach": _handle_draft_outreach,
    "handle_inbox": _handle_handle_inbox,
    "prospect": _handle_prospect,
    "project_research": _handle_project_research,
    "website_index": _handle_website_index,
    "lead_hunt": _handle_lead_hunt,
}


# ------------------------------------------------------------------ execution
def execute_task(task: dict) -> dict:
    """Execute one (already running) task; marks it done/failed."""
    task_id = task["id"]
    handler = _HANDLERS.get(task.get("kind"))
    try:
        if handler is None:
            raise ValueError(f"unknown task kind: {task.get('kind')}")
        task_store.log_task(task_id, "info", f"Executing {task['kind']} with agent {task['agent']}")
        result = handler(task)
        return task_store.complete_task(task_id, result) or {}
    except Exception as exc:  # noqa: BLE001
        task_store.log_task(task_id, "error", f"{type(exc).__name__}: {exc}")
        return task_store.fail_task(task_id, f"{type(exc).__name__}: {exc}") or {}


def run_task_now(task_id: int) -> dict:
    """Synchronously run a task (used by tests and the /run endpoint)."""
    task = task_store.get_task(task_id)
    if task is None:
        raise ValueError(f"task {task_id} not found")
    if task["status"] in ("done", "cancelled"):
        return task
    task = task_store.mark_running(task_id)
    return execute_task(task)


# --------------------------------------------------------------------- worker
_worker_thread: threading.Thread | None = None
_worker_stop = threading.Event()


def _worker_loop() -> None:
    while not _worker_stop.is_set():
        try:
            task = task_store.claim_next()
        except Exception:
            task = None
        if task is None:
            _worker_stop.wait(1.0)
            continue
        try:
            execute_task(task)
        except Exception:
            # execute_task already records failures; never kill the loop.
            pass


def start_worker() -> bool:
    global _worker_thread
    if _worker_thread is not None and _worker_thread.is_alive():
        return False
    _worker_stop.clear()
    _worker_thread = threading.Thread(
        target=_worker_loop, name="openexplee-task-worker", daemon=True
    )
    _worker_thread.start()
    return True


def stop_worker(timeout: float = 5.0) -> bool:
    global _worker_thread
    if _worker_thread is None:
        return False
    _worker_stop.set()
    _worker_thread.join(timeout=timeout)
    alive = _worker_thread.is_alive()
    if not alive:
        _worker_thread = None
    return not alive

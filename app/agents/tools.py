"""Agent tool registry.

Each tool is a function(args: dict, agent: str | None) -> JSON-able dict.
`run_tool` enforces the calling agent's tool permissions from agent_configs.
Cross-lane modules (app.search, app.crawl) are imported lazily inside the
tool functions so this module always loads.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app.db import get_conn
from app.memory.store import MemoryStore


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------- tools
def _tool_web_search(args: dict, agent: str | None = None) -> dict:
    query = (args or {}).get("query", "")
    if not query:
        return {"error": "query is required"}
    try:
        from app.search.router import search
    except Exception:
        return {"error": "search module unavailable"}
    try:
        result = search(query, limit=int((args or {}).get("limit", 10)))
    except TypeError:
        try:
            result = search(query)
        except Exception as exc:  # noqa: BLE001
            return {"error": f"search failed: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"search failed: {exc}"}
    if isinstance(result, dict):
        return result
    # Normalize SearchResult dataclasses / objects into plain dicts.
    normalized = []
    for item in result or []:
        if isinstance(item, dict):
            normalized.append(item)
        elif hasattr(item, "to_dict"):
            normalized.append(item.to_dict())
        elif hasattr(item, "__dataclass_fields__"):
            import dataclasses

            normalized.append(dataclasses.asdict(item))
        else:
            normalized.append({"title": str(item), "url": "", "snippet": ""})
    return {"results": normalized}


def _is_safe_url(url: str) -> tuple[bool, str]:
    """SSRF guard: http(s) only, host must resolve to public IPs only."""
    try:
        parsed = urlparse(url)
    except Exception:
        return False, "invalid url"
    if parsed.scheme not in ("http", "https"):
        return False, "only http/https urls are allowed"
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "missing host"
    if host in ("localhost",) or host.endswith(".local") or host.endswith(".internal"):
        return False, "local hosts are blocked"
    try:
        infos = socket.getaddrinfo(host, None)
    except Exception as exc:  # noqa: BLE001
        return False, f"dns resolution failed: {exc}"
    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False, f"host resolves to non-public ip {ip_str}"
    return True, ""


def _extract_text(html: str) -> tuple[str, str]:
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    if m:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html, flags=re.I | re.S)
    body = re.sub(r"<[^>]+>", " ", body)
    body = (
        body.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
    )
    body = re.sub(r"\s+", " ", body).strip()
    return title, body


def _tool_fetch_page(args: dict, agent: str | None = None) -> dict:
    url = (args or {}).get("url", "")
    if not url:
        return {"error": "url is required"}
    ok, reason = _is_safe_url(url)
    if not ok:
        return {"error": f"blocked: {reason}"}
    try:
        with httpx.Client(
            timeout=15.0,
            follow_redirects=True,
            headers={"User-Agent": "OpenExplee/1.0 (+https://github.com/openexplee)"},
        ) as client:
            resp = client.get(url)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"fetch failed: {exc}"}
    title, text = _extract_text(resp.text or "")
    return {
        "url": str(resp.url),
        "status": resp.status_code,
        "title": title,
        "text": text[:8000],
    }


def _tool_memory_search(args: dict, agent: str | None = None) -> dict:
    query = (args or {}).get("query", "")
    if not query:
        return {"error": "query is required"}
    hits = MemoryStore().search(
        query,
        scope=(args or {}).get("scope"),
        limit=int((args or {}).get("limit", 10)),
    )
    for hit in hits:
        if hit.get("content") and len(hit["content"]) > 1000:
            hit["content"] = hit["content"][:1000] + "…"
    return {"results": hits}


def _tool_memory_write(args: dict, agent: str | None = None) -> dict:
    args = args or {}
    if not args.get("title") or not args.get("content"):
        return {"error": "title and content are required"}
    try:
        memory_id = MemoryStore().add(
            scope=args.get("scope", "agent"),
            owner=args.get("owner", ""),
            agent=agent or args.get("agent", ""),
            kind=args.get("kind", "note"),
            title=args["title"],
            content=args["content"],
            source=args.get("source", f"agent:{agent}" if agent else "tool"),
            expires_at=args.get("expires_at"),
        )
    except ValueError as exc:
        return {"error": str(exc)}
    return {"id": memory_id}


def _tool_crawl_website(args: dict, agent: str | None = None) -> dict:
    url = (args or {}).get("url", "")
    if not url:
        return {"error": "url is required"}
    crawl_fn = None
    try:
        import app.crawl as crawl_pkg  # noqa: F401

        for mod_name in ("app.crawl.crawler", "app.crawl"):
            try:
                import importlib

                mod = importlib.import_module(mod_name)
            except Exception:
                continue
            for fn_name in ("crawl_site", "crawl", "run_crawl", "crawl_url"):
                if hasattr(mod, fn_name):
                    crawl_fn = getattr(mod, fn_name)
                    break
            if crawl_fn:
                break
    except Exception:
        crawl_fn = None
    if crawl_fn is None:
        return {"error": "crawl module unavailable"}
    try:
        result = crawl_fn(url, max_pages=int((args or {}).get("max_pages", 10)))
    except TypeError:
        try:
            result = crawl_fn(url)
        except Exception as exc:  # noqa: BLE001
            return {"error": f"crawl failed: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"crawl failed: {exc}"}
    if isinstance(result, dict):
        return result
    if isinstance(result, list):
        return {"pages": result, "count": len(result)}
    return {"result": result}


def _tool_find_email(args: dict, agent: str | None = None) -> dict:
    args = args or {}
    domain = args.get("domain", "")
    name = args.get("name", "")
    if not domain and not name:
        return {"error": "domain or name is required"}
    try:
        import importlib

        mod = importlib.import_module("app.search.emailfinder")
    except Exception:
        return {"error": "email finder module unavailable"}
    fn = None
    for fn_name in ("find_email", "find_emails", "lookup", "search"):
        if hasattr(mod, fn_name):
            fn = getattr(mod, fn_name)
            break
    if fn is None:
        return {"error": "email finder module unavailable"}
    # Adapt to the finder's real signature (e.g. find_email(first, last,
    # domain, verify)) by passing only the kwargs it accepts.
    import inspect

    parts = name.replace(".", " ").split()
    first = args.get("first") or (parts[0] if parts else "")
    last = args.get("last") or (parts[-1] if len(parts) > 1 else "")
    available = {
        "first": first,
        "last": last,
        "domain": domain,
        "name": name,
        "verify": bool(args.get("verify", False)),
    }
    try:
        params = inspect.signature(fn).parameters
        kwargs = {k: v for k, v in available.items() if k in params}
        result = fn(**kwargs) if kwargs else fn(domain or name)
    except TypeError:
        try:
            result = fn(domain or name)
        except Exception as exc:  # noqa: BLE001
            return {"error": f"find_email failed: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"find_email failed: {exc}"}
    if isinstance(result, dict):
        return result
    if isinstance(result, list):
        return {"results": result}
    return {"result": result}


def _tool_draft_email(args: dict, agent: str | None = None) -> dict:
    args = args or {}
    to_addrs = args.get("to") or args.get("to_addrs") or ""
    subject = args.get("subject", "")
    body = args.get("body", "")
    if not to_addrs or not body:
        return {"error": "to and body are required"}
    if isinstance(to_addrs, (list, tuple)):
        to_str = ", ".join(str(t) for t in to_addrs)
    else:
        to_str = str(to_addrs)
    now = _now()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO email_drafts
                (account_id, to_addrs, cc_addrs, subject, body, in_reply_to,
                 status, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'pending_approval', 'agent', ?, ?)
            """,
            (
                args.get("account_id"),
                to_str,
                args.get("cc", "") or "",
                subject,
                body,
                args.get("in_reply_to", "") or "",
                now,
                now,
            ),
        )
        conn.commit()
        draft_id = int(cur.lastrowid)
    return {"draft_id": draft_id, "status": "pending_approval"}


_CLASSIFY_CATEGORIES = {
    "interested",
    "objection",
    "question",
    "not_interested",
    "ooo",
    "other",
}
_CLASSIFY_STAGES = {
    "Introduction",
    "Qualification",
    "Value Proposition",
    "Objection Handling",
    "Closing",
}


def _parse_json(text: str) -> dict | None:
    if not text:
        return None
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except (TypeError, ValueError):
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            data = json.loads(m.group(0))
            return data if isinstance(data, dict) else None
        except ValueError:
            return None
    return None


def _tool_classify_reply(args: dict, agent: str | None = None) -> dict:
    args = args or {}
    text = args.get("text") or args.get("body") or ""
    if not text:
        return {"error": "text is required"}
    from app.providers.registry import get_provider

    provider = get_provider()
    raw = provider.chat(
        [
            {
                "role": "system",
                "content": (
                    "You classify sales email replies. Reply with ONLY a JSON "
                    "object: {\"category\": one of interested|objection|question|"
                    "not_interested|ooo|other, \"stage\": one of Introduction|"
                    "Qualification|Value Proposition|Objection Handling|Closing "
                    "(SalesGPT-style conversation stage), \"confidence\": 0-1, "
                    "\"summary\": one short sentence}."
                ),
            },
            {"role": "user", "content": f"Classify this reply:\n\n{text[:4000]}"},
        ],
        json_mode=True,
    )
    data = _parse_json(raw) or {}
    category = str(data.get("category", "other")).lower()
    if category not in _CLASSIFY_CATEGORIES:
        category = "other"
    stage = str(data.get("stage", "Introduction"))
    if stage not in _CLASSIFY_STAGES:
        stage = "Introduction"
    try:
        confidence = float(data.get("confidence", 0.5))
    except (TypeError, ValueError):
        confidence = 0.5
    return {
        "category": category,
        "stage": stage,
        "confidence": max(0.0, min(1.0, confidence)),
        "summary": str(data.get("summary") or data.get("reason") or ""),
    }


def _tool_score_lead(args: dict, agent: str | None = None) -> dict:
    args = args or {}
    lead = args.get("lead") if isinstance(args.get("lead"), dict) else args
    lead_id = args.get("lead_id") or lead.get("id")
    from app.providers.registry import get_provider

    provider = get_provider()
    raw = provider.chat(
        [
            {
                "role": "system",
                "content": (
                    "You score sales leads 0-100 using this weighted rubric "
                    "(ai-sales-team style): Fit 25 (does the lead match the "
                    "ideal customer profile), Access 20 (can we reach a "
                    "decision maker), Opportunity 20 (clear pain / use case / "
                    "budget signals), Competitive 15 (advantage vs "
                    "alternatives), Readiness 20 (timing and intent signals). "
                    "Reply with ONLY JSON: {\"score\": int 0-100, \"reason\": "
                    "\"short explanation referencing the rubric\"}."
                ),
            },
            {
                "role": "user",
                "content": "Score this lead:\n" + json.dumps(lead, default=str)[:4000],
            },
        ],
        json_mode=True,
    )
    data = _parse_json(raw) or {}
    try:
        score = int(round(float(data.get("score", 0))))
    except (TypeError, ValueError):
        score = 0
    score = max(0, min(100, score))
    reason = str(data.get("reason", ""))
    if lead_id:
        try:
            with get_conn() as conn:
                conn.execute(
                    "UPDATE leads SET score = ?, score_reason = ?, updated_at = ? "
                    "WHERE id = ?",
                    (score, reason, _now(), int(lead_id)),
                )
                conn.commit()
        except Exception:
            pass
    return {"score": score, "reason": reason, "lead_id": lead_id}


# ------------------------------------------------------------------ registry
TOOLS: dict[str, dict] = {
    "web_search": {
        "func": _tool_web_search,
        "description": "Search the web for a query; returns ranked results.",
        "permission": "read",
    },
    "fetch_page": {
        "func": _tool_fetch_page,
        "description": "Fetch a public web page (SSRF-guarded) and extract its text.",
        "permission": "read",
    },
    "memory_search": {
        "func": _tool_memory_search,
        "description": "Search persistent memory (FTS) across scopes.",
        "permission": "read",
    },
    "memory_write": {
        "func": _tool_memory_write,
        "description": "Write a memory (scope, kind, title, content).",
        "permission": "write",
    },
    "crawl_website": {
        "func": _tool_crawl_website,
        "description": "Crawl a website into the knowledge base.",
        "permission": "write",
    },
    "find_email": {
        "func": _tool_find_email,
        "description": "Find a contact email for a person/domain.",
        "permission": "read",
    },
    "draft_email": {
        "func": _tool_draft_email,
        "description": "Create an email draft (agent drafts are pending_approval).",
        "permission": "write",
    },
    "classify_reply": {
        "func": _tool_classify_reply,
        "description": "Classify an email reply: category + SalesGPT conversation stage.",
        "permission": "read",
    },
    "score_lead": {
        "func": _tool_score_lead,
        "description": "Score a lead 0-100 with the weighted rubric (Fit/Access/Opportunity/Competitive/Readiness).",
        "permission": "write",
    },
}


def list_tools() -> list[dict]:
    return [
        {"name": name, "description": t["description"], "permission": t["permission"]}
        for name, t in sorted(TOOLS.items())
    ]


def run_tool(name: str, args: dict | None = None, agent: str | None = None) -> dict:
    """Run a tool, enforcing the agent's configured tool permissions."""
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": f"unknown tool: {name}"}
    if agent is not None:
        from app.agents.definitions import get_agent

        cfg = get_agent(agent)
        if cfg is None:
            return {"error": f"unknown agent: {agent}"}
        if not cfg.get("enabled", 1):
            return {"error": f"agent {agent} is disabled"}
        if name not in (cfg.get("tools") or []):
            return {"error": f"permission denied: agent {agent} may not use tool {name}"}
    try:
        result = tool["func"](args or {}, agent)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"tool {name} failed: {exc}"}
    if isinstance(result, dict):
        return result
    return {"result": result}

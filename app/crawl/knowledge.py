"""Website knowledge indexing: crawl -> store pages -> extract profile ->
write memories -> update project_docs -> update the websites row.

Memory dedupe mirrors Lane 2's scheme locally (no cross-lane import):
sha256(scope|owner|kind|normalized(title + content)) where normalization is
lowercase + whitespace-collapsed.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _provider():
    try:
        from app.providers.registry import get_provider
        return get_provider()
    except Exception:  # noqa: BLE001 - Lane 1 registry may not exist yet
        from app.providers.mock import MockProvider
        return MockProvider()


def _dedupe_hash(scope: str, owner: str, kind: str, title: str, content: str) -> str:
    norm = re.sub(r"\s+", " ", f"{title or ''} {content or ''}").strip().lower()
    return hashlib.sha256(f"{scope}|{owner}|{kind}|{norm}".encode("utf-8")).hexdigest()


def _write_memory(conn, scope: str, owner: str, kind: str, title: str,
                  content: str, source: str) -> bool:
    h = _dedupe_hash(scope, owner, kind, title, content)
    now = _now()
    cur = conn.execute(
        "INSERT OR IGNORE INTO memories (scope, owner, agent, kind, title, content, "
        "source, dedupe_hash, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (scope, owner, "crawler", kind, title, content, source, h, now, now),
    )
    return cur.rowcount > 0


def _row_to_dict(row) -> dict | None:
    return dict(row) if row is not None else None


def get_website_status(website_id: int) -> dict | None:
    from app.db import get_conn
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM websites WHERE id = ?", (website_id,)).fetchone()
    return _row_to_dict(row)


def list_websites(user_id: int | None = None) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        if user_id is None:
            rows = conn.execute("SELECT * FROM websites ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM websites WHERE user_id = ? ORDER BY id DESC", (user_id,)
            ).fetchall()
    return [dict(r) for r in rows]


def create_website(user_id: int | None, url: str) -> dict:
    from app.db import get_conn
    if not urlparse(url).scheme:
        url = "https://" + url
    domain = (urlparse(url).hostname or "").lower()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO websites (user_id, url, domain, status, pages_count, error, "
            "last_indexed_at, created_at) VALUES (?, ?, ?, 'pending', 0, NULL, NULL, ?)",
            (user_id, url, domain, _now()),
        )
        wid = cur.lastrowid
    return get_website_status(wid)


def index_website(website_id: int) -> dict:
    """Crawl + extract + memorise one website row. Never raises: failures are
    recorded on the websites row (status='failed', error=...)."""
    from app.db import get_conn
    from .crawler import crawl_site
    from .extract import extract_business_profile

    site = get_website_status(website_id)
    if site is None:
        return {"website_id": website_id, "status": "failed", "error": "website not found"}
    url = site["url"]
    domain = site["domain"] or (urlparse(url).hostname or "")
    try:
        with get_conn() as conn:
            conn.execute("UPDATE websites SET status = 'indexing', error = NULL WHERE id = ?",
                         (website_id,))
        pages = crawl_site(url)
        if not pages:
            raise ValueError("crawl returned no pages (blocked, unreachable, or non-HTML)")
        provider = _provider()
        profile = extract_business_profile(pages, provider)
        now = _now()
        with get_conn() as conn:
            conn.execute("DELETE FROM crawl_pages WHERE website_id = ?", (website_id,))
            for p in pages:
                conn.execute(
                    "INSERT INTO crawl_pages (website_id, url, title, content, fetched_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (website_id, p["url"], p["title"], p["text"], now),
                )
            # Memories: one per page (scope 'website') + one profile (scope 'business').
            for p in pages:
                _write_memory(conn, "website", str(website_id), "page",
                              p["title"] or p["url"], (p["text"] or "")[:8000], p["url"])
            _write_memory(conn, "business", domain, "profile",
                          profile.get("company") or domain,
                          json.dumps(profile, default=str), url)
            # Project docs when a project is linked to this domain/URL.
            proj = conn.execute(
                "SELECT id FROM projects WHERE domain = ? OR website_url = ? LIMIT 1",
                (domain, url),
            ).fetchone()
            if proj is not None:
                pid = proj["id"]
                existing = {
                    (r["title"], r["source_url"])
                    for r in conn.execute(
                        "SELECT title, source_url FROM project_docs WHERE project_id = ?",
                        (pid,)).fetchall()
                }
                docs = [(f"Business profile — {domain}", json.dumps(profile, indent=2, default=str), url)]
                docs += [(p["title"] or p["url"], (p["text"] or "")[:8000], p["url"]) for p in pages]
                for title, content, src in docs:
                    if (title, src) not in existing:
                        conn.execute(
                            "INSERT INTO project_docs (project_id, title, content, source_url, "
                            "created_at) VALUES (?, ?, ?, ?, ?)",
                            (pid, title, content, src, now),
                        )
            conn.execute(
                "UPDATE websites SET status = 'indexed', pages_count = ?, error = NULL, "
                "last_indexed_at = ? WHERE id = ?",
                (len(pages), now, website_id),
            )
        return {"website_id": website_id, "status": "indexed", "pages_count": len(pages),
                "profile": profile}
    except Exception as exc:  # noqa: BLE001 - record, don't raise
        try:
            with get_conn() as conn:
                conn.execute(
                    "UPDATE websites SET status = 'failed', error = ? WHERE id = ?",
                    (str(exc)[:500], website_id),
                )
        except Exception:  # noqa: BLE001
            pass
        return {"website_id": website_id, "status": "failed", "error": str(exc)}

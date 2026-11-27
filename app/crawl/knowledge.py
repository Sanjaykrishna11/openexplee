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


EXTRACTION_WARNING = (
    "This site appears to use JavaScript rendering or bot protection — "
    "paste a short description or add text manually to improve results."
)
LOW_TEXT_THRESHOLD = 200  # total extracted chars below which a site is "low text"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_schema(conn) -> None:
    """Additive migration, same style as app.db._apply_migrations: the
    websites.extraction_warning column (Flow-3). Idempotent. (Canonical
    home is app.db._MIGRATIONS — Lane 1 — this local guard keeps the
    crawler lane correct on DBs created before that entry lands.)"""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(websites)")}
    if "extraction_warning" not in existing:
        conn.execute("ALTER TABLE websites ADD COLUMN extraction_warning TEXT")
    if "project_id" not in existing:
        conn.execute(
            "ALTER TABLE websites ADD COLUMN project_id INTEGER "
            "REFERENCES projects(id) ON DELETE SET NULL")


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
        _ensure_schema(conn)
        row = conn.execute("SELECT * FROM websites WHERE id = ?", (website_id,)).fetchone()
    return _row_to_dict(row)


def list_websites(user_id: int | None = None) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        _ensure_schema(conn)
        if user_id is None:
            rows = conn.execute("SELECT * FROM websites ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM websites WHERE user_id = ? ORDER BY id DESC", (user_id,)
            ).fetchall()
    return [dict(r) for r in rows]


def create_website(user_id: int | None, url: str,
                   project_id: int | None = None) -> dict:
    from app.db import get_conn
    if not urlparse(url).scheme:
        url = "https://" + url
    domain = (urlparse(url).hostname or "").lower()
    with get_conn() as conn:
        _ensure_schema(conn)
        cur = conn.execute(
            "INSERT INTO websites (user_id, url, domain, status, pages_count, error, "
            "last_indexed_at, created_at, project_id) "
            "VALUES (?, ?, ?, 'pending', 0, NULL, NULL, ?, ?)",
            (user_id, url, domain, _now(), project_id),
        )
        wid = cur.lastrowid
    return get_website_status(wid)


def index_website(website_id: int, user_id: int | None = None) -> dict:
    """Crawl + extract + memorise one website row. Never raises: failures are
    recorded on the websites row (status='failed', error=...).

    *user_id* scopes the project-linking lookup (Flow-5); when omitted it
    falls back to the website row's owner. On re-index, stale website-scope
    memories and stale project_docs for this site are deleted before the
    fresh ones are written (Flow-4)."""
    from app.db import get_conn
    from .crawler import crawl_site
    from .extract import extract_business_profile

    site = get_website_status(website_id)
    if site is None:
        return {"website_id": website_id, "status": "failed", "error": "website not found"}
    url = site["url"]
    domain = site["domain"] or (urlparse(url).hostname or "")
    owner_id = user_id if user_id is not None else site.get("user_id")
    try:
        with get_conn() as conn:
            _ensure_schema(conn)
            conn.execute("UPDATE websites SET status = 'indexing', error = NULL WHERE id = ?",
                         (website_id,))
            # Remember the previously crawled page URLs so their project_docs
            # can be cleaned up even if the pages are gone now (Flow-4).
            old_page_urls = [r["url"] for r in conn.execute(
                "SELECT url FROM crawl_pages WHERE website_id = ?",
                (website_id,)).fetchall()]
        crawl_errors: list[dict] = []
        pages = crawl_site(url, errors=crawl_errors)
        if not pages:
            detail = "crawl returned no pages (blocked, unreachable, or non-HTML)"
            if crawl_errors:
                detail += ": " + "; ".join(
                    f"{e['url']} -> {e['error']}" for e in crawl_errors[:3])
            raise ValueError(detail)
        provider = _provider()
        profile = extract_business_profile(pages, provider)
        # Flow-3: low extracted text usually means JS rendering / bot wall.
        total_text = sum(len((p.get("text") or "").strip()) for p in pages)
        extraction_warning = EXTRACTION_WARNING if total_text < LOW_TEXT_THRESHOLD else None
        profile["extraction_warning"] = extraction_warning
        now = _now()
        with get_conn() as conn:
            _ensure_schema(conn)
            conn.execute("DELETE FROM crawl_pages WHERE website_id = ?", (website_id,))
            for p in pages:
                conn.execute(
                    "INSERT INTO crawl_pages (website_id, url, title, content, fetched_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (website_id, p["url"], p["title"], p["text"], now),
                )
            # Flow-4: drop stale memories from any previous index BEFORE
            # writing the fresh set (dedupe alone would keep outdated page
            # text forever). The FTS delete trigger keeps search in sync.
            conn.execute("DELETE FROM memories WHERE scope = 'website' AND owner = ?",
                         (str(website_id),))
            conn.execute(
                "DELETE FROM memories WHERE scope = 'business' AND owner = ? AND kind = 'profile'",
                (domain,))
            # Memories: one per page (scope 'website') + one profile (scope 'business').
            for p in pages:
                _write_memory(conn, "website", str(website_id), "page",
                              p["title"] or p["url"], (p["text"] or "")[:8000], p["url"])
            _write_memory(conn, "business", domain, "profile",
                          profile.get("company") or domain,
                          json.dumps(profile, default=str), url)
            # Project docs when a project is linked to this domain/URL —
            # scoped to the website's owner (Flow-5).
            proj = None
            # An explicit project link (set when the site was added from a
            # project's Knowledge & Pages tab) wins over domain matching —
            # still verified against the owner's projects (Flow-5).
            if site.get("project_id"):
                proj = conn.execute(
                    "SELECT id FROM projects WHERE id = ? AND user_id = ? LIMIT 1",
                    (site["project_id"], owner_id),
                ).fetchone() if owner_id is not None else None
            if proj is None and owner_id is not None:
                proj = conn.execute(
                    "SELECT id FROM projects WHERE (domain = ? OR website_url = ?) "
                    "AND user_id = ? LIMIT 1",
                    (domain, url, owner_id),
                ).fetchone()
            elif proj is None:
                # No owner context (internal callers): original unscoped match.
                proj = conn.execute(
                    "SELECT id FROM projects WHERE domain = ? OR website_url = ? LIMIT 1",
                    (domain, url),
                ).fetchone()
            if proj is not None:
                pid = proj["id"]
                # Flow-4: delete this site's previous docs (profile doc uses
                # the site URL as source; page docs use page URLs — old and
                # new) so changed/removed pages don't linger as stale docs.
                stale_sources = list({url, *old_page_urls,
                                      *(p["url"] for p in pages)})
                placeholders = ", ".join("?" for _ in stale_sources)
                conn.execute(
                    f"DELETE FROM project_docs WHERE project_id = ? "
                    f"AND source_url IN ({placeholders})",
                    (pid, *stale_sources),
                )
                docs = [(f"Business profile — {domain}", json.dumps(profile, indent=2, default=str), url)]
                docs += [(p["title"] or p["url"], (p["text"] or "")[:8000], p["url"]) for p in pages]
                for title, content, src in docs:
                    conn.execute(
                        "INSERT INTO project_docs (project_id, title, content, source_url, "
                        "created_at) VALUES (?, ?, ?, ?, ?)",
                        (pid, title, content, src, now),
                    )
            conn.execute(
                "UPDATE websites SET status = 'indexed', pages_count = ?, error = NULL, "
                "extraction_warning = ?, last_indexed_at = ? WHERE id = ?",
                (len(pages), extraction_warning, now, website_id),
            )
        return {"website_id": website_id, "status": "indexed", "pages_count": len(pages),
                "profile": profile, "extraction_warning": extraction_warning,
                "crawl_errors": crawl_errors}
    except Exception as exc:  # noqa: BLE001 - record, don't raise
        try:
            with get_conn() as conn:
                _ensure_schema(conn)
                conn.execute(
                    "UPDATE websites SET status = 'failed', error = ? WHERE id = ?",
                    (str(exc)[:500], website_id),
                )
        except Exception:  # noqa: BLE001
            pass
        return {"website_id": website_id, "status": "failed", "error": str(exc)}


def list_project_docs(project_id: int) -> list[dict]:
    """All project_docs rows for one project, newest first. These are the
    docs index_website() writes (business-profile doc + one per page)."""
    from app.db import get_conn
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM project_docs WHERE project_id = ? ORDER BY id DESC",
            (project_id,)).fetchall()
    return [dict(r) for r in rows]


# ------------------------------------------------------- async indexing (Flow-1)
def _handle_website_index_task(task: dict) -> dict:
    """Worker handler for kind='website_index': run the index, backfill a
    linked project (from-website flow), and fail the task when indexing
    failed so the failure is visible in Tasks (mirrors project_research)."""
    payload = task.get("payload") or {}
    website_id = payload.get("website_id")
    if not website_id:
        raise ValueError("website_index requires payload.website_id")
    result = index_website(int(website_id), user_id=payload.get("user_id"))
    if result.get("status") == "failed":
        raise RuntimeError(result.get("error") or "website indexing failed")
    project_id = payload.get("project_id")
    if project_id:
        _backfill_project_from_profile(int(project_id), result.get("profile") or {})
    return result


def _backfill_project_from_profile(project_id: int, profile: dict) -> None:
    """From-website flow: the project is created up-front (name = domain
    placeholder); once indexing finishes, fill in the extracted company
    name / description where the project still has placeholders."""
    try:
        from app.gtm.projects import get_project, update_project
        project = get_project(project_id)
        if project is None:
            return
        fields: dict = {}
        if profile.get("description") and not (project.get("description") or ""):
            fields["description"] = profile["description"]
        company = (profile.get("company") or "").strip()
        current = (project.get("name") or "").strip()
        if company and (not current or current == (project.get("domain") or "")):
            fields["name"] = company
        if fields:
            update_project(project_id, **fields)
    except Exception:  # noqa: BLE001 - backfill is best-effort, never fails the task
        pass


def _register_task_handler() -> None:
    """Register the website_index handler with the agent runner. The
    runner's _HANDLERS table lives in Lane 2's runner.py, so registration
    happens lazily from here (idempotent) rather than by editing it."""
    try:
        from app.agents import runner
        runner._HANDLERS.setdefault("website_index", _handle_website_index_task)
    except Exception:  # noqa: BLE001 - runner unavailable: worker can't run it anyway
        pass


def enqueue_website_index(website_id: int, user_id: int | None = None,
                          project_id: int | None = None) -> int:
    """Queue a website_index background task (agent 'scout'); returns the
    task id. Mirrors app.gtm.research.enqueue_research."""
    from app.agents.tasks import create_task
    _register_task_handler()
    return create_task(
        agent="scout",
        kind="website_index",
        title=f"Index website #{website_id}",
        payload={"website_id": website_id, "user_id": user_id,
                 "project_id": project_id},
    )

"""Project CRUD + create_from_website (website row -> index -> project)."""
from __future__ import annotations

from urllib.parse import urlparse

from ._common import jload, now, rowdict

_COLS = ("id, user_id, name, website_url, domain, description, status, "
         "services, target_audience, tone_notes, details, "
         "research_status, research_error, research_profile, research_sources, "
         "researched_at, created_at, updated_at")

# Free-text profile fields a caller may set on create/update.
_PROFILE_FIELDS = ("services", "target_audience", "tone_notes", "details")


def _domain_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def create_project(user_id: int | None, name: str, website_url: str = "",
                   description: str = "", status: str = "active",
                   services: str = "", target_audience: str = "",
                   tone_notes: str = "", details: str = "") -> dict:
    from app.db import get_conn
    if website_url and not urlparse(website_url).scheme:
        website_url = "https://" + website_url
    ts = now()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO projects (user_id, name, website_url, domain, description, status, "
            "services, target_audience, tone_notes, details, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, name, website_url, _domain_of(website_url) if website_url else "",
             description, status, services, target_audience, tone_notes, details,
             ts, ts),
        )
        pid = cur.lastrowid
    return get_project(pid)


def get_project(project_id: int) -> dict | None:
    """Project dict plus: "email_accounts" (public dicts of accounts bound
    to this project), "research_profile" parsed from JSON (dict or None),
    "research_sources" parsed from JSON (list). The raw JSON text columns
    are replaced by their parsed forms."""
    from app.db import get_conn
    with get_conn() as conn:
        row = conn.execute(f"SELECT {_COLS} FROM projects WHERE id = ?", (project_id,)).fetchone()
    d = rowdict(row)
    if d is None:
        return None
    profile = jload(d.get("research_profile"), None)
    d["research_profile"] = profile if isinstance(profile, dict) else None
    sources = jload(d.get("research_sources"), [])
    d["research_sources"] = sources if isinstance(sources, list) else []
    try:
        from app.email import accounts as accounts_mod
        d["email_accounts"] = accounts_mod.list_accounts(
            d["user_id"], project_id=project_id) if d.get("user_id") is not None else []
    except Exception:  # noqa: BLE001 - email lane unavailable: no bindings
        d["email_accounts"] = []
    return d


def list_projects(user_id: int | None = None) -> list[dict]:
    from app.db import get_conn
    with get_conn() as conn:
        if user_id is None:
            rows = conn.execute(f"SELECT {_COLS} FROM projects ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                f"SELECT {_COLS} FROM projects WHERE user_id = ? ORDER BY id DESC",
                (user_id,)).fetchall()
    return [dict(r) for r in rows]


def update_project(project_id: int, **fields) -> dict | None:
    from app.db import get_conn
    allowed = {"name", "website_url", "description", "status", *_PROFILE_FIELDS}
    updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        return get_project(project_id)
    if "website_url" in updates:
        updates["domain"] = _domain_of(updates["website_url"])
    updates["updated_at"] = now()
    set_sql = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        conn.execute(f"UPDATE projects SET {set_sql} WHERE id = ?",
                     (*updates.values(), project_id))
    return get_project(project_id)


def bind_email_account(project_id: int, account_id: int, user_id: int) -> bool:
    """Bind one of the user's email accounts to this project (the account
    then wins send-account resolution for the project's outreach).
    Returns False when the account does not belong to the user."""
    from app.db import get_conn
    with get_conn() as conn:
        cur = conn.execute(
            "UPDATE email_accounts SET project_id = ? WHERE id = ? AND user_id = ?",
            (project_id, account_id, user_id),
        )
    return cur.rowcount > 0


def delete_project(project_id: int) -> bool:
    from app.db import get_conn
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    return cur.rowcount > 0


def create_from_website(user_id: int | None, url: str, name: str = "") -> dict:
    """Create a website row, index it, then create a project whose profile
    comes from the extracted business profile."""
    from app.crawl.knowledge import create_website, index_website
    if not urlparse(url).scheme:
        url = "https://" + url
    site = create_website(user_id, url)
    result = index_website(site["id"])
    profile = result.get("profile") or {}
    project = create_project(
        user_id,
        name or profile.get("company") or _domain_of(url) or url,
        website_url=url,
        description=profile.get("description", ""),
    )
    return {"project": project, "website": get_website(site["id"]),
            "index": {k: v for k, v in result.items() if k != "profile"},
            "profile": profile}


def get_website(website_id: int) -> dict | None:
    from app.crawl.knowledge import get_website_status
    return get_website_status(website_id)

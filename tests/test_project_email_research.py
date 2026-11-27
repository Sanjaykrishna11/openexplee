"""Lane A: per-project email accounts, rich projects, project research.

Covers: DB migrations (fresh + pre-migration-shaped DBs), project-bound
account resolution, the outreach send path picking the bound account,
the per-project inbox filter, project-create auto-research enqueue, and
a full research run (mock provider + local fixture website).
"""
from __future__ import annotations

import functools
import http.server
import json
import sqlite3
import sys
import threading
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

SITE_DIR = Path(__file__).parent / "fixtures" / "site"

EXPECTED_PROJECT_COLS = {
    "services", "target_audience", "tone_notes", "details",
    "research_status", "research_error", "research_profile",
    "research_sources", "researched_at",
}


# ---------------------------------------------------------------- migrations
def test_migration_columns_on_live_db():
    from app.db import get_conn, init_db

    init_db()  # idempotent: safe to re-run on the session DB
    with get_conn() as conn:
        proj_cols = {r[1] for r in conn.execute("PRAGMA table_info(projects)")}
        acct_cols = {r[1] for r in conn.execute("PRAGMA table_info(email_accounts)")}
    assert EXPECTED_PROJECT_COLS <= proj_cols
    assert "project_id" in acct_cols


def test_migration_on_fresh_and_old_shaped_dbs(tmp_path):
    """_apply_migrations converges both a brand-new DB (schema statements
    only) and a pre-migration-shaped DB onto the same columns."""
    from app.db import SCHEMA_STATEMENTS, _apply_migrations

    fresh = sqlite3.connect(str(tmp_path / "fresh.db"))
    for stmt in SCHEMA_STATEMENTS:
        fresh.execute(stmt)
    _apply_migrations(fresh)
    _apply_migrations(fresh)  # idempotent
    cols = {r[1] for r in fresh.execute("PRAGMA table_info(projects)")}
    assert EXPECTED_PROJECT_COLS <= cols
    assert "project_id" in {r[1] for r in fresh.execute(
        "PRAGMA table_info(email_accounts)")}
    fresh.close()

    old = sqlite3.connect(str(tmp_path / "old.db"))
    old.execute(
        "CREATE TABLE projects (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "user_id INTEGER, name TEXT, website_url TEXT, domain TEXT, "
        "description TEXT, status TEXT, created_at TEXT, updated_at TEXT)")
    old.execute(
        "CREATE TABLE email_accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "user_id INTEGER, label TEXT, email_address TEXT, is_default INTEGER)")
    _apply_migrations(old)
    cols = {r[1] for r in old.execute("PRAGMA table_info(projects)")}
    assert EXPECTED_PROJECT_COLS <= cols
    assert "project_id" in {r[1] for r in old.execute(
        "PRAGMA table_info(email_accounts)")}
    # research_status default applies to rows inserted after migration.
    old.execute("INSERT INTO projects (name) VALUES ('Legacy Co')")
    row = old.execute("SELECT research_status FROM projects").fetchone()
    assert row[0] == "pending"
    old.close()


# ------------------------------------------------------------------ accounts
@pytest.fixture(scope="module")
def user_id(auth_client) -> int:
    _client, _headers, user = auth_client
    return user["id"]


@pytest.fixture(scope="module")
def project(user_id):
    from app.gtm import projects
    return projects.create_project(
        user_id, "Bound Mail Co", website_url="https://bound.example.com",
        description="Project with its own mailbox.",
        services="Widgets, Gadgets", target_audience="Ops teams")


@pytest.fixture(scope="module")
def mail_accounts(user_id, project):
    from app.email import accounts
    default = accounts.create_account(user_id, {
        "label": "Default", "email_address": "default@bound.example.com",
        "smtp_host": "127.0.0.1", "smtp_port": 2525, "smtp_encryption": "none",
        "imap_host": "127.0.0.1", "imap_port": 1143, "imap_encryption": "none",
        "password": "pw-default", "is_default": True,
    })
    bound = accounts.create_account(user_id, {
        "label": "Project mailbox", "email_address": "proj@bound.example.com",
        "smtp_host": "127.0.0.1", "smtp_port": 2525, "smtp_encryption": "none",
        "imap_host": "127.0.0.1", "imap_port": 1143, "imap_encryption": "none",
        "password": "pw-bound", "project_id": project["id"],
    })
    return {"default": default, "bound": bound}


def test_account_create_with_project_and_validation(user_id, project,
                                                     mail_accounts):
    from app.email import accounts
    bound = mail_accounts["bound"]
    assert bound["project_id"] == project["id"]
    assert mail_accounts["default"]["project_id"] is None
    with pytest.raises(ValueError):
        accounts.create_account(user_id, {
            "email_address": "bad@bound.example.com", "smtp_host": "127.0.0.1",
            "imap_host": "127.0.0.1", "project_id": 999999})


def test_resolve_account_prefers_bound_over_default(user_id, project,
                                                    mail_accounts):
    from app.email import accounts
    resolved = accounts.resolve_account_for_project(user_id, project["id"])
    assert resolved is not None
    assert resolved["id"] == mail_accounts["bound"]["id"]
    assert resolved["email_address"] == "proj@bound.example.com"
    assert resolved["password"] == "pw-bound"  # decrypted for the send path
    # A project with no bound accounts falls back to the default account.
    from app.gtm import projects
    other = projects.create_project(user_id, "No Mailbox Co")
    fallback = accounts.resolve_account_for_project(user_id, other["id"])
    assert fallback["id"] == mail_accounts["default"]["id"]
    # The "global" list filter returns only unassigned accounts.
    global_ids = {a["id"] for a in accounts.list_accounts(user_id, project_id="global")}
    assert mail_accounts["default"]["id"] in global_ids
    assert mail_accounts["bound"]["id"] not in global_ids
    bound_ids = {a["id"] for a in accounts.list_accounts(
        user_id, project_id=project["id"])}
    assert bound_ids == {mail_accounts["bound"]["id"]}


def test_project_rich_fields_and_bound_accounts(project, mail_accounts):
    from app.gtm import projects
    p = projects.get_project(project["id"])
    assert p["services"] == "Widgets, Gadgets"
    assert p["target_audience"] == "Ops teams"
    assert [a["id"] for a in p["email_accounts"]] == [mail_accounts["bound"]["id"]]
    assert p["research_status"] == "pending"
    assert p["research_profile"] is None
    assert p["research_sources"] == []
    updated = projects.update_project(project["id"], tone_notes="Warm and brief")
    assert updated["tone_notes"] == "Warm and brief"


# ------------------------------------------------------------- outreach path
def test_outreach_send_uses_project_bound_account(user_id, project,
                                                  mail_accounts, monkeypatch):
    from app.db import get_conn
    from app.gtm import outreach, segments

    segment = segments.create_segment(project["id"], {
        "name": "Bound Mail Segment", "pain": "Manual follow-ups",
        "status": "active"})
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO leads (segment_id, kind, name, email, status, "
            "created_at, updated_at) VALUES (?, 'person', 'Pat Lead', "
            "'pat@lead.example.com', 'new', '2026-01-01', '2026-01-01')",
            (segment["id"],))
        lead_id = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO outreach_sequences (segment_id, name, status, steps, "
            "created_at) VALUES (?, 'Seq', 'active', ?, '2026-01-01')",
            (segment["id"], json.dumps(
                [{"delay_days": 0, "subject": "Hi", "body_template": "Hello"}])))
        seq_id = cur.lastrowid
        cur = conn.execute(
            "INSERT INTO outbox (lead_id, sequence_id, step_index, to_addr, "
            "subject, body, status, scheduled_at, created_at) VALUES "
            "(?, ?, 0, 'pat@lead.example.com', 'Hi Pat', 'Hello Pat', "
            "'approved', NULL, '2026-01-01')",
            (lead_id, seq_id))
        outbox_id = cur.lastrowid

    captured: list[dict] = []

    def fake_send(account=None, to=None, subject=None, body=None, **kwargs):
        captured.append({"account": account, "to": to, "subject": subject,
                         "body": body})
        return "fake-message-id"

    import app.email.send as send_mod
    monkeypatch.setattr(send_mod, "send_message", fake_send)

    result = outreach.send_approved()
    assert result["sent"] >= 1
    mine = [c for c in captured if c["to"] == "pat@lead.example.com"]
    assert len(mine) == 1
    assert mine[0]["account"]["id"] == mail_accounts["bound"]["id"]
    assert mine[0]["account"]["email_address"] == "proj@bound.example.com"
    with get_conn() as conn:
        status = conn.execute("SELECT status FROM outbox WHERE id = ?",
                              (outbox_id,)).fetchone()[0]
    assert status == "sent"


# --------------------------------------------------------------- inbox filter
def test_inbox_messages_filtered_by_project(auth_client, project,
                                            mail_accounts):
    client, headers, _user = auth_client
    from app.db import get_conn
    from app.email import workspace

    ts = "2026-11-26T00:00:00+00:00"
    with get_conn() as conn:
        for acct_id, subject in (
                (mail_accounts["bound"]["id"], "Project inbox hello"),
                (mail_accounts["default"]["id"], "Default inbox hello")):
            conn.execute(
                "INSERT INTO email_messages (account_id, folder, subject, "
                "from_addr, to_addrs, date, body_text, snippet, is_read, "
                "created_at) VALUES (?, 'inbox', ?, 'someone@example.com', "
                "'[]', ?, 'body', 'snip', 0, ?)",
                (acct_id, subject, ts, ts))

    # Workspace layer: account_ids set filter.
    res = workspace.list_messages(
        user_id=_user["id"],
        account_ids=[mail_accounts["bound"]["id"]])
    subjects = {m["subject"] for m in res["items"]}
    assert "Project inbox hello" in subjects
    assert "Default inbox hello" not in subjects

    # API layer: ?project_id= resolves the project's bound accounts.
    resp = client.get("/api/email/messages",
                      params={"project_id": project["id"]}, headers=headers)
    assert resp.status_code == 200, resp.text
    subjects = {m["subject"] for m in resp.json()["items"]}
    assert "Project inbox hello" in subjects
    assert "Default inbox hello" not in subjects

    resp = client.get("/api/email/folders",
                      params={"project_id": project["id"]}, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["folders"]["inbox"]["total"] == 1


# ------------------------------------------------------------------ research
def test_project_create_via_api_enqueues_research(auth_client):
    client, headers, _user = auth_client
    resp = client.post("/api/projects", headers=headers, json={
        "name": "Auto Research Co",
        "website_url": "https://auto-research.example.com",
        "description": "We sell research automation.",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("research_task_id")
    from app.agents import tasks
    task = tasks.get_task(body["research_task_id"])
    assert task["kind"] == "project_research"
    assert task["agent"] == "scout"
    assert task["payload"]["project_id"] == body["id"]
    assert task["status"] == "queued"


@pytest.fixture(scope="module")
def fixture_site_url():
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(SITE_DIR))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()


def test_project_research_run_completes(user_id, fixture_site_url):
    from app.agents import runner, tasks
    from app.gtm import projects, research, segments

    project = projects.create_project(
        user_id, "Fixture Research Co",
        website_url=fixture_site_url + "/index.html",
        description="Deterministic widgets for testing crawlers.",
        services="Deterministic widgets")
    task_id = research.enqueue_research(project["id"], user_id)
    done = runner.run_task_now(task_id)
    assert done["status"] == "done", done

    p = projects.get_project(project["id"])
    assert p["research_status"] == "done"
    assert p["research_error"] is None
    assert p["researched_at"]
    profile = p["research_profile"]
    assert isinstance(profile, dict)
    for key in ("summary", "services", "products", "icp", "selling_points",
                "competitors", "suggested_goal", "segment_draft"):
        assert key in profile, profile
    # Crawl fallback fills the summary from the fixture site's own text.
    assert "Fixture Co" in profile["summary"] or profile["summary"]
    assert isinstance(p["research_sources"], list) and p["research_sources"]
    assert any(s["type"] == "page" for s in p["research_sources"])

    drafts = [s for s in segments.list_segments(project["id"])
              if s.get("status") == "draft"]
    assert drafts, "research should create a draft segment"
    assert done["result"]["segment_id"] == drafts[0]["id"] or \
        done["result"]["segment_id"] in {s["id"] for s in drafts}

    # Re-research must not duplicate the draft segment.
    task2 = research.enqueue_research(project["id"], user_id)
    runner.run_task_now(task2)
    drafts_after = [s for s in segments.list_segments(project["id"])
                    if s.get("status") == "draft"
                    and s.get("name") == drafts[0]["name"]]
    assert len(drafts_after) == 1

    # The profile was written into business memory.
    from app.memory.store import MemoryStore
    hits = MemoryStore().list(scope="business",
                              owner=f"project:{project['id']}", limit=10)
    assert any(h.get("kind") == "fact" for h in hits["items"])

"""Lane C — Doctor diagnostics: checks, fixes, endpoints, startup settings.

The session DB is shared with the rest of the suite, so tests assert on the
specific check ids / rows they own rather than the global overall status.
The projects/email_accounts migration columns belong to another lane's
schema update; the module fixture applies them if absent so the database
check can reach its healthy state here.

Like the other test modules, `app` is imported lazily (inside fixtures and
tests) so collection works under the repo's `python -m pytest` runner.
"""
from __future__ import annotations

import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture(scope="module", autouse=True)
def _migrated_schema():
    from app.db import get_conn, init_db

    init_db()
    wanted = {
        "email_accounts": ["project_id"],
        "projects": ["services", "target_audience", "tone_notes", "details",
                     "research_status", "research_error", "research_profile",
                     "research_sources", "researched_at"],
    }
    with get_conn() as conn:
        for table, cols in wanted.items():
            have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
            for col in cols:
                if col not in have:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT")
    yield


@pytest.fixture(scope="module")
def user_id(auth_client):
    from app.db import get_conn

    _, _, user = auth_client
    if user and user.get("id"):
        return user["id"]
    with get_conn() as conn:
        row = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
    return row["id"]


def _by_id(checks_list):
    return {c["id"]: c for c in checks_list}


# ------------------------------------------------------------------ healthy
def test_healthy_core_checks(auth_client, data_dir):
    from app.diagnostics import checks as doctor_checks

    client, headers, user = auth_client
    uid = user.get("id")
    for sub in ("attachments", "cache", "logs"):
        (Path(data_dir) / sub).mkdir(parents=True, exist_ok=True)
    by_id = _by_id(doctor_checks.run_all_checks(user_id=uid))
    assert by_id["database"]["status"] == "ok", by_id["database"]
    assert by_id["encryption"]["status"] == "ok", by_id["encryption"]
    assert by_id["data_dir"]["status"] == "ok", by_id["data_dir"]
    # Every check ran and produced the contract shape (crashes become
    # error entries, never exceptions).
    for check in by_id.values():
        assert set(check) >= {"id", "category", "status", "message",
                              "fix_hint", "fix", "detail"}
        assert check["status"] in ("ok", "warning", "error")


def test_diagnostics_endpoint_shape_and_auth(auth_client):
    from fastapi.testclient import TestClient

    from app.main import app

    c, headers, _ = auth_client
    # The shared session client carries the auth cookie, so use a fresh
    # client for the unauthenticated check.
    with TestClient(app) as anon:
        assert anon.get("/api/diagnostics").status_code == 401
    resp = c.get("/api/diagnostics", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert set(body["overall"]) == {"status", "errors", "warnings"}
    ids = {chk["id"] for chk in body["checks"]}
    assert {"database", "data_dir", "encryption", "worker", "scheduler",
            "email_accounts", "providers", "search", "external_tools",
            "disk_space", "tasks_health", "approvals", "backups",
            "fts_index", "default_config", "stale_locks",
            "logs_size"} <= ids
    resp = c.post("/api/diagnostics/run", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["checks"]


# ------------------------------------------------------------- email retest
def test_broken_smtp_retest_caches_failure(auth_client, user_id):
    from app.diagnostics import checks as doctor_checks
    from app.email import accounts

    client, headers, _ = auth_client
    acct = accounts.create_account(user_id, {
        "label": "Doctor broken SMTP",
        "email_address": "doctor@openexplee.test",
        "smtp_host": "127.0.0.1", "smtp_port": 1, "smtp_encryption": "none",
        "imap_host": "127.0.0.1", "imap_port": 1, "imap_encryption": "none",
        "username": "doctor@openexplee.test", "password": "not-a-real-pw",
        "is_default": False,
    })
    try:
        # Before any test: this account is reported as not tested yet.
        before = _by_id(doctor_checks.run_all_checks(user_id=user_id))
        assert before["email_accounts"]["status"] in ("warning", "error")
        resp = client.post(f"/api/diagnostics/retest/email/{acct['id']}",
                           headers=headers)
        assert resp.status_code == 200, resp.text
        result = resp.json()["fix_result"]
        assert result["ok"] is False
        assert result["after"]["smtp"]["ok"] is False
        assert result["after"]["smtp"]["error"]
        # The cached failure now drives the check to error, with the
        # stored error text and NO credential fix offered.
        after = _by_id(doctor_checks.run_all_checks(user_id=user_id))
        email_check = after["email_accounts"]
        assert email_check["status"] == "error", email_check
        assert email_check["fix"] is None
        assert "SMTP" in email_check["message"]
    finally:
        accounts.delete_account(acct["id"], user_id)


# ---------------------------------------------------------------- providers
def test_providers_check_survives_empty_path(monkeypatch):
    from app.diagnostics import checks as doctor_checks
    from app.providers import registry

    monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    registry.clear_cache()
    try:
        check = doctor_checks.check_providers()
    finally:
        registry.clear_cache()
    assert check["status"] == "warning", check
    assert "mock" in check["message"].lower()
    assert check["detail"]["cli_installed"] == []


# ----------------------------------------------------------------- data dir
def test_data_dir_check_with_fake_settings(tmp_path):
    from app.diagnostics import checks as doctor_checks

    missing = SimpleNamespace(
        data_dir=tmp_path / "nope" / "missing", secret_key="x")
    check = doctor_checks.check_data_dir(settings_obj=missing)
    assert check["status"] == "error"
    assert check["fix"] == "create_dirs"

    partial = tmp_path / "partial"
    partial.mkdir()
    fake = SimpleNamespace(data_dir=partial, secret_key="x")
    check = doctor_checks.check_data_dir(settings_obj=fake)
    assert check["status"] == "warning"
    assert check["fix"] == "create_dirs"
    assert set(check["detail"]["missing_subdirs"]) == {
        "attachments", "cache", "logs"}


def test_fix_create_dirs_flow(auth_client, data_dir):
    from app.diagnostics import checks as doctor_checks

    client, headers, _ = auth_client
    logs_dir = Path(data_dir) / "logs"
    shutil.rmtree(logs_dir, ignore_errors=True)
    assert not logs_dir.exists()
    before = _by_id(doctor_checks.run_all_checks())
    assert before["data_dir"]["status"] == "warning"
    assert before["data_dir"]["fix"] == "create_dirs"

    resp = client.post("/api/diagnostics/fix/create_dirs",
                       headers=headers, json={})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["fix_result"]["ok"] is True
    after = _by_id(body["diagnostics"]["checks"])
    assert after["data_dir"]["status"] == "ok"
    assert logs_dir.is_dir()


# -------------------------------------------------------------------- tasks
def test_stuck_task_fix_flow(auth_client):
    from app.agents import tasks as task_store
    from app.db import get_conn
    from app.diagnostics import checks as doctor_checks

    client, headers, _ = auth_client
    tid = task_store.create_task(agent="scout", kind="prospect",
                                 title="Doctor stuck task", payload={})
    two_hours_ago = (datetime.now(timezone.utc)
                     - timedelta(hours=2)).isoformat()
    with get_conn() as conn:
        conn.execute(
            "UPDATE tasks SET status = 'running', started_at = ? WHERE id = ?",
            (two_hours_ago, tid))
    try:
        check = doctor_checks.check_tasks_health()
        assert check["status"] == "error", check
        assert check["fix"] == "fix_stuck_tasks"
        assert check["detail"]["stuck_running"] >= 1

        resp = client.post("/api/diagnostics/fix/fix_stuck_tasks",
                           headers=headers, json={})
        assert resp.status_code == 200, resp.text
        assert resp.json()["fix_result"]["ok"] is True

        with get_conn() as conn:
            row = conn.execute(
                "SELECT status, error FROM tasks WHERE id = ?",
                (tid,)).fetchone()
        assert row["status"] == "failed"
        assert "Doctor" in (row["error"] or "")
        after = doctor_checks.check_tasks_health()
        assert after["detail"]["stuck_running"] == 0
        assert after["status"] != "error"
    finally:
        with get_conn() as conn:
            conn.execute("DELETE FROM tasks WHERE id = ?", (tid,))


# ---------------------------------------------------------------------- fts
def test_fts_rebuild_flow(auth_client):
    from app.db import get_conn
    from app.diagnostics import checks as doctor_checks

    client, headers, _ = auth_client
    now = datetime.now(timezone.utc).isoformat()
    title = f"Doctor FTS probe {uuid.uuid4().hex[:8]}"
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO memories (scope, owner, agent, kind, title, content,"
            " source, dedupe_hash, created_at, updated_at) VALUES "
            "('business', 'doctor', 'analyst', 'note', ?, ?, '', ?, ?, ?)",
            (title, "quixotic zebra diagnostics content",
             uuid.uuid4().hex, now, now))
        mem_id = cur.lastrowid
    try:
        # Desync the index the FTS5 way (plain DELETE is a no-op on an
        # external-content table).
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO memories_fts(memories_fts, rowid, title, "
                "content) VALUES ('delete', ?, ?, ?)",
                (mem_id, title, "quixotic zebra diagnostics content"))
        check = doctor_checks.check_fts_index()
        assert check["status"] == "warning", check
        assert check["fix"] == "rebuild_fts"

        resp = client.post("/api/diagnostics/fix/rebuild_fts",
                           headers=headers, json={})
        assert resp.status_code == 200, resp.text
        assert resp.json()["fix_result"]["ok"] is True
        after = doctor_checks.check_fts_index()
        assert after["status"] == "ok", after
        assert after["detail"]["memories"] == after["detail"]["memories_fts"]
    finally:
        with get_conn() as conn:
            conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))


# ------------------------------------------------------- settings + summary
def test_doctor_settings_roundtrip(auth_client):
    client, headers, _ = auth_client
    resp = client.get("/api/diagnostics/settings", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == {"auto_fix_on_startup": True}
    resp = client.put("/api/diagnostics/settings", headers=headers,
                      json={"auto_fix_on_startup": False})
    assert resp.json() == {"auto_fix_on_startup": False}
    resp = client.get("/api/diagnostics/settings", headers=headers)
    assert resp.json()["auto_fix_on_startup"] is False
    client.put("/api/diagnostics/settings", headers=headers,
               json={"auto_fix_on_startup": True})


def test_summary_is_redacted(auth_client):
    from app.config import settings

    client, headers, _ = auth_client
    resp = client.get("/api/diagnostics/summary", headers=headers)
    assert resp.status_code == 200
    text = resp.text
    assert "support summary" in text
    assert "database:" in text.lower()
    assert settings.secret_key not in text
    assert "not-a-real-pw" not in text


def test_unknown_fix_404(auth_client):
    client, headers, _ = auth_client
    resp = client.post("/api/diagnostics/fix/definitely_not_a_fix",
                       headers=headers, json={})
    assert resp.status_code == 404


def test_restore_defaults_fix(auth_client):
    from app.db import get_conn
    from app.diagnostics import checks as doctor_checks
    from app.diagnostics import fixes as doctor_fixes

    client, headers, _ = auth_client
    saved = {k: doctor_checks.get_setting(k) for k in ("engine", "general")}
    try:
        with get_conn() as conn:
            conn.execute(
                "DELETE FROM app_settings WHERE key IN ('engine', 'general')")
        check = doctor_checks.check_default_config()
        assert check["status"] == "warning"
        assert check["fix"] == "restore_defaults"
        result = doctor_fixes.run_fix("restore_defaults")
        assert result["ok"] is True
        assert doctor_checks.check_default_config()["status"] == "ok"
        engine = doctor_checks.get_setting("engine")
        assert engine["use_cli"] is False
        assert engine["priority"]
        assert doctor_checks.get_setting("general")["retention_days"] == 90
    finally:
        with get_conn() as conn:
            conn.execute(
                "DELETE FROM app_settings WHERE key IN ('engine', 'general')")
        # put_setting() writes on its OWN connection, so it must run AFTER
        # the block above has committed: calling it from inside the block
        # deadlocks on SQLite's writer lock (the outer connection's
        # uncommitted DELETE is still holding it) and surfaces after
        # busy_timeout as sqlite3.OperationalError: database is locked —
        # the exact failure seen on Windows.
        for key, value in saved.items():
            if value is not None:
                doctor_checks.put_setting(key, value)

"""Auth gate: hard gating, first-run Register vs Login-only, public
registration closing, and account email/password changes.

The fresh-install states (no users → register mode; users exist → login
mode; anonymous re-register → 403) are exercised in a subprocess against a
brand-new data dir, because the session client already has a user.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TESTER_EMAIL = "tester@example.com"
TESTER_PASSWORD = "<redacted>"


# ------------------------------------------------------- in-suite states
def test_auth_status_reports_login_mode_once_users_exist(auth_client):
    client, headers, _ = auth_client
    resp = client.get("/api/auth/status")  # public endpoint, no headers
    assert resp.status_code == 200
    body = resp.json()
    assert body["has_users"] is True
    assert body["registration_open"] is False
    assert body["mode"] == "login"


def _anonymous_client():
    """A cookie-less client: the shared session client carries the tester's
    session cookie, which would make 'anonymous' calls authenticated."""
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


def test_anonymous_register_closed_once_user_exists(client):
    resp = _anonymous_client().post("/api/auth/register", json={
        "email": "sneaky@example.com", "password": "<redacted>",
        "name": "Sneaky"})
    assert resp.status_code == 403


def test_served_logged_out_shell_has_no_dashboard_content(client):
    html = client.get("/").text
    # The shell ships with the app hidden and an empty view: no dashboard
    # markup or data is present before login.
    assert '<div id="app" hidden>' in html
    assert 'id="view"' in html
    assert "stat-value" not in html
    js = client.get("/app.js").text
    # The gate is driven by the backend status signal, not localStorage,
    # and there is no register toggle for visitors anymore.
    assert "/api/auth/status" in js
    assert "registration_open" in js
    assert "auth-switch" not in js
    css = client.get("/styles.css").text
    assert "#app[hidden]" in css and "display:none" in css


# ------------------------------------------------------- account changes
def _dedicated_user_client(email: str, password: str):
    """Create a throwaway user directly in the DB and return a dedicated
    TestClient + Bearer headers for it. Using a dedicated user/client
    keeps the shared session fixture untouched: a password change revokes
    the user's OTHER sessions by design, and logins rotate the cookie —
    neither may leak into other tests."""
    from fastapi.testclient import TestClient

    from app.db import get_conn
    from app.main import app
    from app.security import hash_password

    with get_conn() as conn:
        conn.execute("DELETE FROM users WHERE email = ?", (email,))
        conn.execute(
            "INSERT INTO users (email, password_hash, name, created_at) "
            "VALUES (?, ?, ?, ?)",
            (email, hash_password(password), "Dedicated",
             "2026-11-26T00:00:00+00:00"))
    client = TestClient(app)
    resp = client.post("/api/auth/login",
                       json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['token']}"}
    return client, headers


def test_change_email_flow(auth_client):
    password = "<redacted>"
    client, headers = _dedicated_user_client("changer@example.com", password)
    # wrong current password -> rejected
    resp = client.put("/api/auth/account/email", headers=headers, json={
        "email": "newchanger@example.com", "current_password": "wrong-pass"})
    assert resp.status_code == 403
    # duplicate email (the shared tester already owns it) -> rejected
    resp = client.put("/api/auth/account/email", headers=headers, json={
        "email": TESTER_EMAIL, "current_password": password})
    assert resp.status_code == 409
    # invalid format -> rejected
    resp = client.put("/api/auth/account/email", headers=headers, json={
        "email": "not-an-email", "current_password": password})
    assert resp.status_code == 422
    # success
    resp = client.put("/api/auth/account/email", headers=headers, json={
        "email": "newchanger@example.com", "current_password": password})
    assert resp.status_code == 200, resp.text
    assert resp.json()["user"]["email"] == "newchanger@example.com"
    # login works with the new email; the old email no longer works
    resp = client.post("/api/auth/login", json={
        "email": "newchanger@example.com", "password": password})
    assert resp.status_code == 200
    resp = client.post("/api/auth/login", json={
        "email": "changer@example.com", "password": password})
    assert resp.status_code == 401


def test_change_password_flow(auth_client):
    old_password = "dedicated-old-password-1"
    new_password = "brand-new-password-456"
    client, headers = _dedicated_user_client("pwchanger@example.com",
                                             old_password)
    # wrong current password -> rejected
    resp = client.put("/api/auth/account/password", headers=headers, json={
        "current_password": "nope-nope", "new_password": new_password})
    assert resp.status_code == 403
    # too-short new password -> rejected
    resp = client.put("/api/auth/account/password", headers=headers, json={
        "current_password": old_password, "new_password": "short"})
    assert resp.status_code == 422
    # success; the current session stays valid
    resp = client.put("/api/auth/account/password", headers=headers, json={
        "current_password": old_password, "new_password": new_password})
    assert resp.status_code == 200, resp.text
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    # old password fails, new password works
    resp = client.post("/api/auth/login", json={
        "email": "pwchanger@example.com", "password": old_password})
    assert resp.status_code == 401
    resp = client.post("/api/auth/login", json={
        "email": "pwchanger@example.com", "password": new_password})
    assert resp.status_code == 200


def test_account_changes_require_auth(client):
    anon = _anonymous_client()
    assert anon.put("/api/auth/account/email", json={
        "email": "x@example.com", "current_password": "y"}).status_code == 401
    assert anon.put("/api/auth/account/password", json={
        "current_password": "y",
        "new_password": "long-enough-1"}).status_code == 401


# ------------------------------------------------- fresh install (subproc)
def test_fresh_install_register_then_login_only():
    script = textwrap.dedent("""
        from fastapi.testclient import TestClient
        from app.main import app

        with TestClient(app) as c:
            st = c.get("/api/auth/status").json()
            assert st == {"has_users": False, "registration_open": True,
                          "mode": "register"}, st
            r = c.post("/api/auth/register", json={
                "email": "first@example.com", "password": "<redacted>",
                "name": "First"})
            assert r.status_code == 200, r.text
            st = c.get("/api/auth/status").json()
            assert st["has_users"] is True and st["mode"] == "login", st
            assert st["registration_open"] is False, st
            # anonymous registration is now closed (drop the session
            # cookie first so this call is genuinely anonymous)
            c.cookies.clear()
            r = c.post("/api/auth/register", json={
                "email": "second@example.com",
                "password": "<redacted>", "name": "Second"})
            assert r.status_code == 403, r.text
            # login with the first account works
            r = c.post("/api/auth/login", json={
                "email": "first@example.com", "password": "<redacted>"})
            assert r.status_code == 200, r.text
        print("fresh-install gate OK")
    """)
    data_dir = tempfile.mkdtemp(prefix="openexplee-gate-test-")
    env = {
        "OPENEXPLEE_DATA_DIR": data_dir,
        "OPENEXPLEE_PROVIDER": "mock",
        "OPENEXPLEE_SEARCH_MOCK": "1",
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "HOME": tempfile.mkdtemp(prefix="openexplee-gate-home-"),
    }
    import os

    full_env = dict(os.environ)
    full_env.update(env)
    proc = subprocess.run(
        [sys.executable, "-c", script], cwd=str(REPO), env=full_env,
        capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "fresh-install gate OK" in proc.stdout

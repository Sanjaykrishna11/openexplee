"""Auth flow + provider-key encryption at rest."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

TEST_KEY = "sk-test-SECRET-value-1234567890"


def test_me_requires_auth():
    # Fresh client: the session-scoped `client` fixture carries the
    # registered user's cookie after auth setup, so it can't prove 401s.
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as fresh:
        resp = fresh.get("/api/auth/me")
    assert resp.status_code == 401


def test_login_and_me(auth_client):
    client, headers, user = auth_client
    assert user.get("email") == "tester@example.com"
    resp = client.get("/api/auth/me", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["user"]["email"] == "tester@example.com"


def test_old_argon2_params_hash_still_verifies():
    """Hashes minted with argon2's DEFAULT parameters (64 MiB memory) must
    keep verifying after app.security lowered its hasher to 32 MiB for
    low-end devices — the parameters live inside the hash string itself."""
    from argon2 import PasswordHasher

    from app.security import verify_password

    legacy = PasswordHasher().hash("correct horse battery staple")
    assert "$m=65536" in legacy  # sanity: the fixture really is old-params
    assert verify_password("correct horse battery staple", legacy) is True
    assert verify_password("wrong password", legacy) is False


def test_wrong_password_401(client):
    resp = client.post(
        "/api/auth/login",
        json={"email": "tester@example.com", "password": "definitely-wrong-pw"},
    )
    assert resp.status_code == 401


def test_provider_keys_encrypted_at_rest_and_masked(auth_client, data_dir):
    client, headers, _user = auth_client
    resp = client.put(
        "/api/settings/provider-keys",
        headers=headers,
        json={"keys": {"openai": {"api_key": TEST_KEY, "model": "gpt-test"}}},
    )
    assert resp.status_code == 200, resp.text

    # GET view must be masked — full key must never come back.
    resp = client.get("/api/settings/provider-keys", headers=headers)
    assert resp.status_code == 200
    assert TEST_KEY not in resp.text
    view = resp.json()["providers"]["openai"]
    assert view["configured"] is True
    assert view["key_masked"] and TEST_KEY not in view["key_masked"]

    # Raw DB value must be the Fernet token, not the plaintext key.
    db_path = Path(data_dir) / "openexplee.db"
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'provider_keys'"
        ).fetchone()
    finally:
        conn.close()
    assert row is not None
    stored = json.loads(row[0])
    raw_value = stored["openai"]["api_key"]
    assert raw_value != TEST_KEY
    assert TEST_KEY not in row[0]

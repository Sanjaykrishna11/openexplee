"""Shared pytest fixtures for the OpenExplee suite.

Environment is pinned BEFORE any app import: a fresh tmp data dir per test
session-module, the deterministic mock provider, mock search, and local
crawl allowed (the crawler's SSRF guard otherwise blocks 127.0.0.1, which
the fixture-site test needs).
"""
from __future__ import annotations

import os
import tempfile

# --- env must be set before `app` is imported anywhere -------------------
_TMP_DATA_DIR = tempfile.mkdtemp(prefix="openexplee-test-")
os.environ["OPENEXPLEE_DATA_DIR"] = _TMP_DATA_DIR
os.environ["OPENEXPLEE_PROVIDER"] = "mock"
os.environ["OPENEXPLEE_SEARCH_MOCK"] = "1"
os.environ["OPENEXPLEE_ALLOW_LOCAL_CRAWL"] = "1"

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def data_dir() -> str:
    return _TMP_DATA_DIR


@pytest.fixture(scope="session")
def client():
    """One TestClient for the whole session (app + DB are session-scoped)."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def auth_client(client):
    """Register the (first) test user and return (client, headers, user).

    Registration is open only for the first user, so the whole session
    shares one account; tests must tolerate each other's data.
    """
    email = "tester@example.com"
    password = "<redacted>"
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "name": "Test User"},
    )
    if resp.status_code == 403:
        # Account already exists (suite re-run against same data dir):
        # fall back to login.
        resp = client.post(
            "/api/auth/login", json={"email": email, "password": password}
        )
    assert resp.status_code == 200, f"auth setup failed: {resp.status_code} {resp.text}"
    body = resp.json()
    token = body.get("token") or resp.cookies.get("oe_session")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client, headers, body.get("user", {})

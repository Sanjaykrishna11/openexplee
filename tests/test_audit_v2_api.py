"""Audit-v2 Lane A: goal aliases, GET /api/segments alias, GET/PUT
/api/settings root, GET /api/projects/{id}/docs.

Frontend contracts covered (frontend/app.js + frontend/js/api.js):
- the Goal editor / callers may send friendly goal types (book_call,
  get_replies, get_signups) — the stored type stays canonical;
- the Segments page calls GET /api/segments?project_id=N and reads the
  list via asArray(resp, ['segments', 'items']);
- the Settings page does GET /api/settings, unwraps `.settings` if
  present, reads flat fields (name, default_daily_limit,
  heartbeat_enabled, retention{...}) and saves with apiSave (PUT) to
  /api/settings with that same flat body;
- Project docs are read via asArray(resp, ['docs', 'items', 'documents']).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest


def _anon_client():
    """Cookie-less client: the shared session client carries the tester's
    session cookie, which would make 'anonymous' calls authenticated."""
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


def _make_project(client, headers, name="Audit V2 Project") -> dict:
    resp = client.post("/api/projects", json={"name": name}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _second_user_headers(client, headers) -> dict:
    """Register a second user (allowed for an authenticated caller) and
    return its Authorization headers."""
    email = f"audit-v2-{uuid.uuid4().hex[:10]}@example.com"
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "password": "audit-v2-pass-123",
              "name": "Audit Second"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    token = resp.json().get("token")
    assert token
    return {"Authorization": f"Bearer {token}"}


# ------------------------------------------------------------- V2-P0-1 goal
@pytest.mark.parametrize("alias,canonical", [
    ("book_call", "call"),
    ("get_replies", "writing"),
    ("get_signups", "signup"),
])
def test_goal_alias_stores_canonical(auth_client, alias, canonical):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    resp = client.put(f"/api/projects/{project['id']}/goal",
                      json={"goal_type": alias, "goal_text": "via alias"},
                      headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["goal_type"] == canonical
    got = client.get(f"/api/projects/{project['id']}/goal", headers=headers)
    assert got.status_code == 200
    assert got.json()["goal"]["goal_type"] == canonical


@pytest.mark.parametrize("canonical",
                         ["call", "writing", "signup", "meeting", "link"])
def test_goal_canonical_types_still_work(auth_client, canonical):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    resp = client.put(f"/api/projects/{project['id']}/goal",
                      json={"goal_type": canonical}, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["goal_type"] == canonical


def test_goal_invalid_type_422(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    for bad in ("bogus", "book_meeting", ""):
        resp = client.put(f"/api/projects/{project['id']}/goal",
                          json={"goal_type": bad}, headers=headers)
        assert resp.status_code == 422, (bad, resp.text)


def test_goal_aliases_constant_matches_contract():
    from app.gtm.goal import GOAL_ALIASES, GOAL_TYPES
    assert GOAL_TYPES == ("call", "writing", "signup", "meeting", "link")
    assert GOAL_ALIASES == {"book_call": "call", "get_replies": "writing",
                            "get_signups": "signup"}
    assert set(GOAL_ALIASES.values()) <= set(GOAL_TYPES)


# --------------------------------------------------------- V2-P0-2 segments
def _make_segment(client, headers, project_id, name="Audit Segment"):
    resp = client.post(f"/api/projects/{project_id}/segments",
                       json={"name": name}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_segments_alias_with_project_filter(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    segment = _make_segment(client, headers, project["id"])
    resp = client.get(f"/api/segments?project_id={project['id']}",
                      headers=headers)
    assert resp.status_code == 200, resp.text
    ids = [s["id"] for s in resp.json()["segments"]]
    assert segment["id"] in ids


def test_segments_alias_without_filter(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    segment = _make_segment(client, headers, project["id"],
                            name="Unfiltered Segment")
    resp = client.get("/api/segments", headers=headers)
    assert resp.status_code == 200, resp.text
    ids = [s["id"] for s in resp.json()["segments"]]
    assert segment["id"] in ids


def test_segments_nested_route_still_works(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    segment = _make_segment(client, headers, project["id"],
                            name="Nested Segment")
    resp = client.get(f"/api/projects/{project['id']}/segments",
                      headers=headers)
    assert resp.status_code == 200, resp.text
    ids = [s["id"] for s in resp.json()["segments"]]
    assert segment["id"] in ids


def test_segments_alias_requires_auth(auth_client):
    anon = _anon_client()
    assert anon.get("/api/segments").status_code == 401
    assert anon.get("/api/segments?project_id=1").status_code == 401


# --------------------------------------------------------- V2-P0-3 settings
def test_settings_root_get_shape(auth_client):
    client, headers, _ = auth_client
    resp = client.get("/api/settings", headers=headers)
    assert resp.status_code == 200, resp.text
    settings = resp.json()["settings"]
    assert isinstance(settings, dict)
    # General field the existing store guarantees (Settings page family).
    assert settings["retention_days"] == 90 or isinstance(
        settings["retention_days"], int)


def test_settings_root_put_roundtrip(auth_client):
    client, headers, _ = auth_client
    body = {
        "name": "Audit V2 Name",
        "default_daily_limit": 17,
        "heartbeat_enabled": False,
        "retention": {"task_logs_days": 11, "search_cache_days": 3,
                      "memory_days": 0},
    }
    resp = client.put("/api/settings", json=body, headers=headers)
    assert resp.status_code == 200, resp.text

    got = client.get("/api/settings", headers=headers)
    assert got.status_code == 200
    settings = got.json()["settings"]
    assert settings["name"] == "Audit V2 Name"
    assert settings["default_daily_limit"] == 17
    assert settings["heartbeat_enabled"] is False
    assert settings["retention"]["task_logs_days"] == 11
    assert settings["retention"]["search_cache_days"] == 3
    assert settings["retention"]["memory_days"] == 0

    # Same underlying general store as /api/settings/general — no parallel
    # store was invented.
    general = client.get("/api/settings/general", headers=headers).json()
    assert general["general"]["default_daily_limit"] == 17
    assert general["general"]["name"] == "Audit V2 Name"


def test_settings_root_requires_auth(auth_client):
    anon = _anon_client()
    assert anon.get("/api/settings").status_code == 401
    assert anon.put("/api/settings", json={"name": "x"}).status_code == 401


# ------------------------------------------------------------- V2-P0-4b docs
def _insert_doc(project_id: int, title="Audit Doc", content="doc body",
                source_url="https://example.com/page"):
    from app.db import get_conn
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO project_docs (project_id, title, content, "
            "source_url, created_at) VALUES (?, ?, ?, ?, ?)",
            (project_id, title, content, source_url,
             datetime.now(timezone.utc).isoformat()),
        )
        return cur.lastrowid


def test_project_docs_returns_seeded_doc(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    _insert_doc(project["id"], title="Seeded Knowledge Doc")
    resp = client.get(f"/api/projects/{project['id']}/docs", headers=headers)
    assert resp.status_code == 200, resp.text
    docs = resp.json()["docs"]
    assert any(d["title"] == "Seeded Knowledge Doc"
               and d["source_url"] == "https://example.com/page"
               and d["content"] == "doc body" for d in docs)


def test_project_docs_empty_list(auth_client):
    client, headers, _ = auth_client
    project = _make_project(client, headers)
    resp = client.get(f"/api/projects/{project['id']}/docs", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["docs"] == []


def test_project_docs_other_user_404(auth_client):
    _, headers, _ = auth_client
    # Dedicated clients per user: the app prefers the session cookie over
    # the Bearer header, and the shared client's cookie jar gets
    # overwritten by the second registration — isolated jars keep the two
    # identities apart.
    main_client = _anon_client()
    other_client = _anon_client()
    other_headers = _second_user_headers(other_client, headers)
    other_project = _make_project(other_client, other_headers,
                                  name="Other User Project")
    _insert_doc(other_project["id"], title="Other User Doc")

    # The owner can read them...
    own = other_client.get(f"/api/projects/{other_project['id']}/docs",
                           headers=other_headers)
    assert own.status_code == 200, own.text
    assert any(d["title"] == "Other User Doc" for d in own.json()["docs"])

    # ...another user gets 404 (not the docs, not a leak of existence).
    resp = main_client.get(f"/api/projects/{other_project['id']}/docs",
                           headers=headers)
    assert resp.status_code == 404, resp.text


def test_project_docs_missing_project_404(auth_client):
    client, headers, _ = auth_client
    resp = client.get("/api/projects/99999999/docs", headers=headers)
    assert resp.status_code == 404

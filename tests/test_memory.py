"""Memory: add, FTS search, dedupe, delete, persistence across reopen."""
from __future__ import annotations

import uuid


def _add(client, headers, title, content):
    return client.post(
        "/api/memory",
        headers=headers,
        json={
            "scope": "long",
            "owner": "tester",
            "kind": "note",
            "title": title,
            "content": content,
        },
    )


def test_memory_add_search_dedupe_delete(auth_client):
    client, headers, _ = auth_client
    marker = f"quokka-{uuid.uuid4().hex[:8]}"
    title = f"Memory about {marker}"
    content = f"The {marker} project prefers deterministic test fixtures."

    r1 = _add(client, headers, title, content)
    assert r1.status_code == 200, r1.text
    mem_id = r1.json()["id"]

    # FTS search finds it by a content word.
    resp = client.get("/api/memory", headers=headers, params={"q": marker})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert any(m["id"] == mem_id for m in items)

    # Dedupe: same content again -> still exactly one row for this marker.
    r2 = _add(client, headers, title, content)
    assert r2.status_code == 200, r2.text
    resp = client.get("/api/memory", headers=headers, params={"q": marker})
    ids = [m["id"] for m in resp.json()["items"]]
    assert len(set(ids)) == 1, f"dedupe failed, got ids {ids}"

    # Delete works.
    resp = client.delete(f"/api/memory/{mem_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    resp = client.get("/api/memory", headers=headers, params={"q": marker})
    assert all(m["id"] != mem_id for m in resp.json()["items"])


def test_memory_persistence_across_reopen(auth_client, data_dir):
    """A new TestClient against the same data dir still finds the memory
    (proves it lives in the on-disk SQLite DB, not process memory)."""
    from fastapi.testclient import TestClient

    client, headers, _ = auth_client
    marker = f"persist-{uuid.uuid4().hex[:8]}"
    r = _add(client, headers, f"Persist {marker}", f"Persistence check {marker}.")
    assert r.status_code == 200, r.text
    mem_id = r.json()["id"]

    from app.main import app

    with TestClient(app) as client2:
        resp = client2.get("/api/memory", headers=headers, params={"q": marker})
        assert resp.status_code == 200
        assert any(m["id"] == mem_id for m in resp.json()["items"])

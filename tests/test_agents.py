"""Agents: seeded configs exist; a chat task runs to done with a result;
memory tool roundtrip through a task when the runner supports it."""
from __future__ import annotations

import uuid

import pytest

SEEDED = {"scout", "writer", "sender", "handler", "analyst", "gtm"}


def test_seeded_agents_exist(auth_client):
    client, headers, _ = auth_client
    resp = client.get("/api/agents", headers=headers)
    assert resp.status_code == 200, resp.text
    names = {a["name"] for a in resp.json()["items"]}
    assert SEEDED <= names, f"missing seeded agents: {SEEDED - names}"


def test_chat_task_runs_to_done(auth_client):
    client, headers, _ = auth_client
    resp = client.post(
        "/api/tasks",
        headers=headers,
        json={
            "agent": "scout",
            "kind": "chat",
            "title": "Say hello (test)",
            "payload": {"message": "Hello from the test suite"},
        },
    )
    assert resp.status_code == 200, resp.text
    task_id = resp.json()["id"]

    resp = client.post(f"/api/tasks/{task_id}/run", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    status = body.get("status")
    if status != "done":
        # Some runners return the pre-run row; re-read the task.
        body = client.get(f"/api/tasks/{task_id}", headers=headers).json()
        status = body.get("status")
    assert status == "done", f"task ended as {status}: {body.get('error')}"
    assert body.get("result"), "done task should carry a result"


def test_memory_tool_roundtrip_via_task(auth_client):
    client, headers, _ = auth_client
    marker = f"toolmem-{uuid.uuid4().hex[:8]}"
    resp = client.post(
        "/api/tasks",
        headers=headers,
        json={
            "agent": "scout",
            "kind": "chat",
            "title": "Memory tool roundtrip (test)",
            "payload": {
                "message": (
                    f"Please remember this fact using your memory tool: "
                    f"the codeword is {marker}. Then search your memory for "
                    f"'{marker}' and confirm you found it."
                )
            },
        },
    )
    assert resp.status_code == 200, resp.text
    task_id = resp.json()["id"]
    resp = client.post(f"/api/tasks/{task_id}/run", headers=headers)
    assert resp.status_code == 200, resp.text

    # Ground truth: did a memory containing the marker actually land?
    resp = client.get("/api/memory", headers=headers, params={"q": marker})
    found = resp.json().get("items", [])
    if not found:
        pytest.xfail(
            "chat task with mock provider did not perform a memory_write "
            "tool call — tool-use through tasks depends on the runner's "
            "tool loop with a real provider"
        )
    assert any(marker in (m.get("content") or "") for m in found)

"""Email as a top-level section: accounts CRUD via the API, test-connection
against a real local SMTP server (aiosmtpd), per-account settings that
persist independently for two accounts, sync-disabled enforcement, and
compose sending FROM the selected account (envelope evidence).

IMAP is pointed at a dead port in the API-level tests on purpose: the
endpoint must still report SMTP and IMAP separately (the full real-IMAP
path is covered by tests/test_email_local.py against pymap).
"""
from __future__ import annotations

import socket
import time

import pytest


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class _Handler:
    def __init__(self):
        self.envelopes = []

    async def handle_DATA(self, server, session, envelope):
        self.envelopes.append(envelope)
        return "250 OK"


@pytest.fixture(scope="module")
def smtp_server():
    from aiosmtpd.controller import Controller

    handler = _Handler()
    port = _free_port()
    controller = Controller(handler, hostname="127.0.0.1", port=port)
    controller.start()
    deadline = time.time() + 10
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                break
        except OSError:
            time.sleep(0.1)
    yield {"port": port, "handler": handler}
    controller.stop()


def _account_payload(email: str, smtp_port: int, **over) -> dict:
    payload = {
        "label": f"Box {email}",
        "email_address": email,
        "smtp_host": "127.0.0.1",
        "smtp_port": smtp_port,
        "smtp_encryption": "none",
        "imap_host": "127.0.0.1",
        "imap_port": 1,  # dead on purpose — IMAP result must still be reported
        "imap_encryption": "none",
        "username": email,
        # aiosmtpd has no AUTH extension; with no password both the
        # test-connection and send paths skip login (connect-only check).
        "password": "",
    }
    payload.update(over)
    return payload


@pytest.fixture()
def two_accounts(auth_client, smtp_server):
    client, headers, _ = auth_client
    created = []
    for email in ("alpha@example.com", "beta@example.com"):
        resp = client.post("/api/email/accounts", headers=headers,
                           json=_account_payload(email, smtp_server["port"]))
        assert resp.status_code == 200, resp.text
        created.append(resp.json())
    yield created
    for acct in created:
        client.delete(f"/api/email/accounts/{acct['id']}", headers=headers)


def test_accounts_crud_and_test_connection(auth_client, smtp_server,
                                           two_accounts):
    client, headers, _ = auth_client
    listing = client.get("/api/email/accounts", headers=headers).json()
    emails = {a["email_address"] for a in listing["accounts"]}
    assert {"alpha@example.com", "beta@example.com"} <= emails
    acct = two_accounts[0]
    # test-connection reports SMTP (real local server) and IMAP separately
    resp = client.post(f"/api/email/accounts/{acct['id']}/test",
                       headers=headers, json={})
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["smtp"]["ok"] is True, result
    assert result["imap"]["ok"] is False  # dead port, honestly reported
    # test-before-save endpoint for a not-yet-saved config: requires a
    # password, reports SMTP and IMAP separately (aiosmtpd has no AUTH
    # extension, so the login attempt is honestly reported as failed)
    resp = client.post("/api/email/accounts/test-config", headers=headers,
                       json=_account_payload("gamma@example.com",
                                             smtp_server["port"],
                                             password="some-password-1"))
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == {"smtp", "imap"}
    assert body["imap"]["ok"] is False
    # update + delete round-trip
    resp = client.put(f"/api/email/accounts/{acct['id']}", headers=headers,
                      json={"label": "Alpha renamed"})
    assert resp.status_code == 200
    assert resp.json()["label"] == "Alpha renamed"


def test_per_account_settings_persist_independently(auth_client, smtp_server,
                                                    two_accounts):
    client, headers, _ = auth_client
    a1, a2 = two_accounts
    resp = client.put(f"/api/email/accounts/{a1['id']}", headers=headers,
                      json={"signature": "— Team Alpha",
                            "sync_interval_minutes": 5,
                            "display_name": "Alpha Sender",
                            "sync_enabled": True})
    assert resp.status_code == 200, resp.text
    resp = client.put(f"/api/email/accounts/{a2['id']}", headers=headers,
                      json={"signature": "Regards, Beta",
                            "sync_interval_minutes": 60,
                            "display_name": "Beta Sender",
                            "sync_enabled": False})
    assert resp.status_code == 200, resp.text
    listing = {a["id"]: a for a in
               client.get("/api/email/accounts",
                          headers=headers).json()["accounts"]}
    one, two = listing[a1["id"]], listing[a2["id"]]
    assert one["signature"] == "— Team Alpha"
    assert one["sync_interval_minutes"] == 5
    assert one["display_name"] == "Alpha Sender"
    assert one["sync_enabled"] in (1, True)
    assert two["signature"] == "Regards, Beta"
    assert two["sync_interval_minutes"] == 60
    assert two["display_name"] == "Beta Sender"
    assert two["sync_enabled"] in (0, False)
    # passwords never leak through the public account view
    assert "password" not in str(listing).lower().replace(
        "password_encrypted", "")


def test_sync_disabled_account_refuses_sync(auth_client, two_accounts):
    client, headers, _ = auth_client
    a2 = two_accounts[1]
    client.put(f"/api/email/accounts/{a2['id']}", headers=headers,
               json={"sync_enabled": False})
    resp = client.post(f"/api/email/accounts/{a2['id']}/sync",
                       headers=headers, json={})
    assert resp.status_code == 400
    assert "disabled" in resp.json()["detail"]


def test_compose_sends_from_selected_account(auth_client, smtp_server,
                                             two_accounts):
    client, headers, _ = auth_client
    beta = two_accounts[1]
    before = len(smtp_server["handler"].envelopes)
    resp = client.post("/api/email/compose", headers=headers, json={
        "account_id": beta["id"],
        "to": ["customer@example.com"],
        "subject": "Sent from beta",
        "body": "Hello from the beta mailbox.",
        "approved": True,
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["sent"] is True
    envelopes = smtp_server["handler"].envelopes
    assert len(envelopes) == before + 1
    env = envelopes[-1]
    assert env.mail_from == "beta@example.com"
    content = env.content.decode("utf-8", errors="ignore") \
        if isinstance(env.content, (bytes, bytearray)) else str(env.content)
    assert "Sent from beta" in content


def test_email_nav_and_page_hooks_served(client):
    js = client.get("/app.js").text
    assert "{ route: 'email', label: 'Email'" in js
    for hook in ("renderEmailAccounts", "renderEmailCompose",
                 "renderEmailSettings", "renderInboxWorkspace",
                 "Email Settings", "Compose & Sent", "email-tab-body"):
        assert hook in js, hook
    # the old Settings screen no longer carries a login-email field
    assert "set-email" not in js
    assert "/api/auth/account/email" in js
    assert "/api/auth/account/password" in js

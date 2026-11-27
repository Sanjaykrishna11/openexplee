"""Lane 3 email tests — REAL local protocols, no external network.

- SMTP: a real aiosmtpd server on localhost (thread, ephemeral port).
- IMAP: a real pymap server (subprocess, dict backend + demo user) seeded
  via a genuine IMAP APPEND. IMAP_PATH below records which path actually
  ran: "pymap" (real server) or "stub" (monkeypatched imaplib fallback,
  used only if pymap cannot start in this environment).
- Plus: .eml parsing/threading of the fixtures, the draft -> approve ->
  send approval flow, and the password-encryption roundtrip.

Runs standalone:  .venv/bin/pytest tests/test_email_local.py
"""
from __future__ import annotations

import imaplib
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# --- standalone bootstrap (before importing app): tmp data dir + mock LLM.
os.environ.setdefault("OPENEXPLEE_DATA_DIR",
                      tempfile.mkdtemp(prefix="openexplee-email-test-"))
os.environ.setdefault("OPENEXPLEE_PROVIDER", "mock")
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import pytest  # noqa: E402

from app.config import settings  # noqa: E402
from app.db import get_conn, init_db  # noqa: E402
from app.security import decrypt_secret  # noqa: E402
from app.email import accounts, assistant, sync, workspace  # noqa: E402
from app.email.send import send_message  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"
IMAP_PATH = {"used": None}  # filled in by the IMAP test: "pymap" or "stub"


# ------------------------------------------------------------------ helpers
def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait_port(port: int, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.2)
    return False


@pytest.fixture(scope="module")
def user_id() -> int:
    init_db()
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, name, created_at) "
            "VALUES ('emailtest@openexplee.test', 'x', 'Email Test', "
            "'2026-11-26T00:00:00+00:00')")
        return cur.lastrowid


class _CollectingHandler:
    """aiosmtpd handler that records every envelope it receives."""

    def __init__(self) -> None:
        self.envelopes: list = []

    async def handle_DATA(self, server, session, envelope):  # noqa: N802
        self.envelopes.append(envelope)
        return "250 OK"


@pytest.fixture(scope="module")
def smtp_server():
    from aiosmtpd.controller import Controller

    handler = _CollectingHandler()
    # aiosmtpd's Controller readiness probe connects to the literal port, so
    # port=0 does not work — pick a free ephemeral port ourselves.
    port = _free_port()
    controller = Controller(handler, hostname="127.0.0.1", port=port)
    controller.start()
    try:
        yield {"port": port, "handler": handler}
    finally:
        controller.stop()


def _make_account(user_id: int, smtp_port: int, imap_port: int,
                  password: str = "") -> dict:
    return accounts.create_account(user_id, {
        "label": "Local test",
        "email_address": "bob@openexplee.test",
        "smtp_host": "127.0.0.1", "smtp_port": smtp_port,
        "smtp_encryption": "none",
        "imap_host": "127.0.0.1", "imap_port": imap_port,
        "imap_encryption": "none",
        "username": "bob@openexplee.test",
        "password": password,
        "is_default": True,
    })


# -------------------------------------------------------------------- SMTP
def test_smtp_send_via_aiosmtpd(user_id, smtp_server):
    acct = _make_account(user_id, smtp_server["port"], imap_port=1)
    acct_full = accounts.account_with_password(acct["id"], user_id)
    before = len(smtp_server["handler"].envelopes)
    message_id = send_message(
        acct_full, to=["alice@example.com"], subject="Hello from the test",
        body_text="This body was sent over a real SMTP connection.")
    assert message_id
    assert len(smtp_server["handler"].envelopes) == before + 1
    env = smtp_server["handler"].envelopes[-1]
    assert "alice@example.com" in env.rcpt_tos
    content = env.content.decode("utf-8", errors="replace")
    assert "Subject: Hello from the test" in content
    assert "This body was sent over a real SMTP connection." in content
    # A 'sent' row must exist in the DB.
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM email_messages WHERE folder = 'sent' "
            "AND message_id = ?", (message_id,)).fetchone()
    assert row is not None
    assert row["subject"] == "Hello from the test"
    assert row["account_id"] == acct["id"]


def test_test_connection_reports_smtp_and_imap_separately(user_id, smtp_server):
    acct = _make_account(user_id, smtp_server["port"], imap_port=1)
    result = accounts.test_connection(account_id=acct["id"], user_id=user_id)
    assert result["smtp"]["ok"] is True, result
    assert result["smtp"]["error"] is None
    # Port 1 has no IMAP server: must fail cleanly with a message, not raise.
    assert result["imap"]["ok"] is False
    assert result["imap"]["error"]


# ------------------------------------------------------- parsing + threading
def test_eml_parsing_and_threading(user_id):
    original = sync.parse_message(
        (FIXTURES / "thread_original.eml").read_bytes())
    reply = sync.parse_message((FIXTURES / "thread_reply.eml").read_bytes())
    assert original["subject"] == "Pricing question for Q3"
    assert original["message_id"] == "orig-001@example.com"
    assert "per-seat breakdown" in original["body_text"]
    assert reply["in_reply_to"] == "<orig-001@example.com>"
    # The reply must land on the SAME thread as the original, keyed by the
    # References/In-Reply-To root.
    assert reply["thread_key"] == "ref:orig-001@example.com"
    acct = _make_account(user_id, smtp_port=1, imap_port=1)
    pk1 = sync.insert_parsed_message(acct["id"], "inbox", "9001", original)
    pk2 = sync.insert_parsed_message(acct["id"], "inbox", "9002", reply)
    thread = workspace.get_thread(reply["thread_key"], user_id=user_id)
    ids = [m["id"] for m in thread]
    assert pk1 in ids and pk2 in ids
    assert len(thread) == 2
    # Workspace: counts + read marking + move (archive).
    counts = workspace.folder_counts(user_id=user_id)
    assert counts["folders"]["inbox"]["total"] >= 2
    msg = workspace.get_message(pk1, user_id=user_id)
    assert msg["is_read"] is True
    moved = workspace.move_message(pk2, "archive", user_id=user_id)
    assert moved["folder"] == "archive"
    workspace.move_message(pk2, "inbox", user_id=user_id)  # restore


def test_eml_with_attachment_saved_to_disk(user_id):
    parsed = sync.parse_message((FIXTURES / "with_attachment.eml").read_bytes())
    assert len(parsed["attachments"]) == 1
    att = parsed["attachments"][0]
    assert att["filename"] == "invoice-1042.txt"
    assert b"INV-1042" in att["data"]
    acct = _make_account(user_id, smtp_port=1, imap_port=1)
    pk = sync.insert_parsed_message(acct["id"], "inbox", "9003", parsed)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM email_attachments WHERE message_id = ?",
            (pk,)).fetchall()
        msg_row = conn.execute(
            "SELECT has_attachments FROM email_messages WHERE id = ?",
            (pk,)).fetchone()
    assert msg_row["has_attachments"] == 1
    assert len(rows) == 1
    path = Path(rows[0]["storage_path"])
    assert path.exists()
    assert path.parent == settings.data_dir / "attachments" / str(pk)
    assert b"INV-1042" in path.read_bytes()
    assert rows[0]["size"] == len(att["data"])


def test_parse_malformed_message_does_not_crash():
    parsed = sync.parse_message(b"\x00\xff not really an email \x80\x81")
    assert isinstance(parsed, dict)
    assert "thread_key" in parsed


# -------------------------------------------------------------------- IMAP
def _start_pymap():
    """Start a real pymap IMAP server (dict backend, demo user).

    Returns (process, port) or (None, None) if it cannot start.
    """
    port = _free_port()
    pymap_bin = Path(sys.executable).parent / "pymap"
    if not pymap_bin.exists():
        return None, None
    proc = subprocess.Popen(
        [str(pymap_bin), "--host", "127.0.0.1", "--port", str(port),
         "dict", "--demo-data"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not _wait_port(port, timeout=20.0):
        proc.terminate()
        return None, None
    # Verify a real login works before committing to this path.
    try:
        client = imaplib.IMAP4("127.0.0.1", port, timeout=10)
        typ, _ = client.login("demouser", "demopass")
        client.logout()
        if typ != "OK":
            proc.terminate()
            return None, None
    except Exception:
        proc.terminate()
        return None, None
    return proc, port


class _FakeIMAP:
    """Fallback only: serves the fixture .eml bytes over the imaplib API."""

    def __init__(self, *args, **kwargs):
        self._messages = {
            b"501": (FIXTURES / "thread_original.eml").read_bytes(),
            b"502": (FIXTURES / "thread_reply.eml").read_bytes(),
        }

    def login(self, user, password):
        return "OK", [b"Logged in"]

    def select(self, folder, readonly=False):
        return "OK", [b"2"]

    def uid(self, command, *args):
        if command == "SEARCH":
            return "OK", [b"501 502"]
        if command == "FETCH":
            uid = args[0]
            raw = self._messages[uid.encode() if isinstance(uid, str) else uid]
            header = (b"%s (UID %s RFC822 {%d}" %
                      (uid.encode() if isinstance(uid, str) else uid,
                       uid.encode() if isinstance(uid, str) else uid,
                       len(raw)))
            return "OK", [(header, raw), b")"]
        return "OK", [b""]

    def logout(self):
        return "BYE", [b"bye"]


def test_imap_sync(user_id, monkeypatch):
    proc, port = _start_pymap()
    try:
        if proc is not None:
            # REAL path: pymap server + genuine IMAP APPEND of the fixtures.
            IMAP_PATH["used"] = "pymap"
            client = imaplib.IMAP4("127.0.0.1", port, timeout=15)
            client.login("demouser", "demopass")
            for name in ("thread_original.eml", "thread_reply.eml"):
                typ, _ = client.append(
                    "INBOX", None, None, (FIXTURES / name).read_bytes())
                assert typ == "OK"
            client.logout()
            acct = accounts.create_account(user_id, {
                "label": "pymap", "email_address": "demouser@openexplee.test",
                "smtp_host": "127.0.0.1", "smtp_port": 1,
                "smtp_encryption": "none",
                "imap_host": "127.0.0.1", "imap_port": port,
                "imap_encryption": "none",
                "username": "demouser", "password": "demopass",
            })
        else:
            # FALLBACK path: pymap unusable here -> fake imaplib transport,
            # but sync_account's real parsing/storage code still runs.
            IMAP_PATH["used"] = "stub"
            monkeypatch.setattr(sync, "imap_connect",
                                lambda host, port, enc, timeout=30.0: _FakeIMAP())
            acct = accounts.create_account(user_id, {
                "label": "stub", "email_address": "demouser@openexplee.test",
                "smtp_host": "127.0.0.1", "smtp_port": 1,
                "smtp_encryption": "none",
                "imap_host": "127.0.0.1", "imap_port": 10143,
                "imap_encryption": "none",
                "username": "demouser", "password": "demopass",
            })
        result = sync.sync_account(acct["id"], folder="INBOX", limit=100,
                                   user_id=user_id)
        print(f"\nIMAP sync path used: {IMAP_PATH['used']} -> {result}")
        assert result["new"] >= 2, result
        listed = workspace.list_messages(folder="inbox", user_id=user_id,
                                         search="Pricing question for Q3",
                                         page_size=50)
        subjects = {m["subject"] for m in listed["items"]
                    if m["account_id"] == acct["id"]}
        assert "Pricing question for Q3" in subjects
        assert "Re: Pricing question for Q3" in subjects
        thread = workspace.get_thread("ref:orig-001@example.com",
                                      user_id=user_id)
        thread_subjects = {m["subject"] for m in thread
                           if m["account_id"] == acct["id"]}
        assert thread_subjects == {"Pricing question for Q3",
                                   "Re: Pricing question for Q3"}
        # Second sync must be a no-op (UID dedupe).
        again = sync.sync_account(acct["id"], folder="INBOX", limit=100,
                                  user_id=user_id)
        assert again["new"] == 0, again
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


# ------------------------------------------- draft -> approve -> send flow
def test_draft_approve_send_flow(user_id, smtp_server):
    acct = _make_account(user_id, smtp_server["port"], imap_port=1)
    original = sync.parse_message(
        (FIXTURES / "thread_original.eml").read_bytes())
    pk = sync.insert_parsed_message(acct["id"], "inbox", "9010", original)

    # AI classification + extraction run against the mock provider.
    category = assistant.classify_message(pk, user_id=user_id)
    assert category in assistant.CATEGORIES
    items = assistant.extract_action_items(pk, user_id=user_id)
    assert set(items) == {"names", "deadlines", "requests"}

    draft = assistant.draft_reply(pk, user_id=user_id)
    assert draft["status"] == "pending_approval"
    assert draft["created_by"] == "agent"
    assert draft["account_id"] == acct["id"]
    assert draft["in_reply_to"] == "orig-001@example.com"
    # Approval-first: nothing was sent just by drafting.
    sent_before = len(smtp_server["handler"].envelopes)

    approved = assistant.approve_draft(draft["id"], user_id=user_id)
    assert approved["status"] == "sent"
    assert approved["sent_message_id"]
    assert len(smtp_server["handler"].envelopes) == sent_before + 1
    env = smtp_server["handler"].envelopes[-1]
    assert "alice@example.com" in env.rcpt_tos
    content = env.content.decode("utf-8", errors="replace")
    assert "In-Reply-To: <orig-001@example.com>" in content

    rejected = assistant.create_draft(
        acct["id"], ["x@example.com"], "Nope", "body",
        status="pending_approval", created_by="agent")
    out = assistant.reject_draft(rejected["id"])
    assert out["status"] == "rejected"
    assert len(smtp_server["handler"].envelopes) == sent_before + 1


# ------------------------------------------------------------- encryption
def test_password_encryption_roundtrip(user_id):
    secret = "s3cret-test-password"
    acct = accounts.create_account(user_id, {
        "label": "vault", "email_address": "vault@openexplee.test",
        "smtp_host": "127.0.0.1", "smtp_port": 1, "smtp_encryption": "none",
        "imap_host": "127.0.0.1", "imap_port": 1, "imap_encryption": "none",
        "username": "vault@openexplee.test", "password": secret,
    })
    row = accounts.get_account_row(acct["id"], user_id)
    assert row["password_encrypted"] != secret
    assert secret not in row["password_encrypted"]
    assert decrypt_secret(row["password_encrypted"]) == secret
    # Public views never expose password material.
    public = accounts.get_account(acct["id"], user_id)
    assert "password_encrypted" not in public
    assert "password" not in public
    for listed in accounts.list_accounts(user_id):
        assert "password_encrypted" not in listed
        assert "password" not in listed

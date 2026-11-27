"""SMTP sending. On success the message is recorded in email_messages with
folder='sent' and the RFC822 Message-ID is returned."""
from __future__ import annotations

import json
import mimetypes
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime, formataddr, make_msgid

from ..db import get_conn
from ..security import decrypt_secret
from .accounts import smtp_connect
from .sync import compute_thread_key


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]
    return [str(v).strip() for v in value if str(v).strip()]


def _account_parts(account) -> dict:
    """Accept an account dict or sqlite Row, with plaintext or encrypted pw."""
    d = dict(account)
    if "password" not in d or not d.get("password"):
        enc = d.get("password_encrypted") or ""
        d["password"] = decrypt_secret(enc) if enc else ""
    return d


def build_mime(account: dict, to, cc, subject: str, body_text: str,
               body_html: str | None = None, in_reply_to: str | None = None,
               references: str | None = None,
               attachments: list | None = None) -> tuple[EmailMessage, str]:
    """Build the EmailMessage; returns (message, message_id_without_brackets)."""
    to_list = _as_list(to)
    cc_list = _as_list(cc)
    msg = EmailMessage()
    from_addr = account.get("email_address") or account.get("username") or ""
    display_name = (account.get("display_name") or "").strip()
    msg["From"] = (formataddr((display_name, from_addr))
                   if display_name else from_addr)
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    msg["Subject"] = subject or ""
    msg["Date"] = format_datetime(datetime.now(timezone.utc))
    domain = from_addr.split("@")[-1] if "@" in from_addr else "openexplee.local"
    raw_msgid = make_msgid(domain=domain)
    msg["Message-ID"] = raw_msgid
    if in_reply_to:
        irt = in_reply_to if in_reply_to.startswith("<") else f"<{in_reply_to}>"
        msg["In-Reply-To"] = irt
    if references:
        msg["References"] = references
    elif in_reply_to:
        irt = in_reply_to if in_reply_to.startswith("<") else f"<{in_reply_to}>"
        msg["References"] = irt

    msg.set_content(body_text or "")
    if body_html:
        msg.add_alternative(body_html, subtype="html")
    for att in attachments or []:
        if isinstance(att, dict):
            filename = att.get("filename") or "attachment"
            data = att.get("data") or att.get("content") or b""
            ctype = att.get("content_type") or \
                mimetypes.guess_type(filename)[0] or "application/octet-stream"
        else:  # treat as a filesystem path
            import os
            filename = os.path.basename(str(att))
            with open(att, "rb") as fh:
                data = fh.read()
            ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        maintype, _, subtype = ctype.partition("/")
        msg.add_attachment(data, maintype=maintype or "application",
                           subtype=subtype or "octet-stream", filename=filename)
    return msg, raw_msgid.strip("<>")


def send_message(account, to, cc=None, subject: str = "", body_text: str = "",
                 body_html: str | None = None, in_reply_to: str | None = None,
                 references: str | None = None,
                 attachments: list | None = None) -> str:
    """Send via the account's SMTP settings; record a 'sent' row.

    Returns the Message-ID (without angle brackets).
    """
    acct = _account_parts(account)
    to_list = _as_list(to)
    cc_list = _as_list(cc)
    if not to_list:
        raise ValueError("send_message: at least one recipient is required")
    msg, message_id = build_mime(acct, to_list, cc_list, subject, body_text,
                                 body_html, in_reply_to, references, attachments)
    recipients = to_list + cc_list
    client = smtp_connect(acct.get("smtp_host") or "",
                          int(acct.get("smtp_port") or 587),
                          acct.get("smtp_encryption") or "ssl")
    try:
        if acct.get("password"):
            client.login(acct.get("username") or acct.get("email_address") or "",
                         acct["password"])
        client.send_message(msg, from_addr=msg["From"], to_addrs=recipients)
    finally:
        try:
            client.quit()
        except Exception:
            try:
                client.close()
            except Exception:
                pass

    participants = [acct.get("email_address") or ""] + recipients
    thread_key = compute_thread_key(subject, participants, references, in_reply_to)
    snippet = " ".join((body_text or "").split())[:200]
    with get_conn() as conn:
        if thread_key.startswith("ref:"):
            # Unify with a root message stored earlier under a 'subj:' key.
            conn.execute(
                "UPDATE email_messages SET thread_key = ? WHERE message_id = ? "
                "AND thread_key != ?",
                (thread_key, thread_key[len("ref:"):], thread_key))
        conn.execute(
            "INSERT INTO email_messages (account_id, folder, uid, message_id, "
            "thread_key, subject, from_addr, to_addrs, cc_addrs, date, body_text, "
            "body_html, snippet, is_read, is_starred, has_attachments, created_at) "
            "VALUES (?, 'sent', NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?)",
            (
                acct.get("id"), message_id, thread_key, subject or "",
                acct.get("email_address") or "",
                json.dumps(to_list), json.dumps(cc_list),
                _now(), body_text or "", body_html or "", snippet,
                1 if attachments else 0, _now(),
            ),
        )
    return message_id

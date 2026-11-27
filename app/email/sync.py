"""IMAP sync + RFC822 parsing + thread-key computation.

Parsing is deliberately defensive: one malformed message must never abort a
whole sync run. Attachments are written under
<data_dir>/attachments/<db message id>/<filename> with metadata rows in
email_attachments.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime

from ..config import settings
from ..db import get_conn
from .accounts import account_with_password, imap_connect

_SUBJECT_PREFIX_RE = re.compile(r"^\s*(re|fwd|fw|aw|sv|antw)\s*(\[\d+\])?\s*:\s*", re.I)
_MSGID_RE = re.compile(r"<[^<>]+>")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_subject(subject: str | None) -> str:
    s = (subject or "").strip()
    prev = None
    while prev != s:
        prev = s
        s = _SUBJECT_PREFIX_RE.sub("", s).strip()
    return s.lower()


def _extract_msgids(header_value: str | None) -> list[str]:
    if not header_value:
        return []
    return [m.strip("<>") for m in _MSGID_RE.findall(str(header_value))]


def compute_thread_key(subject: str | None, participants: list[str],
                       references: str | None = None,
                       in_reply_to: str | None = None) -> str:
    """Thread key: References/In-Reply-To root when present, else a hash of
    the normalized subject + sorted participant addresses."""
    refs = _extract_msgids(references)
    if refs:
        return f"ref:{refs[0]}"
    irt = _extract_msgids(in_reply_to)
    if irt:
        return f"ref:{irt[0]}"
    people = sorted({p.strip().lower() for p in participants if p and p.strip()})
    basis = f"{normalize_subject(subject)}|{'|'.join(people)}"
    return "subj:" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:32]


def _decode_header_value(msg, name: str) -> str:
    raw = msg.get(name)
    if raw is None:
        return ""
    try:
        return str(raw)
    except Exception:
        return ""


def parse_message(raw: bytes) -> dict:
    """Parse raw RFC822 bytes into a plain dict (attachments as byte tuples).

    Returns keys: message_id, subject, from_addr, to_addrs, cc_addrs, date,
    body_text, body_html, snippet, references, in_reply_to, thread_key,
    attachments: [{filename, content_type, data(bytes)}].
    """
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    subject = _decode_header_value(msg, "Subject")
    from_addr = _decode_header_value(msg, "From")
    to_addrs = [addr for _, addr in getaddresses(msg.get_all("To", []))] \
        if msg.get_all("To") else []
    cc_addrs = [addr for _, addr in getaddresses(msg.get_all("Cc", []))] \
        if msg.get_all("Cc") else []
    # policy.default already unfolds/decodes address headers to str via get_all
    if not to_addrs:
        raw_to = _decode_header_value(msg, "To")
        to_addrs = [a.strip() for a in raw_to.split(",") if a.strip()]
    if not cc_addrs:
        raw_cc = _decode_header_value(msg, "Cc")
        cc_addrs = [a.strip() for a in raw_cc.split(",") if a.strip()]

    message_id = _decode_header_value(msg, "Message-ID").strip().strip("<>")
    references = _decode_header_value(msg, "References")
    in_reply_to = _decode_header_value(msg, "In-Reply-To")

    date_str = ""
    raw_date = msg.get("Date")
    if raw_date is not None:
        try:
            dt = parsedate_to_datetime(str(raw_date))
            if dt is not None:
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                date_str = dt.astimezone(timezone.utc).isoformat()
        except Exception:
            date_str = str(raw_date)

    body_text = ""
    body_html = ""
    attachments: list[dict] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = (part.get_content_disposition() or "").lower()
            filename = part.get_filename()
            if disp == "attachment" or filename:
                try:
                    payload = part.get_payload(decode=True) or b""
                except Exception:
                    payload = b""
                attachments.append({
                    "filename": filename or "attachment",
                    "content_type": ctype,
                    "data": payload,
                })
            elif ctype == "text/plain" and not body_text:
                try:
                    body_text = part.get_content() or ""
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    body_text = payload.decode("utf-8", errors="replace")
            elif ctype == "text/html" and not body_html:
                try:
                    body_html = part.get_content() or ""
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    body_html = payload.decode("utf-8", errors="replace")
    else:
        ctype = msg.get_content_type()
        filename = msg.get_filename()
        if filename:
            try:
                payload = msg.get_payload(decode=True) or b""
            except Exception:
                payload = b""
            attachments.append({"filename": filename, "content_type": ctype,
                                "data": payload})
        elif ctype == "text/html":
            try:
                body_html = msg.get_content() or ""
            except Exception:
                payload = msg.get_payload(decode=True) or b""
                body_html = payload.decode("utf-8", errors="replace")
        else:
            try:
                body_text = msg.get_content() or ""
            except Exception:
                payload = msg.get_payload(decode=True) or b""
                body_text = payload.decode("utf-8", errors="replace")

    if not isinstance(body_text, str):
        body_text = str(body_text)
    if not isinstance(body_html, str):
        body_html = str(body_html)
    snippet_source = body_text or re.sub(r"<[^>]+>", " ", body_html)
    snippet = " ".join(snippet_source.split())[:200]

    from_addrs = [addr for _, addr in getaddresses([from_addr])] if from_addr else []
    participants = from_addrs + to_addrs + cc_addrs
    thread_key = compute_thread_key(subject, participants, references, in_reply_to)

    return {
        "message_id": message_id,
        "subject": subject,
        "from_addr": from_addr,
        "to_addrs": to_addrs,
        "cc_addrs": cc_addrs,
        "date": date_str,
        "body_text": body_text,
        "body_html": body_html,
        "snippet": snippet,
        "references": references,
        "in_reply_to": in_reply_to,
        "thread_key": thread_key,
        "attachments": attachments,
    }


def _safe_filename(name: str) -> str:
    base = os.path.basename(name or "attachment").strip() or "attachment"
    return re.sub(r"[^A-Za-z0-9._-]+", "_", base)[:120] or "attachment"


def insert_parsed_message(account_id: int, folder: str, uid: str | None,
                          parsed: dict) -> int:
    """Insert one parsed message (+ attachment files/rows). Returns row id.

    Thread unification: a root message has no References, so it first gets a
    'subj:' key, while its replies get 'ref:<root-id>'. Whichever arrives
    second adopts/merges into the 'ref:' key so a thread is never split.
    """
    thread_key = parsed.get("thread_key")
    message_id = parsed.get("message_id") or ""
    with get_conn() as conn:
        if message_id:
            # Replies to this message may already be stored under ref:<id>.
            row = conn.execute(
                "SELECT thread_key FROM email_messages WHERE thread_key = ? "
                "LIMIT 1", (f"ref:{message_id}",)).fetchone()
            if row is not None:
                thread_key = row["thread_key"]
                parsed = {**parsed, "thread_key": thread_key}
        if thread_key and thread_key.startswith("ref:"):
            # The root may already be stored under a 'subj:' key; rethread it.
            root_id = thread_key[len("ref:"):]
            if root_id and root_id != message_id:
                conn.execute(
                    "UPDATE email_messages SET thread_key = ? "
                    "WHERE message_id = ? AND thread_key != ?",
                    (thread_key, root_id, thread_key))
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO email_messages (account_id, folder, uid, message_id, "
            "thread_key, subject, from_addr, to_addrs, cc_addrs, date, body_text, "
            "body_html, snippet, is_read, is_starred, has_attachments, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)",
            (
                account_id, folder, uid, parsed.get("message_id") or None,
                parsed.get("thread_key"), parsed.get("subject") or "",
                parsed.get("from_addr") or "",
                json.dumps(parsed.get("to_addrs") or []),
                json.dumps(parsed.get("cc_addrs") or []),
                parsed.get("date") or "",
                parsed.get("body_text") or "",
                parsed.get("body_html") or "",
                parsed.get("snippet") or "",
                1 if parsed.get("attachments") else 0,
                _now(),
            ),
        )
        message_pk = cur.lastrowid
    attachments = parsed.get("attachments") or []
    if attachments:
        attach_dir = settings.data_dir / "attachments" / str(message_pk)
        attach_dir.mkdir(parents=True, exist_ok=True)
        with get_conn() as conn:
            for att in attachments:
                fname = _safe_filename(att.get("filename") or "attachment")
                path = attach_dir / fname
                counter = 1
                while path.exists():
                    stem, dot, ext = fname.partition(".")
                    path = attach_dir / (f"{stem}_{counter}{dot}{ext}" if dot
                                         else f"{fname}_{counter}")
                    counter += 1
                data = att.get("data") or b""
                path.write_bytes(data)
                conn.execute(
                    "INSERT INTO email_attachments (message_id, filename, "
                    "content_type, size, storage_path) VALUES (?, ?, ?, ?, ?)",
                    (message_pk, fname, att.get("content_type") or
                     "application/octet-stream", len(data), str(path)),
                )
    return message_pk


_LOCAL_FOLDER_MAP = {"INBOX": "inbox", "SENT": "sent", "SENT MESSAGES": "sent",
                     "DRAFTS": "drafts", "TRASH": "trash", "SPAM": "spam",
                     "JUNK": "spam", "ARCHIVE": "archive"}


def _local_folder(imap_folder: str) -> str:
    return _LOCAL_FOLDER_MAP.get(imap_folder.upper(), imap_folder.lower())


def _sync_one_folder(acct: dict, account_id: int, imap_folder: str,
                     limit: int, result: dict) -> None:
    local_folder = _local_folder(imap_folder)
    client = imap_connect(acct.get("imap_host") or "",
                          int(acct.get("imap_port") or 993),
                          acct.get("imap_encryption") or "ssl")
    try:
        client.login(acct.get("username") or acct.get("email_address") or "",
                     acct.get("password") or "")
        typ, _ = client.select(imap_folder, readonly=True)
        if typ != "OK":
            result["errors"].append(f"{imap_folder}: could not select folder")
            return
        typ, data = client.uid("SEARCH", None, "ALL")
        if typ != "OK" or not data or not data[0]:
            return
        uids = data[0].split()
        # newest first, capped
        uids = list(reversed(uids))[: max(limit, 0)] if limit else list(reversed(uids))
        with get_conn() as conn:
            existing = {
                r[0] for r in conn.execute(
                    "SELECT uid FROM email_messages WHERE account_id = ? AND folder = ? "
                    "AND uid IS NOT NULL",
                    (account_id, local_folder),
                ).fetchall()
            }
        for uid_b in uids:
            uid = uid_b.decode("ascii", errors="replace")
            if uid in existing:
                continue
            result["fetched"] += 1
            try:
                typ, fetch_data = client.uid("FETCH", uid, "(RFC822)")
                if typ != "OK" or not fetch_data:
                    result["errors"].append(f"{imap_folder}/{uid}: fetch failed")
                    continue
                raw = None
                for item in fetch_data:
                    if isinstance(item, tuple) and len(item) >= 2 and \
                            isinstance(item[1], (bytes, bytearray)):
                        raw = bytes(item[1])
                        break
                if raw is None:
                    result["errors"].append(f"{imap_folder}/{uid}: empty fetch")
                    continue
                parsed = parse_message(raw)
                insert_parsed_message(account_id, local_folder, uid, parsed)
                result["new"] += 1
            except Exception as exc:  # one bad message must not kill the sync
                result["errors"].append(f"{imap_folder}/{uid}: {exc}")
    finally:
        try:
            client.logout()
        except Exception:
            pass


def sync_account(account_id: int, folder: str = "INBOX", limit: int = 100,
                 sync_sent: bool = False, user_id: int | None = None) -> dict:
    """Sync an IMAP folder into email_messages. Returns {fetched, new, errors}."""
    acct = account_with_password(account_id, user_id)
    if acct is None:
        raise LookupError(f"Email account {account_id} not found")
    result: dict = {"fetched": 0, "new": 0, "errors": []}
    folders = [folder]
    if sync_sent and folder.upper() != "SENT":
        folders.append("Sent")
    for imap_folder in folders:
        try:
            _sync_one_folder(acct, account_id, imap_folder, limit, result)
        except Exception as exc:
            result["errors"].append(f"{imap_folder}: {exc}")
    return result

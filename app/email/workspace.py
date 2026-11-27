"""Local email workspace queries: list/get/thread/move/counts.

Folders are local labels on email_messages.folder ('inbox', 'sent',
'archive', 'trash', 'spam', 'drafts'); starring is the is_starred flag.
move_message also makes a best-effort IMAP move, but the local folder field
is the source of truth and an IMAP failure never fails the operation.
"""
from __future__ import annotations

import json

from ..db import get_conn
from .accounts import account_with_password, imap_connect

_MESSAGE_FIELDS = (
    "id", "account_id", "folder", "uid", "message_id", "thread_key", "subject",
    "from_addr", "to_addrs", "cc_addrs", "date", "snippet", "is_read",
    "is_starred", "has_attachments", "ai_summary", "ai_category", "created_at",
)


def _row_to_dict(row, include_body: bool = False) -> dict:
    d = dict(row)
    out = {k: d.get(k) for k in _MESSAGE_FIELDS}
    for key in ("to_addrs", "cc_addrs"):
        try:
            out[key] = json.loads(d.get(key) or "[]")
        except (ValueError, TypeError):
            out[key] = []
    out["is_read"] = bool(d.get("is_read"))
    out["is_starred"] = bool(d.get("is_starred"))
    out["has_attachments"] = bool(d.get("has_attachments"))
    if include_body:
        out["body_text"] = d.get("body_text") or ""
        out["body_html"] = d.get("body_html") or ""
    return out


def _account_scope(user_id: int | None) -> tuple[str, list]:
    """SQL fragment restricting messages to accounts owned by user_id."""
    if user_id is None:
        return "", []
    return " AND m.account_id IN (SELECT id FROM email_accounts WHERE user_id = ?)", [user_id]


def list_messages(folder: str | None = None, search: str | None = None,
                  starred: bool | None = None, thread_key: str | None = None,
                  account_id: int | None = None, user_id: int | None = None,
                  account_ids=None, unread_only: bool = False, page: int = 1,
                  page_size: int = 50) -> dict:
    """Paginated message list. Returns {items, total, page, page_size}.

    `account_ids` (optional iterable) restricts to a SET of accounts — used
    for the per-project inbox filter (all accounts bound to one project).
    An empty set matches nothing.
    """
    page = max(1, int(page or 1))
    page_size = min(200, max(1, int(page_size or 50)))
    where: list[str] = []
    params: list = []
    scope_sql, scope_params = _account_scope(user_id)
    if scope_sql:
        where.append("1=1" + scope_sql)
        params.extend(scope_params)
    if folder:
        where.append("m.folder = ?")
        params.append(folder)
    if account_id is not None:
        where.append("m.account_id = ?")
        params.append(account_id)
    if account_ids is not None:
        ids = [int(a) for a in account_ids]
        if ids:
            where.append(f"m.account_id IN ({', '.join('?' for _ in ids)})")
            params.extend(ids)
        else:
            where.append("1 = 0")
    if starred:
        where.append("m.is_starred = 1")
    if unread_only:
        where.append("m.is_read = 0")
    if thread_key:
        where.append("m.thread_key = ?")
        params.append(thread_key)
    if search:
        where.append("(m.subject LIKE ? OR m.from_addr LIKE ? OR m.snippet LIKE ? "
                     "OR m.body_text LIKE ?)")
        like = f"%{search}%"
        params.extend([like, like, like, like])
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    with get_conn() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM email_messages m{where_sql}", params
        ).fetchone()[0]
        rows = conn.execute(
            f"SELECT m.* FROM email_messages m{where_sql} "
            "ORDER BY COALESCE(NULLIF(m.date, ''), m.created_at) DESC, m.id DESC "
            "LIMIT ? OFFSET ?",
            (*params, page_size, (page - 1) * page_size),
        ).fetchall()
    return {
        "items": [_row_to_dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def get_message(message_pk: int, user_id: int | None = None,
                mark_read: bool = True) -> dict | None:
    scope_sql, scope_params = _account_scope(user_id)
    with get_conn() as conn:
        row = conn.execute(
            f"SELECT m.* FROM email_messages m WHERE m.id = ?{scope_sql}",
            (message_pk, *scope_params),
        ).fetchone()
        if row is None:
            return None
        if mark_read and not row["is_read"]:
            conn.execute("UPDATE email_messages SET is_read = 1 WHERE id = ?",
                         (message_pk,))
            row = conn.execute(
                "SELECT * FROM email_messages WHERE id = ?", (message_pk,)
            ).fetchone()
        attachments = conn.execute(
            "SELECT id, filename, content_type, size, storage_path "
            "FROM email_attachments WHERE message_id = ? ORDER BY id",
            (message_pk,),
        ).fetchall()
    out = _row_to_dict(row, include_body=True)
    out["attachments"] = [dict(a) for a in attachments]
    return out


def get_thread(thread_key: str, user_id: int | None = None) -> list[dict]:
    scope_sql, scope_params = _account_scope(user_id)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT m.* FROM email_messages m WHERE m.thread_key = ?{scope_sql} "
            "ORDER BY COALESCE(NULLIF(m.date, ''), m.created_at) ASC, m.id ASC",
            (thread_key, *scope_params),
        ).fetchall()
    return [_row_to_dict(r, include_body=True) for r in rows]


_IMAP_FOLDER_NAMES = {"inbox": "INBOX", "sent": "Sent", "archive": "Archive",
                      "trash": "Trash", "spam": "Spam", "drafts": "Drafts"}


def _best_effort_imap_move(row, target_folder: str) -> None:
    """Try to mirror a local move on the server; swallow every failure."""
    try:
        if not row["uid"] or not row["account_id"]:
            return
        acct = account_with_password(row["account_id"])
        if acct is None:
            return
        dest = _IMAP_FOLDER_NAMES.get(target_folder, target_folder)
        src = _IMAP_FOLDER_NAMES.get(row["folder"] or "", row["folder"] or "INBOX")
        client = imap_connect(acct.get("imap_host") or "",
                              int(acct.get("imap_port") or 993),
                              acct.get("imap_encryption") or "ssl")
        try:
            client.login(acct.get("username") or acct.get("email_address") or "",
                         acct.get("password") or "")
            if client.select(src)[0] != "OK":
                return
            uid = str(row["uid"])
            # COPY + mark deleted + expunge (widest-compatible move).
            if client.uid("COPY", uid, dest)[0] == "OK":
                client.uid("STORE", uid, "+FLAGS", "(\\Deleted)")
                client.expunge()
        finally:
            try:
                client.logout()
            except Exception:
                pass
    except Exception:
        pass


def move_message(message_pk: int, folder: str, user_id: int | None = None) -> dict | None:
    """Move a message to a local folder (archive/trash/restore = folder names
    'archive'/'trash'/'inbox'). Best-effort IMAP mirror, never fatal."""
    scope_sql, scope_params = _account_scope(user_id)
    with get_conn() as conn:
        row = conn.execute(
            f"SELECT m.* FROM email_messages m WHERE m.id = ?{scope_sql}",
            (message_pk, *scope_params),
        ).fetchone()
        if row is None:
            return None
        conn.execute("UPDATE email_messages SET folder = ? WHERE id = ?",
                     (folder, message_pk))
    _best_effort_imap_move(row, folder)
    return get_message(message_pk, user_id=user_id, mark_read=False)


def set_starred(message_pk: int, starred: bool,
                user_id: int | None = None) -> dict | None:
    scope_sql, scope_params = _account_scope(user_id)
    with get_conn() as conn:
        row = conn.execute(
            f"SELECT m.id FROM email_messages m WHERE m.id = ?{scope_sql}",
            (message_pk, *scope_params),
        ).fetchone()
        if row is None:
            return None
        conn.execute("UPDATE email_messages SET is_starred = ? WHERE id = ?",
                     (1 if starred else 0, message_pk))
    return get_message(message_pk, user_id=user_id, mark_read=False)


def folder_counts(user_id: int | None = None,
                  account_id: int | None = None,
                  account_ids=None) -> dict:
    """{folders: {name: {total, unread}}, starred: n, total: n}

    `account_ids` (optional iterable) restricts counts to a SET of accounts
    (per-project inbox filter); an empty set counts nothing.
    """
    scope_sql, scope_params = _account_scope(user_id)
    extra = ""
    params: list = list(scope_params)
    if account_id is not None:
        extra = " AND m.account_id = ?"
        params.append(account_id)
    if account_ids is not None:
        ids = [int(a) for a in account_ids]
        if ids:
            extra += f" AND m.account_id IN ({', '.join('?' for _ in ids)})"
            params.extend(ids)
        else:
            extra += " AND 1 = 0"
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT m.folder AS folder, COUNT(*) AS total, "
            "SUM(CASE WHEN m.is_read = 0 THEN 1 ELSE 0 END) AS unread "
            f"FROM email_messages m WHERE 1=1{scope_sql}{extra} GROUP BY m.folder",
            params,
        ).fetchall()
        starred = conn.execute(
            "SELECT COUNT(*) FROM email_messages m "
            f"WHERE m.is_starred = 1{scope_sql}{extra}",
            params,
        ).fetchone()[0]
    folders = {}
    total_all = 0
    for r in rows:
        folders[r["folder"] or "inbox"] = {
            "total": r["total"], "unread": r["unread"] or 0,
        }
        total_all += r["total"]
    for name in ("inbox", "sent", "drafts", "archive", "trash", "spam"):
        folders.setdefault(name, {"total": 0, "unread": 0})
    return {"folders": folders, "starred": starred, "total": total_all}

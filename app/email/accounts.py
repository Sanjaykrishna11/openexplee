"""Email account management + raw SMTP/IMAP connection helpers.

Passwords are stored ONLY as Fernet tokens (app.security.encrypt_secret) and
are never included in any dict returned to API layers.
"""
from __future__ import annotations

import imaplib
import smtplib
import ssl
from datetime import datetime, timezone

from ..db import get_conn
from ..security import decrypt_secret, encrypt_secret

ENCRYPTION_MODES = ("ssl", "starttls", "none")

_PUBLIC_FIELDS = (
    "id", "user_id", "label", "email_address",
    "smtp_host", "smtp_port", "smtp_encryption",
    "imap_host", "imap_port", "imap_encryption",
    "username", "is_default", "created_at", "project_id",
    "display_name", "signature", "sync_enabled", "sync_interval_minutes",
    "last_sync_at", "last_error", "last_test_ok", "last_test_at",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _public(row) -> dict:
    """Strip secrets from an account row before it leaves this layer."""
    if row is None:
        return {}
    d = dict(row)
    return {k: d.get(k) for k in _PUBLIC_FIELDS}


def _validate_encryption(value: str | None, default: str = "ssl") -> str:
    v = (value or default).strip().lower()
    if v not in ENCRYPTION_MODES:
        raise ValueError(
            f"Invalid encryption mode {value!r}; expected one of {ENCRYPTION_MODES}"
        )
    return v


# ------------------------------------------------------------ connections
def smtp_connect(host: str, port: int, encryption: str, timeout: float = 20.0):
    """Return a connected (not yet logged-in) SMTP client per encryption mode."""
    encryption = _validate_encryption(encryption)
    if encryption == "ssl":
        return smtplib.SMTP_SSL(host, port, timeout=timeout,
                                context=ssl.create_default_context())
    client = smtplib.SMTP(host, port, timeout=timeout)
    if encryption == "starttls":
        client.starttls(context=ssl.create_default_context())
    return client


def imap_connect(host: str, port: int, encryption: str, timeout: float = 30.0):
    """Return a connected (not yet logged-in) IMAP client per encryption mode."""
    encryption = _validate_encryption(encryption)
    if encryption == "ssl":
        return imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(),
                                 timeout=timeout)
    client = imaplib.IMAP4(host, port, timeout=timeout)
    if encryption == "starttls":
        client.starttls(ssl_context=ssl.create_default_context())
    return client


# ------------------------------------------------------------------- CRUD
def _validate_project_id(conn, project_id) -> int | None:
    """Normalise a project binding: None stays None (global account);
    anything else must reference an existing project."""
    if project_id is None:
        return None
    pid = int(project_id)
    row = conn.execute("SELECT id FROM projects WHERE id = ?", (pid,)).fetchone()
    if row is None:
        raise ValueError(f"project {pid} does not exist")
    return pid


def create_account(user_id: int, data: dict) -> dict:
    """Create an email account. `data['password']` is stored encrypted only.

    `data['project_id']` (optional) binds the account to one project;
    None/absent means a global account usable by every project.
    """
    password = data.get("password") or ""
    smtp_enc = _validate_encryption(data.get("smtp_encryption"), "ssl")
    imap_enc = _validate_encryption(data.get("imap_encryption"), "ssl")
    is_default = 1 if data.get("is_default") else 0
    with get_conn() as conn:
        project_id = _validate_project_id(conn, data.get("project_id"))
        if is_default:
            conn.execute("UPDATE email_accounts SET is_default = 0 WHERE user_id = ?",
                         (user_id,))
        cur = conn.execute(
            "INSERT INTO email_accounts (user_id, label, email_address, smtp_host, "
            "smtp_port, smtp_encryption, imap_host, imap_port, imap_encryption, "
            "username, password_encrypted, is_default, created_at, project_id, "
            "display_name, signature, sync_enabled, sync_interval_minutes) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                data.get("label") or data.get("email_address") or "",
                data.get("email_address") or "",
                data.get("smtp_host") or "",
                int(data.get("smtp_port") or (465 if smtp_enc == "ssl" else 587)),
                smtp_enc,
                data.get("imap_host") or "",
                int(data.get("imap_port") or (993 if imap_enc == "ssl" else 143)),
                imap_enc,
                data.get("username") or data.get("email_address") or "",
                encrypt_secret(password),
                is_default,
                _now(),
                project_id,
                data.get("display_name") or "",
                data.get("signature") or "",
                0 if data.get("sync_enabled") is False else 1,
                int(data.get("sync_interval_minutes") or 15),
            ),
        )
        account_id = cur.lastrowid
    return get_account(account_id, user_id=user_id)


def list_accounts(user_id: int, project_id=None) -> list[dict]:
    """List a user's accounts. `project_id` optionally filters: an int keeps
    only accounts bound to that project; the string "global" keeps only
    unassigned (project_id IS NULL) accounts."""
    sql = "SELECT * FROM email_accounts WHERE user_id = ?"
    params: list = [user_id]
    if project_id is not None:
        if project_id == "global":
            sql += " AND project_id IS NULL"
        else:
            sql += " AND project_id = ?"
            params.append(int(project_id))
    sql += " ORDER BY id"
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_public(r) for r in rows]


def get_account_row(account_id: int, user_id: int | None = None):
    """Internal: full row INCLUDING password_encrypted. Never serialize this."""
    with get_conn() as conn:
        if user_id is not None:
            return conn.execute(
                "SELECT * FROM email_accounts WHERE id = ? AND user_id = ?",
                (account_id, user_id),
            ).fetchone()
        return conn.execute(
            "SELECT * FROM email_accounts WHERE id = ?", (account_id,)
        ).fetchone()


def get_account(account_id: int, user_id: int | None = None) -> dict:
    return _public(get_account_row(account_id, user_id))


def account_with_password(account_id: int, user_id: int | None = None) -> dict | None:
    """Internal: account dict plus decrypted 'password' for protocol layers."""
    row = get_account_row(account_id, user_id)
    if row is None:
        return None
    d = dict(row)
    d["password"] = decrypt_secret(d.pop("password_encrypted", "") or "")
    return d


def update_account(account_id: int, user_id: int, data: dict) -> dict:
    row = get_account_row(account_id, user_id)
    if row is None:
        raise LookupError(f"Email account {account_id} not found")
    fields: dict = {}
    for key in ("label", "email_address", "smtp_host", "imap_host", "username",
                "display_name", "signature"):
        if key in data and data[key] is not None:
            fields[key] = data[key]
    for key in ("smtp_port", "imap_port", "sync_interval_minutes"):
        if key in data and data[key] is not None:
            fields[key] = int(data[key])
    if data.get("sync_enabled") is not None:
        fields["sync_enabled"] = 1 if data["sync_enabled"] else 0
    for key in ("smtp_encryption", "imap_encryption"):
        if key in data and data[key] is not None:
            fields[key] = _validate_encryption(data[key])
    if data.get("password"):
        fields["password_encrypted"] = encrypt_secret(data["password"])
    if "is_default" in data and data["is_default"] is not None:
        fields["is_default"] = 1 if data["is_default"] else 0
    # project_id is handled separately: an explicit None means "unbind"
    # (make global), which the generic `is not None` field loop would skip.
    project_given = "project_id" in data
    project_id = None
    if not fields and not project_given:
        return _public(row)
    with get_conn() as conn:
        if project_given:
            project_id = _validate_project_id(conn, data.get("project_id"))
            fields["project_id"] = project_id
        if fields.get("is_default"):
            conn.execute("UPDATE email_accounts SET is_default = 0 WHERE user_id = ?",
                         (user_id,))
        assignments = ", ".join(f"{k} = ?" for k in fields)
        conn.execute(
            f"UPDATE email_accounts SET {assignments} WHERE id = ? AND user_id = ?",
            (*fields.values(), account_id, user_id),
        )
    return get_account(account_id, user_id=user_id)


def record_sync_result(account_id: int, ok: bool,
                       error: str | None = None) -> None:
    """Persist per-account sync status (last sync time / last error) so the
    Email page can show it. Never raises — status bookkeeping must not
    break a sync."""
    try:
        with get_conn() as conn:
            if ok:
                conn.execute(
                    "UPDATE email_accounts SET last_sync_at = ?, "
                    "last_error = NULL WHERE id = ?",
                    (_now(), account_id))
            else:
                conn.execute(
                    "UPDATE email_accounts SET last_error = ? WHERE id = ?",
                    ((error or "sync failed")[:500], account_id))
    except Exception:
        pass


def record_test_result(account_id: int, ok: bool) -> None:
    """Persist the last connection-test outcome for an account."""
    try:
        with get_conn() as conn:
            conn.execute(
                "UPDATE email_accounts SET last_test_ok = ?, "
                "last_test_at = ? WHERE id = ?",
                (1 if ok else 0, _now(), account_id))
    except Exception:
        pass


def delete_account(account_id: int, user_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM email_accounts WHERE id = ? AND user_id = ?",
            (account_id, user_id),
        )
        return cur.rowcount > 0


def get_default_account(user_id: int) -> dict | None:
    """Internal (with decrypted password): the user's default/first account."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM email_accounts WHERE user_id = ? "
            "ORDER BY is_default DESC, id LIMIT 1",
            (user_id,),
        ).fetchone()
    if row is None:
        return None
    d = dict(row)
    d["password"] = decrypt_secret(d.pop("password_encrypted", "") or "")
    return d


def resolve_account_for_project(user_id: int, project_id) -> dict | None:
    """Internal (with decrypted password): the account to send from for a
    project. Prefers accounts bound to the project (is_default first, then
    lowest id); falls back to the user's default account. project_id=None
    (or a project with no bound accounts) resolves to the default."""
    if project_id is not None:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM email_accounts WHERE user_id = ? AND project_id = ? "
                "ORDER BY is_default DESC, id LIMIT 1",
                (user_id, int(project_id)),
            ).fetchone()
        if row is not None:
            d = dict(row)
            d["password"] = decrypt_secret(d.pop("password_encrypted", "") or "")
            return d
    return get_default_account(user_id)


# ---------------------------------------------------------- test connection
def test_connection(account_id: int | None = None, config: dict | None = None,
                    user_id: int | None = None) -> dict:
    """Try SMTP login and IMAP login separately.

    Accepts either a stored account id or a raw config dict (keys like
    create_account's data, including plaintext 'password'). Returns
    {"smtp": {"ok": bool, "error": str|None}, "imap": {...}}.
    """
    if config is None:
        if account_id is None:
            raise ValueError("test_connection needs account_id or config")
        acct = account_with_password(account_id, user_id)
        if acct is None:
            raise LookupError(f"Email account {account_id} not found")
        config = acct
    username = config.get("username") or config.get("email_address") or ""
    password = config.get("password") or ""

    result: dict = {}
    # --- SMTP ---
    try:
        client = smtp_connect(config.get("smtp_host") or "",
                              int(config.get("smtp_port") or 587),
                              config.get("smtp_encryption") or "ssl")
        try:
            if password:
                client.login(username, password)
        finally:
            try:
                client.quit()
            except Exception:
                client.close()
        result["smtp"] = {"ok": True, "error": None}
    except Exception as exc:
        result["smtp"] = {"ok": False, "error": f"SMTP: {exc}"}
    # --- IMAP ---
    try:
        client = imap_connect(config.get("imap_host") or "",
                              int(config.get("imap_port") or 993),
                              config.get("imap_encryption") or "ssl")
        try:
            if password:
                client.login(username, password)
        finally:
            try:
                client.logout()
            except Exception:
                pass
        result["imap"] = {"ok": True, "error": None}
    except Exception as exc:
        result["imap"] = {"ok": False, "error": f"IMAP: {exc}"}
    return result

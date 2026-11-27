"""Passwords (argon2), secret encryption (Fernet) and cookie/Bearer sessions."""
from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet
from fastapi import HTTPException, Request

from .config import settings
from .db import get_conn

# Low-end-friendly argon2 parameters: memory_cost is lowered to 32 MiB
# (the argon2-cffi default is 64 MiB) so hashing stays cheap on small VPS
# instances and old laptops, with time/parallelism kept at sane OWASP-grade
# values. The parameters are stored inside each hash string, so hashes
# created with the old default parameters keep verifying unchanged.
_ph = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=2)
SESSION_COOKIE = "oe_session"
SESSION_TTL_DAYS = 30


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, Exception):
        return False


# ------------------------------------------------------------------- Fernet
def _fernet() -> Fernet:
    digest = hashlib.sha256(settings.secret_key.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_secret(plaintext: str) -> str:
    if plaintext is None:
        return ""
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except Exception:
        return ""


# ----------------------------------------------------------------- sessions
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id: int) -> str:
    """Create a session row and return the raw (unhashed) token."""
    token = secrets.token_urlsafe(48)
    now = _now()
    expires = now + timedelta(days=SESSION_TTL_DAYS)
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO sessions (user_id, token_hash, created_at, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (user_id, _hash_token(token), now.isoformat(), expires.isoformat()),
        )
    return token


def delete_session(token: str) -> None:
    if not token:
        return
    with get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))


def revoke_other_sessions(user_id: int, keep_token: str | None) -> int:
    """Delete every session of a user except the one identified by
    `keep_token` (raw token). Returns how many were revoked. Used after a
    password change: the current session survives, all others are signed
    out."""
    keep_hash = _hash_token(keep_token) if keep_token else ""
    with get_conn() as conn:
        cur = conn.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
            (user_id, keep_hash),
        )
        return cur.rowcount or 0


def _token_from_request(request: Request) -> str | None:
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        return cookie
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_user_from_token(token: str | None):
    if not token:
        return None
    token_hash = _hash_token(token)
    with get_conn() as conn:
        # One JOIN returns the user row AND the session expiry (previously
        # two separate SELECTs on the sessions table).
        row = conn.execute(
            "SELECT u.id, u.email, u.password_hash, u.name, u.created_at, "
            "s.expires_at AS session_expires_at "
            "FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = ?",
            (token_hash,),
        ).fetchone()
        if row is None:
            return None
        expires_at = row["session_expires_at"]
        if expires_at:
            try:
                exp = datetime.fromisoformat(expires_at)
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if exp < _now():
                    conn.execute(
                        "DELETE FROM sessions WHERE token_hash = ?",
                        (token_hash,),
                    )
                    return None
            except ValueError:
                pass
        return row


def get_current_user(request: Request):
    """FastAPI dependency: return the authenticated user row or raise 401."""
    user = get_user_from_token(_token_from_request(request))
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user

"""Auth routes: register / login / logout / me.

Registration policy: the FIRST user may register openly. After that, new
accounts can only be created by an already-authenticated user (403 for
anonymous callers once a user exists), keeping single-operator installs safe.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, field_validator

from .. import audit
from ..db import get_conn
from ..security import (SESSION_COOKIE, _token_from_request,
                        create_session, delete_session, get_current_user,
                        get_user_from_token, hash_password,
                        revoke_other_sessions, verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterIn(BaseModel):
    email: str
    password: str
    name: str = ""

    @field_validator("email")
    @classmethod
    def _valid_email(cls, v: str) -> str:
        v = (v or "").strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Invalid email address")
        return v

    @field_validator("password")
    @classmethod
    def _valid_password(cls, v: str) -> str:
        if not v or len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


class LoginIn(BaseModel):
    email: str
    password: str


def _public_user(row) -> dict:
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"] or "",
        "created_at": row["created_at"],
    }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/register")
def register(payload: RegisterIn, request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        auth = request.headers.get("authorization") or ""
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    requester = get_user_from_token(token)
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        if count > 0 and requester is None:
            raise HTTPException(
                status_code=403,
                detail="Registration is closed: an account already exists. "
                       "Sign in first to create additional accounts.",
            )
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?", (payload.email,)
        ).fetchone()
        if existing is not None:
            raise HTTPException(status_code=409, detail="Email already registered")
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, name, created_at) "
            "VALUES (?, ?, ?, ?)",
            (payload.email, hash_password(payload.password),
             payload.name.strip(), _now()),
        )
        user_id = cur.lastrowid
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    token = create_session(user_id)
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax",
                        max_age=30 * 24 * 3600)
    audit.log(user_id, "auth.register", {"email": payload.email})
    return {"user": _public_user(row), "token": token}


@router.post("/login")
def login(payload: LoginIn, response: Response):
    email = (payload.email or "").strip().lower()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()
    if row is None or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_session(row["id"])
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax",
                        max_age=30 * 24 * 3600)
    audit.log(row["id"], "auth.login", {"email": email})
    return {"user": _public_user(row), "token": token}


@router.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        auth = request.headers.get("authorization") or ""
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    if token:
        delete_session(token)
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user=Depends(get_current_user)):
    return {"user": _public_user(user)}


@router.get("/status")
def auth_status():
    """Public first-run signal for the auth gate (no user data exposed).

    has_users=False → the auth screen must show Register (first account).
    has_users=True  → Login only; public registration is closed.
    """
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    return {
        "has_users": count > 0,
        "registration_open": count == 0,
        "mode": "login" if count > 0 else "register",
    }


class ChangeEmailIn(BaseModel):
    email: str
    current_password: str

    @field_validator("email")
    @classmethod
    def _valid_email(cls, v: str) -> str:
        v = (v or "").strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Invalid email address")
        return v


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _valid_password(cls, v: str) -> str:
        if not v or len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v


@router.put("/account/email")
def change_email(payload: ChangeEmailIn, request: Request,
                 user=Depends(get_current_user)):
    """Change the signed-in user's login email. Requires the current
    password; the new email must be valid and unused by any account."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?",
                           (user["id"],)).fetchone()
        if row is None or not verify_password(payload.current_password,
                                              row["password_hash"]):
            raise HTTPException(status_code=403,
                                detail="Current password is incorrect")
        if payload.email == row["email"]:
            return {"user": _public_user(row), "changed": False}
        existing = conn.execute("SELECT id FROM users WHERE email = ?",
                                (payload.email,)).fetchone()
        if existing is not None:
            raise HTTPException(status_code=409,
                                detail="That email is already used by another account")
        conn.execute("UPDATE users SET email = ? WHERE id = ?",
                     (payload.email, user["id"]))
        row = conn.execute("SELECT * FROM users WHERE id = ?",
                           (user["id"],)).fetchone()
    audit.log(user["id"], "auth.change_email", {"email": payload.email})
    return {"user": _public_user(row), "changed": True}


@router.put("/account/password")
def change_password(payload: ChangePasswordIn, request: Request,
                    user=Depends(get_current_user)):
    """Change the signed-in user's password. Requires the current password.
    The current session stays signed in; every other session is revoked."""
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?",
                           (user["id"],)).fetchone()
        if row is None or not verify_password(payload.current_password,
                                              row["password_hash"]):
            raise HTTPException(status_code=403,
                                detail="Current password is incorrect")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                     (hash_password(payload.new_password), user["id"]))
    revoked = revoke_other_sessions(user["id"], _token_from_request(request))
    audit.log(user["id"], "auth.change_password",
              {"revoked_sessions": revoked})
    return {"ok": True, "revoked_sessions": revoked}

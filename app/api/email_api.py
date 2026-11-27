"""Email REST API (all routes require auth). Passwords are never returned."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from .. import audit
from ..security import get_current_user
from ..email import accounts, assistant, sync, workspace
from ..email.send import send_message

router = APIRouter(prefix="/api/email", tags=["email"])


def _uid(user) -> int:
    try:
        return int(user["id"])
    except Exception:
        return int(getattr(user, "id"))


# ------------------------------------------------------------------ models
class AccountCreate(BaseModel):
    label: str | None = None
    email_address: str
    smtp_host: str
    smtp_port: int = 587
    smtp_encryption: str = "ssl"
    imap_host: str
    imap_port: int = 993
    imap_encryption: str = "ssl"
    username: str | None = None
    password: str = ""
    is_default: bool = False
    project_id: int | None = None
    display_name: str | None = None
    signature: str | None = None
    sync_enabled: bool = True
    sync_interval_minutes: int = 15


class AccountUpdate(BaseModel):
    label: str | None = None
    email_address: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_encryption: str | None = None
    imap_host: str | None = None
    imap_port: int | None = None
    imap_encryption: str | None = None
    username: str | None = None
    password: str | None = None
    is_default: bool | None = None
    project_id: int | None = None
    display_name: str | None = None
    signature: str | None = None
    sync_enabled: bool | None = None
    sync_interval_minutes: int | None = None


class TestConfig(BaseModel):
    email_address: str | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_encryption: str | None = None
    imap_host: str | None = None
    imap_port: int | None = None
    imap_encryption: str | None = None
    username: str | None = None
    password: str | None = None


class SyncRequest(BaseModel):
    folder: str = "INBOX"
    limit: int = 100
    sync_sent: bool = False


class MoveRequest(BaseModel):
    folder: str


class StarRequest(BaseModel):
    starred: bool = True


class ComposeRequest(BaseModel):
    account_id: int | None = None
    project_id: int | None = None
    to: list[str] | str
    cc: list[str] | str | None = None
    subject: str = ""
    body: str = ""
    body_html: str | None = None
    in_reply_to: str | None = None
    approved: bool = False


class ReplyRequest(BaseModel):
    tone: str = "professional"


# ---------------------------------------------------------------- accounts
@router.post("/accounts")
def create_account(payload: AccountCreate, user=Depends(get_current_user)):
    try:
        acct = accounts.create_account(_uid(user), payload.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    audit.log(_uid(user), "email.account.create", {"id": acct.get("id")})
    return acct


@router.get("/accounts")
def list_accounts(user=Depends(get_current_user)):
    return {"accounts": accounts.list_accounts(_uid(user))}


@router.put("/accounts/{account_id}")
def update_account(account_id: int, payload: AccountUpdate,
                   user=Depends(get_current_user)):
    try:
        return accounts.update_account(
            account_id, _uid(user), payload.model_dump(exclude_unset=True))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.delete("/accounts/{account_id}")
def delete_account(account_id: int, user=Depends(get_current_user)):
    if not accounts.delete_account(account_id, _uid(user)):
        raise HTTPException(404, "Email account not found")
    audit.log(_uid(user), "email.account.delete", {"id": account_id})
    return {"ok": True}


@router.post("/accounts/{account_id}/test")
def test_account(account_id: int, payload: TestConfig | None = None,
                 user=Depends(get_current_user)):
    """Test stored credentials, or a raw config override when a body is sent."""
    try:
        if payload is not None and any(
                v is not None for v in payload.model_dump().values()):
            base = accounts.account_with_password(account_id, _uid(user))
            if base is None:
                raise HTTPException(404, "Email account not found")
            config = {**base, **{k: v for k, v in payload.model_dump().items()
                                  if v is not None}}
            result = accounts.test_connection(config=config)
        else:
            result = accounts.test_connection(
                account_id=account_id, user_id=_uid(user))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    ok = bool(result.get("smtp", {}).get("ok")) and \
        bool(result.get("imap", {}).get("ok"))
    accounts.record_test_result(account_id, ok)
    return result


@router.post("/accounts/test-config")
def test_config(payload: TestConfig, user=Depends(get_current_user)):
    """Test a not-yet-saved account config (the Email page's Add Account
    'Test connection before saving' button). Tests BOTH SMTP and IMAP."""
    if not payload.password:
        raise HTTPException(
            400, "A password is required to test a new account config")
    try:
        return accounts.test_connection(config=payload.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/accounts/{account_id}/sync")
def sync_account_route(account_id: int, payload: SyncRequest | None = None,
                       user=Depends(get_current_user)):
    payload = payload or SyncRequest()
    acct = accounts.get_account(account_id, _uid(user))
    if not acct:
        raise HTTPException(404, "Email account not found")
    if acct.get("sync_enabled") is not None and not acct.get("sync_enabled"):
        raise HTTPException(
            400, "Sync is disabled for this account — enable it in Email Settings")
    try:
        result = sync.sync_account(account_id, folder=payload.folder,
                                   limit=payload.limit,
                                   sync_sent=payload.sync_sent,
                                   user_id=_uid(user))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except Exception as exc:
        accounts.record_sync_result(account_id, False, str(exc))
        raise
    accounts.record_sync_result(account_id, True)
    audit.log(_uid(user), "email.sync", {"account_id": account_id, **result})
    return result


def _project_account_ids(user_id: int, project_id: int) -> list[int]:
    """Ids of the user's email accounts bound to a project (inbox filter)."""
    return [a["id"] for a in accounts.list_accounts(user_id, project_id=project_id)]


# ----------------------------------------------------------------- folders
@router.get("/folders")
def folders(user=Depends(get_current_user),
            account_id: int | None = Query(default=None),
            project_id: int | None = Query(default=None)):
    account_ids = None
    if project_id is not None:
        account_ids = _project_account_ids(_uid(user), project_id)
    return workspace.folder_counts(user_id=_uid(user), account_id=account_id,
                                   account_ids=account_ids)


# ---------------------------------------------------------------- messages
@router.get("/messages")
def list_messages(folder: str | None = Query(default=None),
                  q: str | None = Query(default=None),
                  starred: bool = Query(default=False),
                  thread: str | None = Query(default=None),
                  account_id: int | None = Query(default=None),
                  project_id: int | None = Query(default=None),
                  page: int = Query(default=1, ge=1),
                  page_size: int = Query(default=50, ge=1, le=200),
                  user=Depends(get_current_user)):
    account_ids = None
    if project_id is not None:
        account_ids = _project_account_ids(_uid(user), project_id)
    return workspace.list_messages(
        folder=folder, search=q, starred=starred or None, thread_key=thread,
        account_id=account_id, account_ids=account_ids, user_id=_uid(user),
        page=page, page_size=page_size)


@router.get("/messages/{message_id}")
def get_message(message_id: int, user=Depends(get_current_user)):
    msg = workspace.get_message(message_id, user_id=_uid(user))
    if msg is None:
        raise HTTPException(404, "Message not found")
    return msg


@router.post("/messages/{message_id}/move")
def move_message(message_id: int, payload: MoveRequest,
                 user=Depends(get_current_user)):
    msg = workspace.move_message(message_id, payload.folder, user_id=_uid(user))
    if msg is None:
        raise HTTPException(404, "Message not found")
    return msg


@router.post("/messages/{message_id}/star")
def star_message(message_id: int, payload: StarRequest | None = None,
                 user=Depends(get_current_user)):
    payload = payload or StarRequest()
    msg = workspace.set_starred(message_id, payload.starred, user_id=_uid(user))
    if msg is None:
        raise HTTPException(404, "Message not found")
    return msg


@router.get("/threads/{thread_key}")
def get_thread(thread_key: str, user=Depends(get_current_user)):
    messages = workspace.get_thread(thread_key, user_id=_uid(user))
    if not messages:
        raise HTTPException(404, "Thread not found")
    return {"thread_key": thread_key, "messages": messages}


# ----------------------------------------------------------------- compose
@router.post("/compose")
def compose(payload: ComposeRequest, user=Depends(get_current_user)):
    """approved=true sends immediately; otherwise stores a draft."""
    user_id = _uid(user)
    account_id = payload.account_id
    acct = None
    if account_id is not None:
        acct = accounts.account_with_password(account_id, user_id)
        if acct is None:
            raise HTTPException(404, "Email account not found")
    elif payload.project_id is not None:
        # Per-project sending: the project's bound account wins; the
        # resolver itself falls back to the user's default account.
        acct = accounts.resolve_account_for_project(user_id, payload.project_id)
        if acct is not None:
            account_id = acct.get("id")
        if payload.approved and acct is None:
            raise HTTPException(400, "No email account configured")
    elif payload.approved:
        acct = accounts.get_default_account(user_id)
        if acct is None:
            raise HTTPException(400, "No email account configured")
        account_id = acct.get("id")
    if payload.approved:
        message_id = send_message(
            acct, to=payload.to, cc=payload.cc, subject=payload.subject,
            body_text=payload.body, body_html=payload.body_html,
            in_reply_to=payload.in_reply_to)
        audit.log(user_id, "email.send", {"account_id": account_id,
                                          "message_id": message_id})
        return {"sent": True, "message_id": message_id}
    draft = assistant.create_draft(
        account_id=account_id, to_addrs=payload.to, subject=payload.subject,
        body=payload.body, cc_addrs=payload.cc,
        in_reply_to=payload.in_reply_to, status="draft", created_by="user")
    return {"sent": False, "draft": draft}


# ------------------------------------------------------------------ drafts
class DraftCreate(BaseModel):
    account_id: int | None = None
    to: list[str] | str
    cc: list[str] | str | None = None
    subject: str = ""
    body: str = ""
    in_reply_to: str | None = None


@router.post("/drafts")
def create_draft(payload: DraftCreate, user=Depends(get_current_user)):
    """Create a user draft (the composer's 'Save as draft'). User drafts are
    plain drafts; agent drafts still arrive as pending_approval."""
    draft = assistant.create_draft(
        account_id=payload.account_id, to_addrs=payload.to,
        subject=payload.subject, body=payload.body, cc_addrs=payload.cc,
        in_reply_to=payload.in_reply_to, status="draft", created_by="user")
    audit.log(_uid(user), "email.draft.create", {"id": draft.get("id")})
    return {"draft": draft}


@router.get("/drafts")
def list_drafts(status: str | None = Query(default=None),
                user=Depends(get_current_user)):
    return {"drafts": assistant.list_drafts(user_id=_uid(user), status=status)}


@router.post("/drafts/{draft_id}/approve")
def approve_draft(draft_id: int, user=Depends(get_current_user)):
    try:
        result = assistant.approve_draft(draft_id, user_id=_uid(user))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    audit.log(_uid(user), "email.draft.approve", {"draft_id": draft_id})
    return result


@router.post("/drafts/{draft_id}/reject")
def reject_draft(draft_id: int, user=Depends(get_current_user)):
    try:
        return assistant.reject_draft(draft_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


# ---------------------------------------------------------------------- AI
def _email_prefs() -> dict:
    """Global email AI preferences (Settings → Email / Email page settings).

    Stored in the general settings under 'email_prefs'. All default ON;
    turning one off disables the matching AI action server-side too.
    """
    from ..api.settings_api import _get_setting

    general = _get_setting("general", {}) or {}
    prefs = general.get("email_prefs") if isinstance(general, dict) else None
    prefs = prefs if isinstance(prefs, dict) else {}
    return {
        "ai_summaries": bool(prefs.get("ai_summaries", True)),
        "ai_drafts": bool(prefs.get("ai_drafts", True)),
        "ai_classification": bool(prefs.get("ai_classification", True)),
    }


def _require_pref(key: str, label: str) -> None:
    if not _email_prefs()[key]:
        raise HTTPException(
            403, f"{label} are turned off in Email Settings")


@router.get("/prefs")
def get_email_prefs(user=Depends(get_current_user)):
    return {"prefs": _email_prefs()}


@router.post("/messages/{message_id}/ai-summary")
def ai_summary(message_id: int, user=Depends(get_current_user)):
    _require_pref("ai_summaries", "AI summaries")
    msg = workspace.get_message(message_id, user_id=_uid(user), mark_read=False)
    if msg is None:
        raise HTTPException(404, "Message not found")
    thread_key = msg.get("thread_key")
    if not thread_key:
        raise HTTPException(400, "Message has no thread")
    try:
        summary = assistant.summarize_thread(thread_key, user_id=_uid(user))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    return {"thread_key": thread_key, "summary": summary}


@router.post("/messages/{message_id}/ai-reply")
def ai_reply(message_id: int, payload: ReplyRequest | None = None,
             user=Depends(get_current_user)):
    _require_pref("ai_drafts", "AI reply drafts")
    payload = payload or ReplyRequest()
    try:
        draft = assistant.draft_reply(message_id, tone=payload.tone,
                                      user_id=_uid(user))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    return {"draft": draft}


@router.post("/messages/{message_id}/ai-extract")
def ai_extract(message_id: int, user=Depends(get_current_user)):
    _require_pref("ai_classification", "AI classification")
    try:
        items = assistant.extract_action_items(message_id, user_id=_uid(user))
        category = assistant.classify_message(message_id, user_id=_uid(user))
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    return {"message_id": message_id, "action_items": items,
            "category": category}

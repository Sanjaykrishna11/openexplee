"""Doctor routes: diagnostics checks, safe auto-fixes, support summary.

All routes require auth (get_current_user), like the other routers.
The summary endpoint is plain text and redacted: it contains check lines
and counts only — never keys, passwords, or message content.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from .. import audit
from ..diagnostics import checks as doctor_checks
from ..diagnostics import fixes as doctor_fixes
from ..security import get_current_user

router = APIRouter(prefix="/api/diagnostics", tags=["diagnostics"])


def _uid(user) -> int:
    return user["id"]


def _payload(user_id) -> dict:
    results = doctor_checks.run_all_checks(user_id=user_id)
    return {
        "overall": doctor_checks.summarize(results),
        "checks": results,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


class FixIn(BaseModel):
    params: dict = {}


class DoctorSettingsIn(BaseModel):
    auto_fix_on_startup: bool


@router.get("")
def get_diagnostics(user=Depends(get_current_user)):
    return _payload(_uid(user))


@router.post("/run")
def run_diagnostics(user=Depends(get_current_user)):
    return _payload(_uid(user))


@router.post("/fix/{fix_id}")
def run_one_fix(fix_id: str, body: FixIn | None = Body(default=None),
                user=Depends(get_current_user)):
    if fix_id not in doctor_fixes.FIXES:
        raise HTTPException(404, f"Unknown fix '{fix_id}'")
    result = doctor_fixes.run_fix(
        fix_id, user_id=_uid(user), params=(body.params if body else {}))
    return {"fix_result": result, "diagnostics": _payload(_uid(user))}


@router.post("/fix-all")
def fix_all(user=Depends(get_current_user)):
    uid = _uid(user)
    current = doctor_checks.run_all_checks(user_id=uid)
    applied: list[dict] = []
    seen: set[str] = set()
    for check in current:
        fix_id = check.get("fix")
        if check["status"] == "ok" or not fix_id:
            continue
        if fix_id not in doctor_fixes.SAFE_FIXES or fix_id in seen:
            continue
        seen.add(fix_id)
        applied.append(doctor_fixes.run_fix(fix_id, user_id=uid))
    return {"fixes": applied, "diagnostics": _payload(uid)}


@router.post("/retest/email/{account_id}")
def retest_email(account_id: int, user=Depends(get_current_user)):
    uid = _uid(user)
    result = doctor_fixes.run_fix(
        "retest_email", user_id=uid, params={"account_id": account_id})
    if not result.get("ok") and result.get("after") is None \
            and "not found" in str(result.get("message", "")).lower():
        raise HTTPException(404, result["message"])
    return {"fix_result": result, "diagnostics": _payload(uid)}


@router.get("/summary", response_class=PlainTextResponse)
def summary(user=Depends(get_current_user)):
    from app import __version__

    payload = _payload(_uid(user))
    overall = payload["overall"]
    lines = [
        "OpenExplee Doctor — support summary (redacted)",
        f"App version: {__version__}",
        f"Generated at: {payload['generated_at']}",
        f"Overall: {overall['status']} "
        f"({overall['errors']} errors, {overall['warnings']} warnings, "
        f"{len(payload['checks'])} checks)",
        "",
    ]
    for check in payload["checks"]:
        lines.append(
            f"{check['status'].upper()} {check['id']}: {check['message']}")
    lines.append("")
    lines.append("Note: secrets are never included — API keys and "
                 "passwords are reported only as configured/absent inside "
                 "the app, never in this summary.")
    return "\n".join(lines) + "\n"


@router.get("/settings")
def get_doctor_settings(user=Depends(get_current_user)):
    return doctor_checks.doctor_settings()


@router.put("/settings")
def put_doctor_settings(body: DoctorSettingsIn,
                        user=Depends(get_current_user)):
    current = doctor_checks.get_setting("doctor", {}) or {}
    if not isinstance(current, dict):
        current = {}
    current["auto_fix_on_startup"] = bool(body.auto_fix_on_startup)
    doctor_checks.put_setting("doctor", current)
    audit.log(_uid(user), "doctor.settings",
              {"auto_fix_on_startup": current["auto_fix_on_startup"]})
    return doctor_checks.doctor_settings()

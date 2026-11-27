"""Connect Accounts API — powers the rebuilt Connect / Models page.

Endpoints:
- GET  /api/connect/providers            catalog + live status for every provider
- GET  /api/connect/providers/{id}       one provider, incl. setup instructions
- POST /api/connect/providers/{id}/connect
    CLI  → launches the tool's own login flow detached on THIS machine
           (the CLI opens the user's browser for OAuth); the UI polls status.
    API  → 400: keys are saved through the encrypted key flow, then tested.
    Local→ detect + one real test call.
- GET  /api/connect/providers/{id}/status  fresh status for one provider
- POST /api/connect/providers/{id}/test    one tiny real call; records result
- POST /api/connect/providers/{id}/model   set the provider's active model
- POST /api/connect/refresh                re-detect everything (clears caches)
- GET  /api/connect/chain                  the live fallback chain with statuses

Safety: logins/tokens never leave this machine; login processes are the
tools' own binaries; nothing about credentials is written to logs (only
that a connect was launched, and test ok/fail).
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import audit
from ..config import settings as app_settings
from ..providers import catalog, registry
from ..providers.cli_bridge import LOGIN, login_status
from ..security import get_current_user

router = APIRouter(prefix="/api/connect", tags=["connect"])


# ------------------------------------------------------------------ helpers
def _status_map() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for entry in registry.list_provider_status():
        out[entry.get("id") or entry.get("name", "")] = entry
    return out


def _merged(provider_id: str, status: dict | None) -> dict:
    cat = catalog.get(provider_id) or {}
    status = status or {}
    merged = dict(status)
    merged.update({
        "id": provider_id,
        "label": cat.get("label") or status.get("label") or provider_id,
        "kind": cat.get("kind") or status.get("kind", ""),
        "badge": cat.get("badge", ""),
        "cost": cat.get("cost", ""),
        "cost_note": cat.get("cost_note", ""),
        "free_tier": cat.get("free_tier") or status.get("free_tier", ""),
        "free_models": cat.get("free_models", []),
        "logo": cat.get("logo", ""),
        "connect_kind": cat.get("connect_kind", ""),
        "instructions": cat.get("instructions", {}),
    })
    if merged.get("connected"):
        # Becoming Connected auto-selects the best free model (persisted).
        merged["active_model"] = registry.ensure_default_model(provider_id)
    return merged


def _one(provider_id: str) -> dict:
    provider_id = (provider_id or "").strip().lower()
    if provider_id not in catalog.CATALOG:
        raise HTTPException(status_code=404,
                            detail=f"Unknown provider '{provider_id}'")
    return _merged(provider_id, _status_map().get(provider_id))


class ModelIn(BaseModel):
    model: str


# ------------------------------------------------------------------ routes
@router.get("/providers")
def list_providers(user=Depends(get_current_user)):
    statuses = _status_map()
    providers = [_merged(pid, statuses.get(pid)) for pid in catalog.CATALOG]
    prefs = registry.get_engine_prefs()
    return {
        "providers": providers,
        "priority": prefs["priority"],
        "active": registry.get_provider().name,
    }


@router.get("/providers/{provider_id}")
def get_provider_detail(provider_id: str, user=Depends(get_current_user)):
    return {"provider": _one(provider_id)}


@router.get("/providers/{provider_id}/status")
def get_provider_status(provider_id: str, user=Depends(get_current_user)):
    return {"provider": _one(provider_id)}


@router.post("/refresh")
def refresh(user=Depends(get_current_user)):
    registry.clear_cache()
    statuses = _status_map()
    providers = [_merged(pid, statuses.get(pid)) for pid in catalog.CATALOG]
    audit.log(user["id"], "connect.refresh", {})
    return {"providers": providers, "active": registry.get_provider().name}


@router.post("/providers/{provider_id}/connect")
def connect(provider_id: str, user=Depends(get_current_user)):
    provider_id = (provider_id or "").strip().lower()
    cat = catalog.get(provider_id)
    if cat is None:
        raise HTTPException(status_code=404,
                            detail=f"Unknown provider '{provider_id}'")
    kind = cat["connect_kind"]

    if kind == "api_key":
        raise HTTPException(
            status_code=400,
            detail="API-key providers connect by saving a key (encrypted) "
                   "and running the built-in test — use the Connect button's "
                   "key form, which posts to /api/settings/provider-keys "
                   "and then /api/settings/provider-keys/{name}/test.")

    if kind == "local_test":
        result = registry.test_provider(provider_id)
        audit.log(user["id"], "connect.local_test",
                  {"provider": provider_id, "ok": result["ok"]})
        return {"provider": _one(provider_id), "launched": False,
                "mode": "test", "test": result}

    if kind == "none":
        return {"provider": _one(provider_id), "launched": False,
                "mode": "none",
                "message": "The mock provider needs no connection — it is "
                           "the automatic last-resort fallback."}

    # CLI providers ------------------------------------------------------
    login = login_status(provider_id)
    if not login["installed"]:
        raise HTTPException(
            status_code=400,
            detail=f"{cat['label']} is not installed on this machine. "
                   f"{(catalog.get(provider_id) or {}).get('instructions', {}).get('installed_note', '')} "
                   "Re-run setup.bat or install it manually, then Refresh status.")
    spec = LOGIN.get(provider_id, {})
    cmd = spec.get("cmd")
    mode = spec.get("mode", "")
    if not cmd:
        return {"provider": _one(provider_id), "launched": False,
                "mode": "terminal",
                "message": f"{cat['label']} has no browser login — it is "
                           "connected by configuration. Open Setup "
                           "Instructions for the exact steps, then Refresh status."}
    if mode == "terminal":
        return {"provider": _one(provider_id), "launched": False,
                "mode": "terminal",
                "message": f"{cat['label']} is configured in a terminal "
                           f"({' '.join(cmd)}). Open Setup Instructions, "
                           "run it once, then Refresh status."}

    # Launch the tool's own login flow, detached, so this request returns
    # immediately; the CLI itself opens the user's browser for OAuth.
    from ..providers.cli_bridge import _binary

    argv = [cmd[0], *cmd[1:]]
    binary = _binary(provider_id)
    if argv[0] != binary:
        argv[0] = binary
    import shutil

    resolved = shutil.which(binary) or binary
    argv[0] = resolved
    log_dir = Path(app_settings.data_dir) / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = open(log_dir / f"connect-{provider_id}.log", "ab")
    except Exception:
        log_file = subprocess.DEVNULL
    kwargs: dict = {
        "cwd": tempfile.mkdtemp(prefix="openexplee-connect-"),
        "stdin": subprocess.DEVNULL,
        "stdout": log_file,
        "stderr": subprocess.STDOUT,
        "close_fds": True,
    }
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen(argv, **kwargs)
    except OSError as exc:
        raise HTTPException(status_code=500,
                            detail=f"Could not launch the login flow: {exc}")
    audit.log(user["id"], "connect.launch_login", {"provider": provider_id})
    return {"provider": _one(provider_id), "launched": True, "mode": mode,
            "message": "Login flow launched — finish signing in in the "
                       "browser window the tool opens. This card updates "
                       "itself when the login is detected."}


@router.post("/providers/{provider_id}/test")
def test(provider_id: str, user=Depends(get_current_user)):
    provider_id = (provider_id or "").strip().lower()
    if provider_id not in catalog.CATALOG:
        raise HTTPException(status_code=404,
                            detail=f"Unknown provider '{provider_id}'")
    target = (f"cli:{provider_id}"
              if catalog.get(provider_id)["kind"] == "cli" else provider_id)
    result = registry.test_provider(target)
    audit.log(user["id"], "connect.test",
              {"provider": provider_id, "ok": result["ok"]})
    return {"provider": _one(provider_id), "ok": result["ok"],
            "message": result["message"]}


@router.post("/providers/{provider_id}/model")
def set_model(provider_id: str, payload: ModelIn,
              user=Depends(get_current_user)):
    provider_id = (provider_id or "").strip().lower()
    cat = catalog.get(provider_id)
    if cat is None:
        raise HTTPException(status_code=404,
                            detail=f"Unknown provider '{provider_id}'")
    model = (payload.model or "").strip()
    if not model:
        raise HTTPException(status_code=400, detail="Model must not be empty")
    registry.set_active_model(provider_id, model)
    if cat["kind"] == "api":
        # Mirror into the key entry so the Models & Keys form shows it too.
        from ..api.settings_api import _get_setting, _put_setting

        raw = _get_setting("provider_keys", {}) or {}
        if isinstance(raw, dict) and isinstance(raw.get(provider_id), dict):
            raw[provider_id]["model"] = model
            _put_setting("provider_keys", raw)
    audit.log(user["id"], "connect.set_model",
              {"provider": provider_id, "model": model})
    return {"provider": _one(provider_id)}


@router.get("/chain")
def chain(user=Depends(get_current_user)):
    prefs = registry.get_engine_prefs()
    keys = registry._stored_keys()
    active = registry.get_provider()
    statuses = _status_map()
    links = []
    for entry_name in prefs["priority"]:
        pid = entry_name[4:] if entry_name.startswith("cli:") else entry_name
        cat = catalog.get(pid) or {}
        built = registry._build_named(entry_name, keys, prefs)
        status = statuses.get(pid, {})
        links.append({
            "entry": entry_name,
            "id": pid,
            "label": cat.get("label") or status.get("label") or entry_name,
            "kind": cat.get("kind") or status.get("kind", ""),
            "cost": cat.get("cost", ""),
            "usable": built is not None,
            "status": status.get("status", ""),
            "connected": bool(status.get("connected")),
            "active": built is not None and built.name == active.name,
            "active_model": registry.effective_model(pid, keys, prefs),
        })
    return {"chain": links, "active": active.name,
            "priority": prefs["priority"]}

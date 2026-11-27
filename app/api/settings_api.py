"""Settings routes: provider keys (encrypted at rest), engine prefs, general.

Storage: app_settings table.
- 'provider_keys': JSON {name: {"api_key": <Fernet token>, "model": "", "base_url": ""}}
- 'engine':        JSON {"use_cli": bool, "priority": [...], "provider": ""}
- 'general':       JSON free-form (retention_days etc.)
GET endpoints never return raw keys — only masked tails.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from .. import audit
from ..db import get_conn
from ..providers import registry
from ..security import decrypt_secret, encrypt_secret, get_current_user

router = APIRouter(prefix="/api/settings", tags=["settings"])

KNOWN_PROVIDERS = ["openai", "openrouter", "deepseek", "groq", "anthropic",
                   "ollama", "llamacpp", "cerebras", "github", "huggingface",
                   "nvidia", "cloudflare", "mistral", "sambanova", "cohere"]


def _get_setting(key: str, default):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = ?", (key,)
        ).fetchone()
    if row is None or row["value"] is None:
        return default
    try:
        return json.loads(row["value"])
    except (ValueError, TypeError):
        return default


def _put_setting(key: str, value) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )


class ProviderKeyIn(BaseModel):
    api_key: str | None = None  # None/"" keeps existing (unless clear=true)
    model: str | None = None
    base_url: str | None = None
    clear: bool = False


class ProviderKeysIn(BaseModel):
    keys: dict[str, ProviderKeyIn] = {}


class EngineIn(BaseModel):
    use_cli: bool | None = None
    priority: list[str] | None = None
    provider: str | None = None
    models: dict[str, str | None] | None = None


class GeneralIn(BaseModel):
    retention_days: int | None = None
    data: dict | None = None


class SettingsRootIn(BaseModel):
    """Body the Settings page saves to PUT /api/settings (flat fields):
    name, default_daily_limit, heartbeat_enabled, retention{...}. Extra
    keys are kept (the general store is free-form); `data` merges like
    PUT /general and `retention_days` mirrors the legacy field."""
    model_config = ConfigDict(extra="allow")

    name: str | None = None
    default_daily_limit: int | None = None
    heartbeat_enabled: bool | None = None
    retention: dict | None = None
    retention_days: int | None = None
    data: dict | None = None


def _masked_keys_view() -> dict:
    raw = _get_setting("provider_keys", {}) or {}
    view: dict = {}
    if isinstance(raw, dict):
        for name, entry in raw.items():
            if not isinstance(entry, dict):
                entry = {"api_key": entry}
            plain = decrypt_secret(entry.get("api_key", "") or "")
            view[name] = {
                "configured": bool(plain),
                "key_masked": registry.mask_key(plain),
                "model": entry.get("model") or "",
                "base_url": entry.get("base_url") or "",
            }
    for name in KNOWN_PROVIDERS:
        view.setdefault(name, {"configured": False, "key_masked": "",
                               "model": "", "base_url": ""})
    return view


@router.get("/provider-keys")
def get_provider_keys(user=Depends(get_current_user)):
    return {"providers": _masked_keys_view()}


@router.put("/provider-keys")
def put_provider_keys(payload: ProviderKeysIn, user=Depends(get_current_user)):
    raw = _get_setting("provider_keys", {}) or {}
    if not isinstance(raw, dict):
        raw = {}
    for name, entry in (payload.keys or {}).items():
        name = name.strip().lower()
        if not name:
            continue
        current = raw.get(name) if isinstance(raw.get(name), dict) else {}
        if entry.clear:
            raw.pop(name, None)
            continue
        updated = dict(current)
        if entry.api_key:  # only overwrite when a new key is supplied
            updated["api_key"] = encrypt_secret(entry.api_key)
        if entry.model is not None:
            updated["model"] = entry.model
        if entry.base_url is not None:
            updated["base_url"] = entry.base_url
        raw[name] = updated
    _put_setting("provider_keys", raw)
    registry.clear_cache()
    audit.log(user["id"], "settings.provider_keys.update",
              {"providers": sorted((payload.keys or {}).keys())})
    return {"providers": _masked_keys_view()}


@router.get("/providers")
def get_providers(user=Depends(get_current_user)):
    prefs = registry.get_engine_prefs()
    return {
        "providers": registry.list_provider_status(),
        "priority": prefs["priority"],
        "use_cli": prefs["use_cli"],
        "active": registry.get_provider().name,
    }


@router.get("/engine")
def get_engine(user=Depends(get_current_user)):
    prefs = registry.get_engine_prefs()
    return {
        "engine": prefs,
        "priority": prefs["priority"],
        "use_cli": prefs["use_cli"],
        "models": prefs.get("models", {}),
        "active": registry.get_provider().name,
    }


@router.put("/engine")
def put_engine(payload: EngineIn, user=Depends(get_current_user)):
    prefs = registry.get_engine_prefs()
    if payload.use_cli is not None:
        prefs["use_cli"] = bool(payload.use_cli)
    if payload.priority is not None:
        prefs["priority"] = [str(p).strip().lower() for p in payload.priority if str(p).strip()]
    if payload.provider is not None:
        prefs["provider"] = payload.provider.strip().lower()
    if payload.models is not None:
        models = dict(prefs.get("models") or {})
        for key, value in payload.models.items():
            key = str(key).strip().lower()
            if value:
                models[key] = str(value)
            else:
                models.pop(key, None)
        prefs["models"] = models
    _put_setting("engine", prefs)
    registry.clear_cache()
    audit.log(user["id"], "settings.engine.update",
              {"priority": prefs.get("priority"), "models": prefs.get("models")})
    return {"engine": prefs, "active": registry.get_provider().name}


@router.post("/provider-keys/{name}/test")
def test_provider_key(name: str, user=Depends(get_current_user)):
    """One tiny real call through the named provider; records the result.

    This is the endpoint the Connect page's Test button has always called.
    The result (ok/message) is stored in provider_tests and drives the
    Connected state — a saved key alone is never shown as Connected.
    """
    name = name.strip().lower()
    result = registry.test_provider(name)
    audit.log(user["id"], "settings.provider_keys.test",
              {"provider": name, "ok": result["ok"]})
    return {"provider": name, "ok": result["ok"], "message": result["message"]}


def _general_view() -> dict:
    general = _get_setting("general", {}) or {}
    if not isinstance(general, dict):
        general = {}
    general.setdefault("retention_days", 90)
    return general


@router.get("")
def get_settings_root(user=Depends(get_current_user)):
    """Aggregate the Settings page loads from GET /api/settings: it reads
    `.settings` (if present) as a flat object — name, default_daily_limit,
    heartbeat_enabled, retention{task_logs_days, search_cache_days,
    memory_days} — which is exactly the general store's contents."""
    general = _general_view()
    return {"settings": general, "general": general}


@router.put("")
def put_settings_root(payload: SettingsRootIn, user=Depends(get_current_user)):
    """Save target for the Settings page (apiSave -> PUT /api/settings)."""
    general = _general_view()
    updates = payload.model_dump(exclude_none=True)
    data = updates.pop("data", None)
    if data:
        general.update(data)
    general.update(updates)
    general.setdefault("retention_days", 90)
    _put_setting("general", general)
    audit.log(user["id"], "settings.general.update", general)
    return {"settings": general, "general": general}


@router.get("/general")
def get_general(user=Depends(get_current_user)):
    general = _get_setting("general", {}) or {}
    if not isinstance(general, dict):
        general = {}
    general.setdefault("retention_days", 90)
    return {"general": general}


@router.put("/general")
def put_general(payload: GeneralIn, user=Depends(get_current_user)):
    general = _get_setting("general", {}) or {}
    if not isinstance(general, dict):
        general = {}
    if payload.data:
        general.update(payload.data)
    if payload.retention_days is not None:
        general["retention_days"] = int(payload.retention_days)
    general.setdefault("retention_days", 90)
    _put_setting("general", general)
    audit.log(user["id"], "settings.general.update", general)
    return {"general": general}

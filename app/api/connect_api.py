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
def _status_map(fast: bool = True) -> dict[str, dict]:
    """Provider status snapshot. The default is the FAST path (which-only
    CLI detection, cached versions, <=300ms local probes) — plain page
    loads must never wait on --version subprocesses. Only the Refresh
    endpoint asks for fast=False (full synchronous probing)."""
    out: dict[str, dict] = {}
    for entry in registry.list_provider_status(fast=fast):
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
    # Install spec (P0-1): let the UI distinguish one-click installs from
    # manual downloads without hardcoding provider ids.
    spec = cat.get("install") or {}
    merged["install"] = spec
    merged["install_mode"] = (
        "manual" if spec.get("kind") == "manual" else "auto") if spec else ""
    merged["installable"] = bool(spec) and spec.get("kind") != "manual"
    merged["manual_install"] = spec.get("kind") == "manual"
    merged["download_url"] = spec.get("manual_url", "")
    if merged.get("connected"):
        # Becoming Connected auto-selects the best free model (persisted).
        merged["active_model"] = registry.ensure_default_model(provider_id)
    return merged


def _one(provider_id: str, fast: bool = True) -> dict:
    provider_id = (provider_id or "").strip().lower()
    if provider_id not in catalog.CATALOG:
        raise HTTPException(status_code=404,
                            detail=f"Unknown provider '{provider_id}'")
    return _merged(provider_id, _status_map(fast=fast).get(provider_id))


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
    # The ONLY force-refresh path: bypass the 60s cli_bridge status cache
    # and repopulate it; normal page loads share the cached snapshot.
    registry.clear_cache()
    from ..providers.cli_bridge import status as _cli_status

    _cli_status(force_refresh=True)
    statuses = _status_map(fast=False)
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
            detail=f"{cat['label']} is not installed on this machine "
                   "(binary still missing after any install attempt). "
                   f"{(catalog.get(provider_id) or {}).get('instructions', {}).get('installed_note', '')} "
                   "Use the Install button (POST /api/connect/providers/"
                   f"{provider_id}/install), re-run setup.bat, or install "
                   "it manually, then Refresh status.")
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
    # argv goes through cli_bridge.build_argv: on Windows most of these
    # CLIs are npm .cmd shims, which only cmd.exe /c can launch.
    from ..providers.cli_bridge import _binary, build_argv, resolve_executable

    binary = _binary(provider_id)
    resolved = resolve_executable(binary) or binary
    argv = build_argv(resolved, list(cmd[1:]))
    log_dir = Path(app_settings.data_dir) / "logs"
    log_file = subprocess.DEVNULL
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
        # Interactive OAuth launches need a console the tool can talk to
        # (and a browser handoff); DETACHED_PROCESS would strand them
        # with no console at all, so it is NOT used here.
        kwargs["creationflags"] = (
            subprocess.CREATE_NEW_CONSOLE
            | subprocess.CREATE_NEW_PROCESS_GROUP)
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen(argv, **kwargs)
    except OSError as exc:
        raise HTTPException(status_code=500,
                            detail=f"Could not launch the login flow: {exc}")
    finally:
        # The child inherited the log handle at spawn; the parent's copy
        # must be closed or every Connect leaks an open file handle.
        if hasattr(log_file, "close"):
            try:
                log_file.close()
            except Exception:
                pass
    audit.log(user["id"], "connect.launch_login", {"provider": provider_id})
    return {"provider": _one(provider_id), "launched": True, "mode": mode,
            "message": "Login flow launched — finish signing in in the "
                       "browser window the tool opens. This card updates "
                       "itself when the login is detected."}


# ------------------------------------------------------------------ install
def _install_plan(spec: dict) -> tuple[list[list[str]], str]:
    """(argv steps, manual_url). Empty steps + a URL = manual install."""
    kind = spec.get("kind", "")
    manual_url = spec.get("manual_url", "")
    if kind == "npm":
        from ..providers.cli_bridge import build_argv, resolve_executable

        npm = resolve_executable("npm")
        if not npm:
            return [], manual_url
        return [build_argv(npm, ["install", "-g", spec["package"]])], manual_url
    if kind == "venv":
        # Aider ONLY: isolated .venv-aider at the repo root — never the
        # app's own .venv (the bridge resolves aider from there first).
        from ..providers.cli_bridge import AIDER_VENV_DIR

        if sys.platform.startswith("win"):
            pip = str(AIDER_VENV_DIR / "Scripts" / "pip.exe")
        else:
            pip = str(AIDER_VENV_DIR / "bin" / "pip")
        return [[sys.executable, "-m", "venv", str(AIDER_VENV_DIR)],
                [pip, "install", spec.get("package", "aider-chat")]], manual_url
    if kind == "script":
        cmd = (spec.get("command_win") if sys.platform.startswith("win")
               else spec.get("command_unix"))
        return ([list(cmd)] if cmd else []), manual_url
    return [], manual_url


def _run_install_task(task_id: int, provider_id: str, spec: dict) -> None:
    """Background install runner: updates the queued task row as it goes
    (progress is pollable via GET /api/tasks/{task_id}). Output is logged
    in tail form only; install commands carry no credentials."""
    from ..agents import tasks as task_store

    task_store.mark_running(task_id)
    steps, manual_url = _install_plan(spec)
    if not steps:
        msg = (f"Manual install required for {provider_id}: "
               f"{spec.get('note') or manual_url or 'see Setup Instructions'}")
        task_store.log_task(task_id, "warning", msg)
        task_store.fail_task(task_id, msg)
        return
    try:
        for argv in steps:
            task_store.log_task(
                task_id, "info",
                "Running install step: " + " ".join(argv[:3]) + " …")
            proc = subprocess.run(argv, capture_output=True, text=True,
                                  timeout=900)
            tail = ((proc.stdout or "") + (proc.stderr or "")).strip()[-500:]
            if tail:
                task_store.log_task(task_id, "info", tail)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"install step exited {proc.returncode}: "
                    + " ".join(argv[:3]))
        registry.clear_cache()
        from ..providers.cli_bridge import status as _cli_status

        fresh = {e["name"]: e for e in _cli_status(force_refresh=True)}
        installed = bool((fresh.get(provider_id) or {}).get("installed"))
        task_store.complete_task(task_id, {
            "provider": provider_id, "installed": installed,
            "manual_url": manual_url,
            "next": ("POST /api/connect/providers/"
                     f"{provider_id}/connect" if installed else
                     "Binary still missing — see the manual install URL."),
        })
    except Exception as exc:  # install failure is task data, not a crash
        task_store.fail_task(task_id, f"{type(exc).__name__}: {exc}"[:500])


@router.post("/providers/{provider_id}/install")
def install(provider_id: str, user=Depends(get_current_user)):
    """Queue a background install for a CLI provider; returns the task id.

    The install itself runs in a background thread that drives the task
    row created in the existing task queue (app.agents.tasks) — poll
    GET /api/tasks/{task_id} for progress/result. When it finishes, the
    frontend triggers /connect as usual.
    """
    import threading

    from ..agents import tasks as task_store

    provider_id = (provider_id or "").strip().lower()
    cat = catalog.get(provider_id)
    if cat is None:
        raise HTTPException(status_code=404,
                            detail=f"Unknown provider '{provider_id}'")
    if cat["kind"] != "cli":
        raise HTTPException(
            status_code=400,
            detail=f"{cat['label']} is not a CLI — nothing to install.")
    spec = catalog.install_spec(provider_id)
    if not spec:
        raise HTTPException(
            status_code=400,
            detail=f"No install method is known for {cat['label']}. "
                   "See its Setup Instructions.")
    from datetime import datetime, timedelta, timezone

    task_id = task_store.create_task(
        agent="system", kind="provider_install",
        title=f"Install {cat['label']}",
        payload={"provider": provider_id, "install_kind": spec.get("kind")},
        priority=5,
        # run_at far in the future: the generic agent worker must not
        # claim this row (it has no provider_install handler) — the
        # install thread below drives the row directly.
        run_at=(datetime.now(timezone.utc) + timedelta(days=365)).isoformat())
    threading.Thread(target=_run_install_task, args=(task_id, provider_id, spec),
                     name=f"openexplee-install-{provider_id}",
                     daemon=True).start()
    audit.log(user["id"], "connect.install_queued",
              {"provider": provider_id, "task_id": task_id,
               "kind": spec.get("kind")})
    return {"task_id": task_id, "provider": provider_id,
            "install": {"kind": spec.get("kind"),
                        "package": spec.get("package"),
                        "manual_url": spec.get("manual_url")},
            "poll": f"/api/tasks/{task_id}",
            "message": "Install running in the background — poll the task "
                       "for progress, then Connect."}


# ---------------------------------------------------------------- configure
# Terminal-mode CLIs (goose / aider / continue) have no browser login:
# "connecting" them means writing their real config file. This endpoint
# does that from the backend — no terminal required.
#   goose    → ~/.config/goose/config.yaml
#              (Windows: ~/AppData/Roaming/Block/goose/config/config.yaml)
#              keys GOOSE_PROVIDER / GOOSE_MODEL / GOOSE_HOST (ollama)
#   aider    → ~/.aider.conf.yml, key `model:` (ollama/<model> for local)
#   continue → ~/.continue/config.yaml, a v1 config with one model entry
# BYOK keys are NEVER written into those files: they are stored only in
# the encrypted provider_keys settings store, and cli_bridge injects
# them as env vars when it launches the tool.
CONFIGURABLE = ("goose", "aider", "continue")


class ConfigureIn(BaseModel):
    mode: str  # "ollama" | "api_key"
    model: str = ""
    provider: str | None = None  # api_key mode: e.g. "openai", "groq"
    key: str | None = None       # api_key mode: the BYOK key (encrypted at rest)


def _yaml_scalar(value: str) -> str:
    import json as _json

    return _json.dumps(str(value))


def _write_tool_config(provider_id: str, mode: str, model: str,
                       key_provider: str) -> tuple[Path, str]:
    home = Path.home()
    if provider_id == "goose":
        if sys.platform.startswith("win"):
            path = (home / "AppData" / "Roaming" / "Block" / "goose"
                    / "config" / "config.yaml")
        else:
            path = home / ".config" / "goose" / "config.yaml"
        lines = [f"GOOSE_PROVIDER: {_yaml_scalar('ollama' if mode == 'ollama' else key_provider)}",
                 f"GOOSE_MODEL: {_yaml_scalar(model)}"]
        if mode == "ollama":
            lines.append("GOOSE_HOST: \"http://localhost:11434\"")
        text = "\n".join(lines) + "\n"
        what = "Goose provider/model config (GOOSE_PROVIDER/GOOSE_MODEL)"
    elif provider_id == "aider":
        path = home / ".aider.conf.yml"
        aider_model = f"ollama/{model}" if mode == "ollama" else model
        text = (f"# Written by OpenExplee Connect (no keys in this file —\n"
                f"# BYOK keys live in OpenExplee's encrypted store and are\n"
                f"# injected as env vars at launch).\n"
                f"model: {_yaml_scalar(aider_model)}\n")
        what = "Aider model config (model:)"
    else:  # continue
        path = home / ".continue" / "config.yaml"
        if mode == "ollama":
            prov, api_base = "ollama", "http://localhost:11434/v1"
        else:
            preset = registry.PRESETS.get(key_provider) or {}
            prov = "openai" if preset else (key_provider or "openai")
            api_base = preset.get("base_url", "")
        lines = ["name: OpenExplee (configured by Connect)",
                 "version: 1.0.0", "schema: v1", "models:",
                 f"  - name: {_yaml_scalar(model)}",
                 f"    provider: {_yaml_scalar(prov)}",
                 f"    model: {_yaml_scalar(model)}"]
        if api_base:
            lines.append(f"    apiBase: {_yaml_scalar(api_base)}")
        text = "\n".join(lines) + "\n"
        what = "Continue v1 config with one model entry"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path, what


@router.post("/providers/{provider_id}/configure")
def configure(provider_id: str, payload: ConfigureIn,
              user=Depends(get_current_user)):
    provider_id = (provider_id or "").strip().lower()
    cat = catalog.get(provider_id)
    if cat is None:
        raise HTTPException(status_code=404,
                            detail=f"Unknown provider '{provider_id}'")
    if provider_id not in CONFIGURABLE:
        raise HTTPException(
            status_code=400,
            detail=f"{cat['label']} is not configured this way — only "
                   "Goose, Aider and Continue are connected by writing "
                   "their config file; the others use Connect (browser "
                   "login) or the API-key form.")
    mode = (payload.mode or "").strip().lower()
    model = (payload.model or "").strip()
    if mode not in ("ollama", "api_key"):
        raise HTTPException(status_code=400,
                            detail="mode must be 'ollama' or 'api_key'")
    if not model:
        raise HTTPException(status_code=400, detail="model is required")
    key_provider = ""
    if mode == "api_key":
        key_provider = (payload.provider or "").strip().lower()
        if not key_provider or not (payload.key or "").strip():
            raise HTTPException(
                status_code=400,
                detail="api_key mode requires provider and key")
        # Store the key ONLY in the encrypted provider_keys store.
        from ..api.settings_api import _get_setting, _put_setting
        from ..security import encrypt_secret

        raw = _get_setting("provider_keys", {}) or {}
        if not isinstance(raw, dict):
            raw = {}
        entry = dict(raw.get(key_provider) or {})
        entry["api_key"] = encrypt_secret(payload.key.strip())
        raw[key_provider] = entry
        _put_setting("provider_keys", raw)
    # Remember the choice so cli_bridge can inject the key env at launch.
    from ..api.settings_api import _get_setting, _put_setting

    configs = _get_setting("tool_configs", {}) or {}
    if not isinstance(configs, dict):
        configs = {}
    configs[provider_id] = {"mode": mode, "model": model,
                            "provider": key_provider}
    _put_setting("tool_configs", configs)
    path, what = _write_tool_config(provider_id, mode, model, key_provider)
    registry.clear_cache()
    audit.log(user["id"], "connect.configure",
              {"provider": provider_id, "mode": mode, "model": model,
               "key_provider": key_provider, "config_path": str(path)})
    return {"provider": _one(provider_id), "configured": True,
            "mode": mode, "model": model,
            "config_path": str(path), "wrote": what,
            "message": f"{cat['label']} configured — wrote {what} to "
                       f"{path}. Any API key was stored encrypted in "
                       "OpenExplee's settings store (never in the config "
                       "file or logs) and is injected as an env var when "
                       "the tool runs."}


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
    # Fast snapshot FIRST: its <=300ms local probes seed the shared
    # ollama/llamacpp caches, so the resolution + per-link _build_named
    # below reuse them instead of paying full probe timeouts.
    statuses = _status_map()
    active = registry.get_provider()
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

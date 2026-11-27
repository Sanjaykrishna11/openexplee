"""Provider registry — resolves which LLM backend to use.

Priority (per contract):
  1. env OPENEXPLEE_PROVIDER override ('mock'|'ollama'|'openai'|'anthropic'|
     'cli'|any PRESETS name, e.g. 'openrouter'/'groq'/'cerebras'/'llamacpp')
  2. Enabled local CLI subscription (app_settings 'engine'.use_cli is true)
  3. Local Ollama, if reachable (2s probe, result cached)
  4. BYOK keys stored (Fernet-encrypted) in app_settings 'provider_keys'
  5. MockProvider fallback — provider.name is then "mock (fallback)"

Provider objects expose .name and .chat(...). list_provider_status() powers
the settings UI and never exposes raw keys (only masked tails).
"""
from __future__ import annotations

import json
import os
import time

import httpx

from ..db import get_conn
from ..security import decrypt_secret
from . import catalog
from .anthropic import AnthropicProvider
from .cli_bridge import CLIBridgeProvider
from .cli_bridge import login_status as cli_login_status
from .cli_bridge import status as cli_status
from .cli_bridge import status_fast as cli_status_fast
from .mock import MockProvider
from .openai_compat import OpenAICompatProvider

PRESETS: dict[str, dict] = {
    "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "model": "openai/gpt-4o-mini"},
    "deepseek": {"base_url": "https://api.deepseek.com/v1", "model": "deepseek-chat"},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "model": "llama-3.3-70b-versatile"},
    "cerebras": {"base_url": "https://api.cerebras.ai/v1", "model": "llama-3.3-70b"},
    "github": {"base_url": "https://models.github.ai/inference", "model": "openai/gpt-4o-mini"},
    "huggingface": {"base_url": "https://router.huggingface.co/v1", "model": "meta-llama/Llama-3.3-70B-Instruct"},
    "nvidia": {"base_url": "https://integrate.api.nvidia.com/v1", "model": "meta/llama-3.3-70b-instruct"},
    "cloudflare": {"base_url": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1", "model": "@cf/meta/llama-3.3-70b-fp8-fast"},
    "mistral": {"base_url": "https://api.mistral.ai/v1", "model": "mistral-small-latest"},
    "sambanova": {"base_url": "https://api.sambanova.ai/v1", "model": "Meta-Llama-3.3-70B-Instruct"},
    "cohere": {"base_url": "https://api.cohere.ai/compatibility/v1", "model": "command-r"},
    "ollama": {"base_url": "http://localhost:11434/v1", "model": "llama3.1"},
    "llamacpp": {"base_url": "http://localhost:8080/v1", "model": "local-model"},
}

# Honest free-tier notes + suggested free models per preset.
PRESET_META: dict[str, dict] = {
    "openrouter": {
        "free_tier": "Free models available (look for :free variants); key still required",
        "free_models": ["openai/gpt-oss-20b:free",
                        "meta-llama/llama-3.3-70b-instruct:free"],
    },
    "groq": {
        "free_tier": "Free developer tier with rate limits",
        "free_models": ["llama-3.3-70b-versatile"],
    },
    "cerebras": {
        "free_tier": "Free tier with rate limits — very fast inference",
        "free_models": ["llama-3.3-70b"],
    },
    "github": {
        "free_tier": "Free with a GitHub account (personal access token), rate-limited",
        "free_models": ["openai/gpt-4o-mini"],
    },
    "huggingface": {
        "free_tier": "Free monthly inference credits on the HF router",
        "free_models": ["meta-llama/Llama-3.3-70B-Instruct"],
    },
    "nvidia": {
        "free_tier": "Free API key with build.nvidia.com credits",
        "free_models": ["meta/llama-3.3-70b-instruct"],
    },
    "cloudflare": {
        "free_tier": "Free 10,000 neurons/day; put your account ID in the base URL",
        "free_models": ["@cf/meta/llama-3.3-70b-fp8-fast"],
    },
    "mistral": {
        "free_tier": "Free Experiment tier in La Plateforme",
        "free_models": ["mistral-small-latest"],
    },
    "sambanova": {
        "free_tier": "Free tier credits for new accounts",
        "free_models": ["Meta-Llama-3.3-70B-Instruct"],
    },
    "cohere": {
        "free_tier": "Free trial key, rate-limited, non-production use",
        "free_models": ["command-r"],
    },
    "deepseek": {
        "free_tier": "Paid, low cost (no free tier)",
        "free_models": [],
    },
    "openai": {
        "free_tier": "Paid (no free tier)",
        "free_models": [],
    },
}
# Default fallback chain (user-reorderable, persisted in engine prefs):
# free subscription CLIs first (Antigravity → Codex → Kilo → OpenCode →
# the rest), then free API presets, then local Ollama, then mock.
DEFAULT_PRIORITY = list(catalog.DEFAULT_CHAIN)
OLLAMA_PROBE_URL = "http://localhost:11434/api/tags"

_cache: dict = {"provider": None, "at": 0.0}
CACHE_TTL = 30.0
_ollama_cache: dict = {"ok": None, "at": 0.0}
OLLAMA_CACHE_TTL = 60.0
_llamacpp_cache: dict = {"ok": None, "at": 0.0}
LLAMACPP_CACHE_TTL = 30.0


def clear_cache() -> None:
    _cache["provider"] = None
    _cache["at"] = 0.0
    _ollama_cache["ok"] = None
    _ollama_cache["at"] = 0.0
    _llamacpp_cache["ok"] = None
    _llamacpp_cache["at"] = 0.0
    try:
        from .cli_bridge import clear_status_cache

        clear_status_cache()
    except Exception:
        pass


def cached_provider_name() -> str:
    """The active provider's name from the resolution cache ONLY.

    Never probes anything (no CLI --version runs, no HTTP). Used by the
    health endpoint, which must stay fast; returns 'unknown' until a real
    resolution has populated the cache.
    """
    provider = _cache.get("provider")
    return provider.name if provider is not None else "unknown"


# ------------------------------------------------------------ settings reads
def _read_setting(key: str, default=None):
    try:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
        if row is None or row["value"] is None:
            return default
        try:
            return json.loads(row["value"])
        except (ValueError, TypeError):
            return row["value"]
    except Exception:
        return default


def get_engine_prefs() -> dict:
    prefs = _read_setting("engine", {}) or {}
    if not isinstance(prefs, dict):
        prefs = {}
    models = prefs.get("models") or {}
    if not isinstance(models, dict):
        models = {}
    return {
        "use_cli": bool(prefs.get("use_cli", True)),
        "priority": prefs.get("priority") or list(DEFAULT_PRIORITY),
        "provider": prefs.get("provider") or "",
        "models": models,
    }


def _write_engine_prefs(prefs: dict) -> None:
    from ..api.settings_api import _put_setting  # local import: avoids a cycle

    _put_setting("engine", prefs)


def get_provider_tests() -> dict:
    """Recorded connection-test results: {name: {ok, at, message}}."""
    tests = _read_setting("provider_tests", {}) or {}
    return tests if isinstance(tests, dict) else {}


def record_provider_test(name: str, ok: bool, message: str = "") -> dict:
    from datetime import datetime, timezone

    from ..api.settings_api import _put_setting  # local import: avoids a cycle

    tests = get_provider_tests()
    tests[name] = {
        "ok": bool(ok),
        "at": datetime.now(timezone.utc).isoformat(),
        "message": (message or "")[:300],
    }
    _put_setting("provider_tests", tests)
    return tests[name]


def cli_usable(name: str) -> bool:
    """A CLI can serve traffic only when installed AND connected: a real
    login signal, or — for tools with no readable signal — a recorded
    successful test prompt."""
    login = cli_login_status(name)
    if not login["installed"]:
        return False
    if login["connected"] is True:
        return True
    if login["connected"] is None:
        test = get_provider_tests().get(f"cli:{name}") or {}
        return bool(test.get("ok"))
    return False


def effective_model(name: str, keys: dict, prefs: dict) -> str:
    """The model that would be used for a provider: explicit key-form model
    → user/auto-selected model (engine prefs) → best free model → preset
    default."""
    entry = keys.get(name) or {}
    if entry.get("model"):
        return entry["model"]
    chosen = (prefs.get("models") or {}).get(name)
    if chosen:
        return chosen
    best = catalog.best_free_model(name)
    if best:
        return best
    preset = PRESETS.get(name) or {}
    return preset.get("model", "")


def ensure_default_model(name: str) -> str:
    """Auto-select the provider's best free model (persisted in engine
    prefs) when the user has not chosen one. Returns the effective model."""
    prefs = get_engine_prefs()
    keys = _stored_keys()
    current = effective_model(name, keys, prefs)
    chosen = (prefs.get("models") or {}).get(name)
    entry_model = (keys.get(name) or {}).get("model")
    if not chosen and not entry_model:
        best = catalog.best_free_model(name)
        if best:
            prefs.setdefault("models", {})[name] = best
            _write_engine_prefs(prefs)
            clear_cache()
            return best
    return current


def set_active_model(name: str, model: str) -> None:
    prefs = get_engine_prefs()
    prefs.setdefault("models", {})[name] = model
    _write_engine_prefs(prefs)
    clear_cache()


def _stored_keys() -> dict:
    """Return {provider_name: {api_key(plaintext), model, base_url}}."""
    raw = _read_setting("provider_keys", {}) or {}
    out: dict = {}
    if isinstance(raw, dict):
        for name, entry in raw.items():
            if isinstance(entry, dict):
                out[name] = {
                    "api_key": decrypt_secret(entry.get("api_key", "") or ""),
                    "model": entry.get("model") or "",
                    "base_url": entry.get("base_url") or "",
                }
            elif isinstance(entry, str):  # legacy: bare encrypted key
                out[name] = {"api_key": decrypt_secret(entry),
                             "model": "", "base_url": ""}
    return out


def mask_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 4:
        return "••••"
    return "••••" + key[-4:]


# ------------------------------------------------------------------- probes
# Fast-path cap for local-server HTTP probes: the plain providers/chain
# GET path must never sit on a multi-second timeout for a server that is
# not running, so its probes are capped at 300ms. Results share the same
# caches as the full probes, so a fast probe also seeds _build_named /
# get_provider (and the startup pre-warm's full probe refreshes them).
FAST_LOCAL_PROBE_TIMEOUT = 0.3


def ollama_reachable(timeout: float = 2.0) -> bool:
    now = time.time()
    if _ollama_cache["ok"] is not None and now - _ollama_cache["at"] < OLLAMA_CACHE_TTL:
        return bool(_ollama_cache["ok"])
    ok = False
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(OLLAMA_PROBE_URL)
            ok = resp.status_code == 200
    except Exception:
        ok = False
    _ollama_cache["ok"] = ok
    _ollama_cache["at"] = now
    return ok


def llamacpp_reachable(timeout: float = 1.0) -> bool:
    """Honest local probe for a llama.cpp server, like ollama_reachable().

    GET {base_url}/models with a ~1s timeout, result cached. A saved key
    alone NEVER counts as connected for llamacpp — nothing is running
    until the server answers.
    """
    now = time.time()
    if (_llamacpp_cache["ok"] is not None
            and now - _llamacpp_cache["at"] < LLAMACPP_CACHE_TTL):
        return bool(_llamacpp_cache["ok"])
    entry = _stored_keys().get("llamacpp") or {}
    base = (entry.get("base_url") or PRESETS["llamacpp"]["base_url"]).rstrip("/")
    ok = False
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(f"{base}/models")
            ok = resp.status_code == 200
    except Exception:
        ok = False
    _llamacpp_cache["ok"] = ok
    _llamacpp_cache["at"] = now
    return ok


# -------------------------------------------------------------- construction
def _build_named(name: str, keys: dict, prefs: dict | None = None):
    """Build a provider by name, or return None if it isn't usable."""
    name = (name or "").strip().lower()
    if prefs is None:
        prefs = get_engine_prefs()
    if name == "mock":
        return MockProvider()
    if name.startswith("cli:"):
        cli_name = name[4:]
        if not cli_usable(cli_name):
            return None
        return CLIBridgeProvider(cli_name=cli_name)
    if name == "cli":
        from .cli_bridge import CLI_ORDER

        for cli_name in CLI_ORDER:
            if cli_usable(cli_name):
                return CLIBridgeProvider(cli_name=cli_name)
        return None
    if name == "anthropic":
        entry = keys.get("anthropic") or {}
        api_key = entry.get("api_key") or os.environ.get("ANTHROPIC_API_KEY", "")
        if not api_key:
            return None
        model = entry.get("model") or (prefs.get("models") or {}).get("anthropic") or None
        return AnthropicProvider(api_key=api_key, model=model)
    if name in PRESETS:
        preset = PRESETS[name]
        entry = keys.get(name) or {}
        base_url = entry.get("base_url") or preset["base_url"]
        model = (entry.get("model") or (prefs.get("models") or {}).get(name)
                 or preset["model"])
        api_key = entry.get("api_key") or ""
        if name == "openai" and not api_key:
            api_key = os.environ.get("OPENAI_API_KEY", "")
        if name == "ollama":
            if not ollama_reachable():
                return None
            return OpenAICompatProvider(base_url=base_url, api_key=api_key,
                                        model=model, name="ollama (local)")
        # Every other preset is a hosted API and needs a key; only the
        # local llama.cpp server runs keyless — but it must actually be
        # running (probed), never assumed from a saved key/config.
        if name == "llamacpp" and not llamacpp_reachable():
            return None
        if name != "llamacpp" and not api_key:
            return None
        label = name if name != "llamacpp" else "llama.cpp (local)"
        return OpenAICompatProvider(base_url=base_url, api_key=api_key,
                                    model=model, name=label)
    return None


def get_provider():
    """Resolve the active provider per the priority chain. Never raises."""
    now = time.time()
    if _cache["provider"] is not None and now - _cache["at"] < CACHE_TTL:
        return _cache["provider"]
    provider = _resolve()
    _cache["provider"] = provider
    _cache["at"] = now
    return provider


def _resolve():
    keys = _stored_keys()
    prefs = get_engine_prefs()

    # 1. env override (or engine-pref provider override)
    override = (os.environ.get("OPENEXPLEE_PROVIDER", "").strip()
                or str(prefs.get("provider") or "").strip())
    if override:
        built = _build_named(override, keys)
        if built is not None:
            return built
        # override unusable -> fall through the normal chain

    # 2-4. priority chain — every link is skipped automatically when it is
    # not installed / not connected / has no key (see _build_named).
    for name in prefs.get("priority") or DEFAULT_PRIORITY:
        if name == "mock":
            continue
        if name == "cli" and not prefs.get("use_cli"):
            continue
        built = _build_named(name, keys, prefs)
        if built is not None:
            return built

    # 5. mock fallback
    fallback = MockProvider()
    fallback.name = "mock (fallback)"
    return fallback


# ---------------------------------------------------------------- test call
def test_provider(name: str) -> dict:
    """One tiny real call through a provider. Records the result (used as
    the Connected proof for API keys and for CLIs without a readable auth
    signal). Never raises; never logs secrets."""
    name = (name or "").strip().lower()
    try:
        if name.startswith("cli:") or name in catalog.CLI_IDS:
            cli_name = name[4:] if name.startswith("cli:") else name
            from .cli_bridge import run_prompt

            if not cli_login_status(cli_name)["installed"]:
                result = {"ok": False, "message": "CLI not installed"}
            else:
                out = run_prompt("Reply with the single word: OK",
                                 cli_name=cli_name, timeout=90)
                result = {"ok": bool(out), "message": "Test prompt answered"}
            record_provider_test(f"cli:{cli_name}", result["ok"], result["message"])
            return result
        if name == "mock":
            result = {"ok": True, "message": "Mock provider always answers (offline)"}
            record_provider_test("mock", True, result["message"])
            return result
        keys = _stored_keys()
        prefs = get_engine_prefs()
        provider = _build_named(name, keys, prefs)
        if provider is None:
            result = {"ok": False,
                      "message": "Not configured (no key / not reachable)"}
            record_provider_test(name, False, result["message"])
            return result
        out = provider.chat(
            [{"role": "user", "content": "Reply with the single word: OK"}],
            model=effective_model(name, keys, prefs) or None)
        result = {"ok": bool(out and str(out).strip()),
                  "message": "Test call answered"}
        record_provider_test(name, result["ok"], result["message"])
        return result
    except Exception as exc:  # a failed test is data, not a crash
        message = f"{type(exc).__name__}: {exc}"[:300]
        record_provider_test(name, False, message)
        return {"ok": False, "message": message}


# -------------------------------------------------------------------- status
def prewarm_provider_status() -> dict:
    """Compute the FULL provider status snapshot once (startup pre-warm).

    Runs the real --version probes and the local-server probes and leaves
    every cache warm (cli_bridge status + version caches, ollama /
    llamacpp probe caches, the provider-resolution cache), so the first
    Connect/Models page load is served by the fast path from warm data —
    including real version strings. Called from a daemon thread at
    startup (app.main); never raises to its caller beyond normal errors,
    which the thread wrapper logs and swallows.
    """
    clis = cli_status()  # full probe: fills status + version caches
    ollama_ok = ollama_reachable()
    llamacpp_ok = llamacpp_reachable()
    statuses = list_provider_status()
    active = get_provider()
    return {
        "providers": len(statuses),
        "clis_installed": [c["name"] for c in clis if c.get("installed")],
        "ollama_reachable": ollama_ok,
        "llamacpp_reachable": llamacpp_ok,
        "active": active.name,
    }


def list_provider_status(fast: bool = False) -> list[dict]:
    """Status for every known provider — safe for the settings UI (no raw keys).

    fast=True is the page-load path: CLI detection is shutil.which only
    (versions come from the probe cache, '' until the pre-warm/Refresh
    probe lands), login state is still read fresh, and the local-server
    probes are capped at FAST_LOCAL_PROBE_TIMEOUT. fast=False keeps the
    original full synchronous probing (Refresh, pre-warm, settings).
    """
    keys = _stored_keys()
    prefs = get_engine_prefs()
    if fast:
        # Seed the shared probe caches FIRST (<=300ms each) so the
        # get_provider() resolution below reuses them instead of paying
        # the full probe timeouts.
        ollama_ok = ollama_reachable(timeout=FAST_LOCAL_PROBE_TIMEOUT)
        llamacpp_reachable(timeout=FAST_LOCAL_PROBE_TIMEOUT)
        clis = {c["name"]: c for c in cli_status_fast()}
    else:
        clis = {c["name"]: c for c in cli_status()}
        ollama_ok = ollama_reachable()
    active = get_provider()

    out: list[dict] = []
    out.append({
        "name": "mock", "kind": "built-in", "configured": True, "available": True,
        "active": active.name.startswith("mock"),
        "detail": "Deterministic offline provider; always available.",
        "key_masked": "",
    })
    for cli_name, info in clis.items():
        out.append({
            "name": f"cli:{cli_name}", "kind": "cli",
            "configured": info["installed"], "available": info["installed"],
            "active": active.name == f"cli ({cli_name})",
            "detail": (f"Local CLI at {info['path']} (uses your local login; "
                       "nothing leaves this machine)" if info["installed"]
                       else "Not installed / not on PATH"),
            "key_masked": "",
            "enabled": bool(prefs.get("use_cli")),
            "label": info.get("label", cli_name),
            "free_tier": info.get("free_tier", ""),
            "install_hint": info.get("install_hint", ""),
            "version": info.get("version", ""),
        })
    out.append({
        "name": "ollama", "kind": "local",
        "configured": True, "available": ollama_ok,
        "active": active.name.startswith("ollama"),
        "detail": ("Reachable at http://localhost:11434" if ollama_ok
                   else "Not reachable at http://localhost:11434"),
        "key_masked": "",
        "model": (keys.get("ollama") or {}).get("model") or PRESETS["ollama"]["model"],
    })
    for name, preset in PRESETS.items():
        if name == "ollama":
            continue  # already listed above with its reachability probe
        entry = keys.get(name) or {}
        api_key = entry.get("api_key") or (
            os.environ.get("OPENAI_API_KEY", "") if name == "openai" else ""
        )
        meta = PRESET_META.get(name, {})
        needs_key = name != "llamacpp"
        configured = bool(api_key) if needs_key else True
        available = configured
        if needs_key:
            detail = ("API key stored (encrypted)" if entry.get("api_key")
                      else "API key from environment" if api_key
                      else "No API key configured")
        else:
            available = (llamacpp_reachable(timeout=FAST_LOCAL_PROBE_TIMEOUT)
                         if fast else llamacpp_reachable())
            detail = (f"llama.cpp server answering at {preset['base_url']}"
                      if available else
                      f"llama.cpp server not reachable at {preset['base_url']} "
                      "(nothing is running there)")
        out.append({
            "name": name, "kind": "byok" if needs_key else "local",
            "configured": configured, "available": available,
            "active": (active.name == name or active.name.startswith(f"{name} ")
                       or (name == "llamacpp"
                           and active.name.startswith("llama.cpp"))),
            "detail": detail,
            "key_masked": mask_key(api_key),
            "model": entry.get("model") or preset.get("model", ""),
            "free_tier": meta.get("free_tier", ""),
            "free_models": meta.get("free_models", []),
        })
    # Anthropic is not an OpenAI-compatible preset; list it separately.
    entry = keys.get("anthropic") or {}
    api_key = entry.get("api_key") or os.environ.get("ANTHROPIC_API_KEY", "")
    out.append({
        "name": "anthropic", "kind": "byok",
        "configured": bool(api_key), "available": bool(api_key),
        "active": active.name == "anthropic" or active.name.startswith("anthropic "),
        "detail": ("API key stored (encrypted)" if entry.get("api_key")
                   else "API key from environment" if api_key
                   else "No API key configured"),
        "key_masked": mask_key(api_key),
        "model": entry.get("model") or "",
        "free_tier": "Paid (no free tier)",
        "free_models": [],
    })
    _enrich_status(out, keys, prefs, clis, fast=fast)
    return out


def _enrich_status(out: list[dict], keys: dict, prefs: dict,
                   clis: dict | None = None, fast: bool = False) -> None:
    """Merge catalog data + honest connection state into status entries.

    Adds: id, label, cost, cost_note, logo, connect_kind, connected,
    status (connected | not_connected | not_installed | key_saved |
    unknown), account, active_model. Existing fields are left untouched.
    """
    tests = get_provider_tests()
    if clis is None:
        clis = {c["name"]: c for c in
                (cli_status_fast() if fast else cli_status())}
    for entry in out:
        raw_name = entry.get("name", "")
        pid = raw_name[4:] if raw_name.startswith("cli:") else raw_name
        entry["id"] = pid
        cat = catalog.get(pid) or {}
        if cat:
            entry.setdefault("label", cat["label"])
            entry["cost"] = cat["cost"]
            entry["cost_note"] = cat["cost_note"]
            entry["logo"] = cat["logo"]
            entry["connect_kind"] = cat["connect_kind"]
            entry["badge"] = cat["badge"]
        entry["active_model"] = effective_model(pid, keys, prefs)
        if pid == "mock":
            entry["connected"] = True
            entry["status"] = "connected"
        elif raw_name.startswith("cli:"):
            info = clis.get(pid, {})
            login_connected = info.get("connected")
            test_ok = bool((tests.get(f"cli:{pid}") or {}).get("ok"))
            entry["account"] = info.get("account", "")
            entry["login_signal"] = info.get("login_signal", "")
            if not info.get("installed"):
                entry["connected"] = False
                entry["status"] = "not_installed"
            elif login_connected is True or test_ok:
                entry["connected"] = True
                entry["status"] = "connected"
            elif login_connected is None:
                entry["connected"] = False
                entry["status"] = "unknown"
            else:
                entry["connected"] = False
                entry["status"] = "not_connected"
        elif pid == "ollama":
            entry["connected"] = bool(entry.get("available"))
            entry["status"] = "connected" if entry["connected"] else "not_connected"
        elif pid == "llamacpp":
            # Local server, probed like Ollama: a saved key/config alone
            # must never read as "key saved — not tested" or Connected.
            entry["connected"] = bool(entry.get("available"))
            entry["status"] = "connected" if entry["connected"] else "not_connected"
        else:  # API-key providers
            test_ok = bool((tests.get(pid) or {}).get("ok"))
            if entry.get("configured") and test_ok:
                entry["connected"] = True
                entry["status"] = "connected"
            elif entry.get("configured"):
                entry["connected"] = False
                entry["status"] = "key_saved"
            else:
                entry["connected"] = False
                entry["status"] = "not_connected"

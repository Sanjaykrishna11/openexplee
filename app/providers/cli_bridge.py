"""CLI bridge — shell out to locally installed AI CLIs.

Uses the user's own local CLI logins (claude, codex, opencode, kilo, gemini,
antigravity, goose, kiro, copilot, qwen, amazonq, aider, continue).
Logins never leave the machine: this module only runs the binaries
locally via subprocess, in a temporary working directory.

Login detection (login_status) is REAL per tool: it checks the auth files
or config each CLI actually writes on sign-in (documented per tool in
LOGIN below), or a recorded successful test prompt where a tool exposes
no readable auth signal (connected=None → "unknown", never faked True).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .base import BaseProvider

logger = logging.getLogger(__name__)

# name -> headless invocation template ({prompt} is passed as a single argv).
# argv[0] is resolved through CLI_BINARIES at runtime (e.g. Antigravity's
# real command is `agy`; older installs exposed `antigravity`).
CLI_COMMANDS: dict[str, list[str]] = {
    "claude": ["claude", "-p", "{prompt}"],
    "codex": ["codex", "exec", "{prompt}"],
    "opencode": ["opencode", "run", "{prompt}"],
    "kilo": ["kilo", "run", "{prompt}"],
    "gemini": ["gemini", "-p", "{prompt}"],
    "antigravity": ["agy", "-p", "{prompt}"],
    "goose": ["goose", "run", "--no-session", "-t", "{prompt}"],
    "kiro": ["kiro-cli", "chat", "--no-interactive", "{prompt}"],
    "copilot": ["copilot", "-p", "{prompt}", "-s", "--allow-all-tools",
                "--no-ask-user"],
    "qwen": ["qwen", "-p", "{prompt}"],
    "amazonq": ["q", "chat", "--no-interactive", "--trust-all-tools",
                "{prompt}"],
    "aider": ["aider", "--message", "{prompt}", "--yes-always",
              "--no-auto-commits", "--no-git", "--no-check-update"],
    "continue": ["cn", "-p", "{prompt}", "--silent"],
}
# Candidate command names per CLI (first one found on PATH wins).
CLI_BINARIES: dict[str, list[str]] = {
    "antigravity": ["agy", "antigravity"],
    "kiro": ["kiro-cli"],
    "amazonq": ["q"],
    "continue": ["cn"],
}
CLI_ORDER = ["claude", "codex", "opencode", "kilo", "gemini", "antigravity",
             "goose", "kiro", "copilot", "qwen", "amazonq", "aider",
             "continue"]
RUN_TIMEOUT_SECONDS = 300

# Display/free-tier metadata per CLI. version_args defaults to ["--version"].
CLI_META: dict[str, dict] = {
    "claude": {
        "label": "Claude Code",
        "free_tier": "Uses your Claude account login (subscription or API billing)",
        "install_hint": "Install Claude Code: npm install -g @anthropic-ai/claude-code",
        "version_args": ["--version"],
    },
    "codex": {
        "label": "Codex CLI",
        "free_tier": "Uses your OpenAI/ChatGPT account login",
        "install_hint": "Install Codex: npm install -g @openai/codex",
        "version_args": ["--version"],
    },
    "opencode": {
        "label": "OpenCode",
        "free_tier": "Free/open-source; uses whatever provider you configured in OpenCode",
        "install_hint": "Install OpenCode: npm install -g opencode-ai",
        "version_args": ["--version"],
    },
    "kilo": {
        "label": "Kilo Code",
        "free_tier": ("Free: the CLI is free/open-source (MIT) and its Auto Free "
                      "router (kilo/kilo-auto/free) routes to free models "
                      "through the Kilo Gateway at $0"),
        "install_hint": "Install Kilo Code: npm install -g @kilocode/cli",
        "version_args": ["--version"],
    },
    "gemini": {
        "label": "Gemini CLI",
        "free_tier": ("Free Google-login tier for individuals moved to Antigravity CLI "
                      "in June 2026; Gemini CLI still works with a Gemini API key "
                      "or Code Assist license"),
        "install_hint": "Install Gemini CLI: npm install -g @google/gemini-cli",
        "version_args": ["--version"],
    },
    "antigravity": {
        "label": "Antigravity CLI",
        "free_tier": "Google's free path: free account with a weekly quota",
        "install_hint": ("Install Antigravity CLI (command: agy): "
                         "https://antigravity.google — Windows PowerShell: "
                         "irm https://antigravity.google/cli/install.ps1 | iex"),
        "version_args": ["--version"],
    },
    "goose": {
        "label": "Goose",
        "free_tier": ("Free/open-source (Apache-2.0); uses whatever provider you "
                      "configured in Goose, including free local Ollama models"),
        "install_hint": "Install Goose: https://block.github.io/goose/",
        "version_args": ["--version"],
    },
    "kiro": {
        "label": "Kiro CLI",
        "free_tier": ("Free tier: $0 plan with 50 credits/month — sign in with an "
                      "AWS Builder ID or social login (API-key auth is paid-only)"),
        "install_hint": "Install Kiro CLI: https://kiro.dev",
        "version_args": ["--version"],
    },
    "copilot": {
        "label": "GitHub Copilot CLI",
        "free_tier": ("Works with the GitHub Copilot Free plan (limited monthly "
                      "requests) and paid plans; login via `copilot login` or GH_TOKEN"),
        "install_hint": "Install Copilot CLI: npm install -g @github/copilot",
        "version_args": ["--version"],
    },
    "qwen": {
        "label": "Qwen Code",
        "free_tier": ("Free Qwen OAuth tier was discontinued on 2026-04-15; free "
                      "path today is local models via Ollama/vLLM or a BYOK key"),
        "install_hint": "Install Qwen Code: npm install -g @qwen-code/qwen-code",
        "version_args": ["--version"],
    },
    "amazonq": {
        "label": "Amazon Q Developer CLI (legacy)",
        "free_tier": ("Free tier: 50 agentic requests/month with a free AWS Builder "
                      "ID. Deprecated — AWS replaced it with Kiro CLI"),
        "install_hint": "Legacy — install Kiro CLI instead: https://kiro.dev",
        "version_args": ["--version"],
    },
    "aider": {
        "label": "Aider",
        "free_tier": ("Free/open-source (Apache-2.0); needs a model — free path is "
                      "local Ollama models or free API keys"),
        "install_hint": "Install Aider: pip install aider-chat (https://aider.chat)",
        "version_args": ["--version"],
    },
    "continue": {
        "label": "Continue CLI",
        "free_tier": ("Free/open-source; free path is local models or Continue "
                      "Hub free models"),
        "install_hint": "Install Continue CLI: npm install -g @continuedev/cli",
        "version_args": ["--version"],
    },
}


# ------------------------------------------------------------- login flows
# Per-CLI sign-in: the command Connect launches, whether it authenticates in
# the browser or in a terminal, and the REAL on-disk signal that proves a
# login exists. Signals:
#   files        — any of these files exists (paths are ~-relative)
#   dirs_nonempty— any of these dirs exists and holds at least one file
#   env          — any of these env vars is set (counts as configured)
#   mode "test"  — the tool exposes no readable auth file we can rely on;
#                  connected stays None (unknown) until a test prompt passes.
LOGIN: dict[str, dict] = {
    "claude": {
        "cmd": ["claude", "auth", "login"], "mode": "browser",
        "files": ["~/.claude/.credentials.json"],
        "signal": "auth file ~/.claude/.credentials.json (written by Claude Code on sign-in)",
    },
    "codex": {
        "cmd": ["codex", "login"], "mode": "browser",
        "files": ["~/.codex/auth.json"],
        "signal": "auth file ~/.codex/auth.json (written by `codex login`)",
    },
    "opencode": {
        "cmd": ["opencode", "auth", "login"], "mode": "browser",
        "files": ["~/.local/share/opencode/auth.json"],
        "signal": "auth file ~/.local/share/opencode/auth.json (written by `opencode auth login`)",
    },
    "kilo": {
        "cmd": ["kilo", "auth", "login"], "mode": "browser",
        "files": ["~/.local/share/kilo/auth.json",
                  "~/.local/share/opencode/auth.json"],
        "signal": "auth file ~/.local/share/kilo/auth.json (written by `kilo auth login`)",
    },
    "gemini": {
        "cmd": ["gemini"], "mode": "browser",
        "files": ["~/.gemini/oauth_creds.json", "~/.gemini/google_accounts.json"],
        "env": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "signal": "OAuth files under ~/.gemini/ (written on Google sign-in) or a Gemini API key env var",
    },
    "antigravity": {
        "cmd": ["agy"], "mode": "browser",
        "test": True,
        "signal": ("no readable auth file is documented for agy — connection is "
                   "proven by a successful test prompt instead"),
    },
    "goose": {
        "cmd": ["goose", "configure"], "mode": "terminal",
        "files": ["~/.config/goose/config.yaml",
                  "~/AppData/Roaming/Block/goose/config/config.yaml"],
        "signal": "provider config ~/.config/goose/config.yaml (written by `goose configure`)",
    },
    "kiro": {
        "cmd": ["kiro-cli", "login"], "mode": "browser",
        "dirs_nonempty": ["~/.aws/sso/cache"],
        "files": ["~/.kiro/auth.json", "~/.local/share/kiro-cli/auth.json"],
        "signal": "SSO token cache under ~/.aws/sso/cache (written by `kiro-cli login`)",
    },
    "copilot": {
        "cmd": ["copilot", "login"], "mode": "browser",
        "files": ["~/.config/github-copilot/hosts.json",
                  "~/.config/github-copilot/users.json"],
        "env": ["GH_TOKEN", "GITHUB_TOKEN"],
        "signal": "host file ~/.config/github-copilot/hosts.json (written by `copilot login`) or GH_TOKEN env",
    },
    "qwen": {
        "cmd": ["qwen"], "mode": "browser",
        "files": ["~/.qwen/oauth_creds.json", "~/.qwen/settings.json"],
        "env": ["OPENAI_API_KEY"],
        "signal": "OAuth/settings files under ~/.qwen/ or an OpenAI-compatible key env var",
    },
    "amazonq": {
        "cmd": ["q", "login"], "mode": "browser",
        "dirs_nonempty": ["~/.aws/sso/cache"],
        "signal": "SSO token cache under ~/.aws/sso/cache (written by `q login`)",
    },
    "aider": {
        "cmd": None, "mode": "terminal",
        "files": ["~/.aider.conf.yml", "~/.aider.model.metadata.json"],
        "env": ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"],
        "signal": "config ~/.aider.conf.yml or a model API key env var (Aider has no account login)",
    },
    "continue": {
        "cmd": None, "mode": "terminal",
        "files": ["~/.continue/config.yaml", "~/.continue/config.json"],
        "signal": "config under ~/.continue/ (Continue has no account login; it uses the models you configure)",
    },
}


# ------------------------------------------------------- executable lookup
# Centralised resolution + argv building (Windows shim fix).
#
# On Windows, npm-installed CLIs are `.cmd`/`.bat` shims. CreateProcess
# cannot launch those directly from Python (WinError 2 / %1 is not a valid
# Win32 application), so EVERY launch site — the --version probe, the
# login launch and run_prompt — must go through build_argv(), which wraps
# .cmd/.bat targets in `cmd.exe /c`. Resolution goes through shutil.which,
# which respects PATHEXT on Windows and plain PATH lookup elsewhere.
REPO_ROOT = Path(__file__).resolve().parents[2]
AIDER_VENV_DIR = REPO_ROOT / ".venv-aider"


def aider_venv_binary() -> str | None:
    """Aider installed in the isolated .venv-aider (never the app .venv)."""
    if sys.platform.startswith("win"):
        cand = AIDER_VENV_DIR / "Scripts" / "aider.exe"
    else:
        cand = AIDER_VENV_DIR / "bin" / "aider"
    return str(cand) if cand.is_file() else None


def resolve_executable(name_or_path: str) -> str | None:
    """Resolve a command name (or explicit path) to a full path, or None.

    Uses shutil.which, so on Windows PATHEXT (.EXE/.CMD/.BAT/...) is
    honoured and a `qwen.cmd` npm shim is found exactly like `qwen.exe`.
    """
    if not name_or_path:
        return None
    if os.sep in name_or_path or (os.altsep and os.altsep in name_or_path):
        p = Path(name_or_path)
        if p.is_file():
            return str(p)
        found = shutil.which(name_or_path)
        return found
    return shutil.which(name_or_path)


def build_argv(resolved: str, args: list[str] | tuple = ()) -> list[str]:
    """Build a launchable argv for a resolved executable.

    On win32, .cmd/.bat shims are wrapped as [cmd.exe, /c, resolved, *args];
    everything else (and every platform other than win32) is launched
    directly. This is the single place that knows about the shim rule.
    """
    argv = [str(a) for a in args]
    if sys.platform.startswith("win") and resolved.lower().endswith((".cmd", ".bat")):
        return ["cmd.exe", "/c", resolved, *argv]
    return [resolved, *argv]


def _binary(name: str) -> str:
    """Candidate command NAME for a CLI (unresolved; see resolve_executable).

    Aider prefers the isolated .venv-aider install over anything on PATH.
    """
    if name == "aider":
        venv_bin = aider_venv_binary()
        if venv_bin:
            return venv_bin
    candidates = CLI_BINARIES.get(name) or [(CLI_COMMANDS.get(name) or [name])[0]]
    for cand in candidates:
        if resolve_executable(cand):
            return cand
    return candidates[0]


def _resolved_binary(name: str) -> str | None:
    """Full resolved path for a CLI's binary, or None when not installed."""
    raw = _binary(name)
    return resolve_executable(raw)


def _expand(p: str) -> Path:
    return Path(os.path.expanduser(p))


def _account_hint(paths: list[Path]) -> str:
    """Best-effort signed-in account label from an auth file (email only —
    token values are never read into the result)."""
    for path in paths:
        try:
            if not path.is_file() or path.stat().st_size > 65536:
                continue
            data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue
        found = _find_email(data)
        if found:
            return found
    return ""


def _find_email(obj, depth: int = 0) -> str:
    if depth > 3:
        return ""
    if isinstance(obj, dict):
        for key, val in obj.items():
            if "email" in str(key).lower() and isinstance(val, str) and "@" in val:
                return val
        for val in obj.values():
            out = _find_email(val, depth + 1)
            if out:
                return out
    elif isinstance(obj, list):
        for val in obj:
            out = _find_email(val, depth + 1)
            if out:
                return out
    return ""


def login_status(name: str) -> dict:
    """Real login detection for one CLI.

    Returns {installed, connected (True/False/None=unknown), signal, account,
    login_mode, login_cmd}. connected is only True on a positive on-disk or
    env signal; for tools with no readable signal it stays None and the
    caller falls back to a recorded successful test prompt.
    """
    spec = LOGIN.get(name, {})
    path = _resolved_binary(name)
    installed = bool(path)
    connected: bool | None = None
    account = ""
    if installed:
        if spec.get("test"):
            connected = None
        else:
            hit_files = [_expand(p) for p in spec.get("files", [])]
            file_hit = any(p.is_file() for p in hit_files)
            dir_hit = False
            for d in spec.get("dirs_nonempty", []):
                dp = _expand(d)
                try:
                    dir_hit = dir_hit or (dp.is_dir() and any(dp.iterdir()))
                except Exception:
                    pass
            env_hit = any(os.environ.get(v) for v in spec.get("env", []))
            connected = bool(file_hit or dir_hit or env_hit)
            if connected:
                account = _account_hint([p for p in hit_files if p.is_file()])
    return {
        "installed": installed,
        "connected": connected,
        "signal": spec.get("signal", ""),
        "account": account,
        "login_mode": spec.get("mode", ""),
        "login_cmd": spec.get("cmd"),
    }


def _probe_version(path: str, version_args: list[str]) -> str:
    """Best-effort version probe; first stdout line (<=80 chars), '' on failure.

    Goes through build_argv so a Windows .cmd/.bat shim is launched via
    cmd.exe /c instead of dying with WinError 2.
    """
    try:
        proc = subprocess.run(build_argv(path, version_args),
                              capture_output=True, text=True, timeout=1.5)
    except Exception:
        return ""
    lines = (proc.stdout or "").strip().splitlines()
    return lines[0].strip()[:80] if lines else ""


# ------------------------------------------------------------- status cache
# status() probes up to 13 binaries; without a cache every Connect page
# load (and every chain render) paid that cost twice. 60s TTL, thread-safe;
# the cache key includes PATH/HOME/USERPROFILE so tests (and real PATH
# changes) that swap the environment never see a stale snapshot.
STATUS_CACHE_TTL = 60.0
_status_cache: dict = {"at": 0.0, "key": None, "data": None}
_status_lock = threading.Lock()


def _status_cache_key() -> tuple:
    return (os.environ.get("PATH", ""), os.environ.get("HOME", ""),
            os.environ.get("USERPROFILE", ""), aider_venv_binary() or "")


def clear_status_cache() -> None:
    with _status_lock:
        _status_cache["at"] = 0.0
        _status_cache["key"] = None
        _status_cache["data"] = None
    with _version_lock:
        _version_cache["key"] = None
        _version_cache["versions"] = {}


# ------------------------------------------------------------ version cache
# Versions are the ONLY part of status that needs a subprocess, and on
# Windows the node-based CLIs (qwen/copilot .cmd shims) make even parallel
# --version probes slow. So versions live in their own cache, filled by
# the full status() probe (startup pre-warm / Refresh / any direct call),
# while the fast path (status_fast) reads them without ever spawning a
# subprocess — a version is "" until the background probe lands.
_version_cache: dict = {"key": None, "versions": {}}
_version_lock = threading.Lock()
_probe_thread: threading.Thread | None = None
_probe_thread_lock = threading.Lock()


def _cached_version(name: str) -> str:
    """Last probed version for a CLI under the current env key, or ''."""
    with _version_lock:
        if _version_cache["key"] != _status_cache_key():
            return ""
        return _version_cache["versions"].get(name, "")


def _store_version(name: str, version: str) -> None:
    key = _status_cache_key()
    with _version_lock:
        if _version_cache["key"] != key:
            _version_cache["key"] = key
            _version_cache["versions"] = {}
        _version_cache["versions"][name] = version


def _status_one(name: str) -> dict:
    """The expensive, cacheable part of status: binary resolution + the
    --version probe. Login state is NOT cached (see status())."""
    meta = CLI_META.get(name, {})
    path = _resolved_binary(name)
    version = ""
    if path:
        version = _probe_version(
            path, meta.get("version_args") or ["--version"])
        _store_version(name, version)
    return {
        "name": name,
        "installed": bool(path),
        "path": path or "",
        "label": meta.get("label", name),
        "free_tier": meta.get("free_tier", ""),
        "install_hint": meta.get("install_hint", ""),
        "version": version,
    }


def status(force_refresh: bool = False) -> list[dict]:
    """Detect installed CLIs (probes cached 60s, run in parallel, max 4).

    Returns [{name, installed, path, label, free_tier, install_hint, version}].
    Version probing never raises. force_refresh=True bypasses the cache
    (used only by the explicit Refresh endpoint). Only the probe results
    are cached — login state is read fresh on every call, so the Connect
    page's polling still flips a card to Connected the moment a login
    lands on disk, without waiting out the TTL.
    """
    key = _status_cache_key()
    now = time.monotonic()
    base = None
    if not force_refresh:
        with _status_lock:
            if (_status_cache["data"] is not None
                    and _status_cache["key"] == key
                    and now - _status_cache["at"] < STATUS_CACHE_TTL):
                base = [dict(e) for e in _status_cache["data"]]
    if base is None:
        with ThreadPoolExecutor(max_workers=4) as pool:
            base = list(pool.map(_status_one, CLI_ORDER))
        with _status_lock:
            _status_cache["at"] = time.monotonic()
            _status_cache["key"] = key
            _status_cache["data"] = base
    return [_merge_login(entry) for entry in base]


def _merge_login(entry: dict) -> dict:
    """Attach FRESH login state (file/env checks only — never cached, so
    Connect polling flips a card the moment a login lands on disk)."""
    login = login_status(entry["name"])
    merged = dict(entry)
    merged.update({
        "connected": login["connected"],
        "login_signal": login["signal"],
        "account": login["account"],
        "login_mode": login["login_mode"],
    })
    return merged


def _status_one_fast(name: str) -> dict:
    """Fast detection for one CLI: shutil.which ONLY (no subprocess).

    The version comes from the version cache — '' until a full probe
    (startup pre-warm, Refresh, or a direct status() call) has landed.
    """
    meta = CLI_META.get(name, {})
    path = _resolved_binary(name)
    return {
        "name": name,
        "installed": bool(path),
        "path": path or "",
        "label": meta.get("label", name),
        "free_tier": meta.get("free_tier", ""),
        "install_hint": meta.get("install_hint", ""),
        "version": _cached_version(name) if path else "",
    }


def status_fast() -> list[dict]:
    """Provider status WITHOUT any subprocess or version probing.

    installed = shutil.which only; login state = fresh file/env checks;
    version = whatever the last full probe cached ('' until then). This
    is the path the plain GET /api/connect/providers + /chain endpoints
    and the Doctor's providers check use — on a cold Windows box the
    full probe measured ~20s, this answers in milliseconds.
    """
    return [_merge_login(_status_one_fast(name)) for name in CLI_ORDER]


def _background_probe() -> None:
    try:
        status(force_refresh=True)
    except Exception as exc:  # a probe failure must never surface
        logger.warning("CLI version background probe failed: %s", exc)


def kick_background_probe() -> bool:
    """Start the full --version probe on a daemon thread (idempotent).

    Returns True when a new thread was started. The probe updates the
    status + version caches when it completes; callers never wait on it.
    """
    global _probe_thread
    with _probe_thread_lock:
        if _probe_thread is not None and _probe_thread.is_alive():
            return False
        _probe_thread = threading.Thread(
            target=_background_probe, name="openexplee-cli-version-probe",
            daemon=True)
        _probe_thread.start()
        return True


def first_available() -> str | None:
    for entry in status():
        if entry["installed"]:
            return entry["name"]
    return None


_KEY_ENV_VARS = {
    "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY",
    "groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY", "gemini": "GEMINI_API_KEY",
    "google": "GEMINI_API_KEY", "mistral": "MISTRAL_API_KEY",
    "cohere": "COHERE_API_KEY",
}


def _configured_tool_env(name: str) -> dict | None:
    """Subprocess env for terminal-configured tools (goose/aider/continue).

    The /configure endpoint stores BYOK keys ONLY in the encrypted
    provider_keys store; they are injected here, at launch time, as the
    env var the tool expects — never written to the tool's config file
    and never logged. Returns None (inherit env) when nothing is stored.
    """
    try:
        from . import registry

        configs = registry._read_setting("tool_configs", {}) or {}
        cfg = configs.get(name) if isinstance(configs, dict) else None
        if not isinstance(cfg, dict):
            return None
        env = dict(os.environ)
        if cfg.get("mode") == "ollama":
            env.setdefault("OLLAMA_HOST", "http://localhost:11434")
            return env
        if cfg.get("mode") == "api_key":
            provider = str(cfg.get("provider") or "").strip().lower()
            var = _KEY_ENV_VARS.get(provider)
            key = (registry._stored_keys().get(provider) or {}).get("api_key")
            if var and key:
                env[var] = key
                return env
    except Exception:
        return None
    return None


def run_prompt(prompt: str, cli_name: str | None = None,
               timeout: int = RUN_TIMEOUT_SECONDS) -> str:
    """Run a prompt through the first available (or named) CLI; return stdout."""
    name = cli_name or first_available()
    if not name:
        raise RuntimeError(
            "cli_bridge: no supported AI CLI found on PATH "
            "(looked for: " + ", ".join(CLI_ORDER) + ")"
        )
    template = CLI_COMMANDS.get(name)
    if template is None:
        raise RuntimeError(f"cli_bridge: unsupported CLI '{name}'")
    parts = [part.replace("{prompt}", prompt) for part in template]
    resolved = _resolved_binary(name)
    if not resolved:
        raise RuntimeError(f"cli_bridge: '{name}' is not installed on PATH")
    # build_argv wraps Windows .cmd/.bat npm shims in cmd.exe /c — launching
    # the shim directly is what produced WinError 2 for qwen/kiro.
    argv = build_argv(resolved, parts[1:])
    env = None
    if name in ("goose", "aider", "continue"):
        env = _configured_tool_env(name)
    with tempfile.TemporaryDirectory(prefix="openexplee-cli-") as tmpdir:
        try:
            proc = subprocess.run(
                argv, cwd=tmpdir, capture_output=True, text=True,
                timeout=timeout, env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"cli_bridge: '{name}' timed out after {timeout}s"
            ) from exc
        except OSError as exc:
            raise RuntimeError(f"cli_bridge: failed to launch '{name}': {exc}") from exc
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[:300]
        raise RuntimeError(
            f"cli_bridge: '{name}' exited with code {proc.returncode}: {err}"
        )
    return (proc.stdout or "").strip()


def _prompt_from_messages(messages: list[dict], json_mode: bool) -> str:
    parts = []
    for m in messages or []:
        content = m.get("content", "")
        if isinstance(content, list):
            content = " ".join(
                str(c.get("text", "")) for c in content if isinstance(c, dict)
            )
        role = m.get("role", "user")
        parts.append(f"{role}: {content}" if role == "system" else str(content))
    prompt = "\n\n".join(p for p in parts if p)
    if json_mode:
        prompt += "\n\nRespond with valid JSON only — no prose, no markdown fences."
    return prompt


class CLIBridgeProvider(BaseProvider):
    def __init__(self, cli_name: str | None = None) -> None:
        self.cli_name = cli_name or first_available()
        self.name = f"cli ({self.cli_name})" if self.cli_name else "cli (none found)"

    def chat(self, messages: list[dict], json_mode: bool = False,
             model: str | None = None) -> str:
        prompt = _prompt_from_messages(messages, json_mode)
        out = run_prompt(prompt, cli_name=self.cli_name)
        if json_mode:
            # Tolerate fenced JSON from CLIs.
            text = out.strip()
            if text.startswith("```"):
                text = text.strip("`")
                if text.lower().startswith("json"):
                    text = text[4:]
                text = text.strip()
            try:
                json.loads(text)
                return text
            except ValueError:
                start, end = text.find("{"), text.rfind("}")
                if start >= 0 and end > start:
                    candidate = text[start:end + 1]
                    json.loads(candidate)  # raises if still invalid
                    return candidate
                raise RuntimeError(
                    "cli_bridge: CLI did not return valid JSON in json_mode"
                )
        return out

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
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .base import BaseProvider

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
        "label": "Muse CLI",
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
        "label": "Muse CLI",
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


def _binary(name: str) -> str:
    candidates = CLI_BINARIES.get(name) or [(CLI_COMMANDS.get(name) or [name])[0]]
    for cand in candidates:
        if shutil.which(cand):
            return cand
    return candidates[0]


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
    path = shutil.which(_binary(name))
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
    """Best-effort version probe; first stdout line (<=80 chars), '' on failure."""
    try:
        proc = subprocess.run([path, *version_args], capture_output=True,
                              text=True, timeout=3)
    except Exception:
        return ""
    lines = (proc.stdout or "").strip().splitlines()
    return lines[0].strip()[:80] if lines else ""


def status() -> list[dict]:
    """Detect installed CLIs.

    Returns [{name, installed, path, label, free_tier, install_hint, version}].
    Version probing never raises.
    """
    out = []
    for name in CLI_ORDER:
        meta = CLI_META.get(name, {})
        path = shutil.which(_binary(name))
        version = ""
        if path:
            version = _probe_version(
                path, meta.get("version_args") or ["--version"])
        login = login_status(name)
        out.append({
            "name": name,
            "installed": bool(path),
            "path": path or "",
            "label": meta.get("label", name),
            "free_tier": meta.get("free_tier", ""),
            "install_hint": meta.get("install_hint", ""),
            "version": version,
            "connected": login["connected"],
            "login_signal": login["signal"],
            "account": login["account"],
            "login_mode": login["login_mode"],
        })
    return out


def first_available() -> str | None:
    for entry in status():
        if entry["installed"]:
            return entry["name"]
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
    argv = [part.replace("{prompt}", prompt) for part in template]
    argv[0] = shutil.which(_binary(name)) or _binary(name)
    with tempfile.TemporaryDirectory(prefix="openexplee-cli-") as tmpdir:
        try:
            proc = subprocess.run(
                argv, cwd=tmpdir, capture_output=True, text=True,
                timeout=timeout,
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

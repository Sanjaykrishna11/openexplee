"""Connect Accounts rebuild: catalog completeness, honest cost classes,
the default fallback chain + skip behaviour, the fake-CLI connect flow,
brand-logo assets, and the Connect page's served markup hooks.

No network and no real CLIs: fake binaries are shell scripts on a
controlled PATH, and login state is a real auth file under a fake HOME —
exactly the signals the production code checks.
"""
from __future__ import annotations

import os
import stat
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LOGOS = REPO / "frontend" / "assets" / "logos"


# ------------------------------------------------------------------ catalog
def test_catalog_completeness():
    from app.providers import catalog

    assert len(catalog.CATALOG) >= 28
    for pid, entry in catalog.CATALOG.items():
        assert entry["label"], pid
        assert entry["kind"] in ("cli", "api", "local", "builtin"), pid
        assert entry["connect_kind"] in (
            "cli_login", "api_key", "local_test", "none"), pid
        assert entry["cost"] in ("free", "freemium", "paid"), pid
        assert entry["cost_note"], pid
        assert isinstance(entry["free_models"], list), pid
        ins = entry["instructions"]
        assert ins["summary"] and ins["steps"], pid
        assert isinstance(ins["links"], list), pid
        assert isinstance(ins["troubleshooting"], list), pid
        if entry["cost"] == "paid":
            assert entry["free_models"] == [], pid


def test_catalog_includes_kilo_as_cli():
    from app.providers import catalog, cli_bridge

    kilo = catalog.get("kilo")
    assert kilo is not None and kilo["kind"] == "cli"
    assert "kilo" in cli_bridge.CLI_COMMANDS
    assert cli_bridge.CLI_COMMANDS["kilo"][0] == "kilo"


def test_cost_classification_anchors():
    from app.providers import catalog

    assert catalog.get("antigravity")["cost"] == "free"
    assert catalog.get("opencode")["cost"] == "free"
    assert catalog.get("kilo")["cost"] == "free"
    assert catalog.get("ollama")["cost"] == "free"
    # The user explicitly calls Codex paid — its usable path is a paid plan.
    assert catalog.get("codex")["cost"] == "paid"
    assert catalog.get("claude")["cost"] == "paid"
    assert catalog.get("openai")["cost"] == "paid"
    assert catalog.get("groq")["cost"] == "freemium"
    assert catalog.get("openrouter")["cost"] == "freemium"


def test_free_only_filter_excludes_every_paid():
    from app.providers import catalog

    shown = {pid for pid, e in catalog.CATALOG.items()
             if e["cost"] in ("free", "freemium")}
    paid = {pid for pid, e in catalog.CATALOG.items() if e["cost"] == "paid"}
    assert shown.isdisjoint(paid)
    assert {"antigravity", "opencode", "kilo"} <= shown
    assert "codex" not in shown


# -------------------------------------------------------------------- logos
def test_every_catalog_provider_has_a_logo_asset():
    from app.providers import catalog

    for pid, entry in catalog.CATALOG.items():
        logo = entry["logo"]
        if pid == "mock":
            assert logo == ""  # built-in fallback carries no brand logo
            continue
        assert logo, pid
        path = LOGOS / logo
        assert path.is_file(), f"{pid}: missing logo {logo}"
        text = path.read_text(encoding="utf-8")
        assert text.lstrip().startswith("<svg"), pid
        assert "</svg>" in text, pid
    assert (LOGOS / "MANIFEST.md").is_file()


# ------------------------------------------------------------- fallback chain
def test_default_chain_order():
    from app.providers import catalog, registry

    chain = registry.DEFAULT_PRIORITY
    assert chain == catalog.DEFAULT_CHAIN
    assert chain[:4] == ["cli:antigravity", "cli:codex", "cli:kilo",
                         "cli:opencode"]
    assert chain[-2:] == ["ollama", "mock"]
    for pid in ("claude", "gemini", "copilot", "qwen", "amazonq", "goose",
                "kiro", "aider", "continue"):
        assert f"cli:{pid}" in chain, pid
    for pid in ("openrouter", "groq", "cerebras", "github", "huggingface",
                "nvidia", "cloudflare", "mistral", "sambanova", "cohere"):
        assert pid in chain, pid


def _write_fake_cli(bindir: Path, binary: str, body: str,
                    win_body: str | None = None) -> None:
    """Write a fake CLI in a platform-correct way.

    POSIX: an extensionless #!/bin/sh script (unchanged, original form).
    Windows: an extensionless sh script can never be found by
    shutil.which (PATHEXT has no empty extension) nor executed — that
    Unix-only assumption is why these tests failed on Windows with
    WinError 2. So on win32 the fake is a `<binary>.cmd` shim (found via
    PATHEXT, launched by production code through cmd.exe /c) that runs an
    equivalent Python script (`win_body`) with the same behaviour.
    """
    if sys.platform.startswith("win"):
        assert win_body is not None, f"fake {binary} needs a win_body"
        (bindir / f"{binary}.py").write_text(win_body)
        (bindir / f"{binary}.cmd").write_text(
            f'@echo off\r\npython "%~dp0{binary}.py" %*\r\n')
        return
    script = bindir / binary
    script.write_text("#!/bin/sh\n" + body)
    script.chmod(script.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP
                 | stat.S_IXOTH)


@pytest.fixture()
def clean_env(tmp_path, monkeypatch):
    """PATH with ONLY a tmp bin dir, HOME in tmp, no env provider override."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.setenv("HOME", str(home))
    # expanduser() reads USERPROFILE (not HOME) on Windows — set both so
    # the fake HOME works on every platform.
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("OPENEXPLEE_PROVIDER", raising=False)
    from app.providers import registry

    registry.clear_cache()
    yield {"bin": bindir, "home": home}
    registry.clear_cache()


def test_chain_skips_everything_unconnected_to_mock(clean_env):
    from app.providers import registry

    provider = registry._resolve()
    assert provider.name.startswith("mock")


def test_chain_skips_installed_but_logged_out_cli(clean_env):
    _write_fake_cli(clean_env["bin"], "codex",
                    'if [ "$1" = "--version" ]; then echo "codex 1.0-fake"; exit 0; fi\n'
                    'echo "should not be used"\n',
                    win_body="import sys\n"
                             "if len(sys.argv) > 1 and sys.argv[1] == '--version':\n"
                             "    print('codex 1.0-fake')\n"
                             "else:\n"
                             "    print('should not be used')\n")
    from app.providers import registry

    assert registry.cli_usable("codex") is False  # no ~/.codex/auth.json
    provider = registry._resolve()
    assert provider.name.startswith("mock")


def test_chain_uses_connected_cli_and_skips_missing_first_link(clean_env):
    _write_fake_cli(clean_env["bin"], "codex",
                    'if [ "$1" = "--version" ]; then echo "codex 1.0-fake"; exit 0; fi\n'
                    'echo "fake-codex-answer"\n',
                    win_body="import sys\n"
                             "if len(sys.argv) > 1 and sys.argv[1] == '--version':\n"
                             "    print('codex 1.0-fake')\n"
                             "else:\n"
                             "    print('fake-codex-answer')\n")
    codex_dir = clean_env["home"] / ".codex"
    codex_dir.mkdir()
    (codex_dir / "auth.json").write_text('{"tokens": {"id_token": "x"}}')
    from app.providers import registry

    # antigravity (chain link #1) is not installed -> skipped; codex serves.
    assert registry.cli_usable("codex") is True
    provider = registry._resolve()
    assert provider.name == "cli (codex)"


@pytest.fixture()
def preserve_engine_settings():
    """Snapshot the 'engine' settings row and restore it afterwards.

    The connect flow legitimately persists engine prefs (auto-selected
    models). Leaving a non-empty engine row behind breaks an older
    diagnostics test whose cleanup assumes the row may be absent, so
    tests that write engine prefs restore the exact prior state."""
    from app.db import get_conn

    with get_conn() as conn:
        row = conn.execute(
            "SELECT value FROM app_settings WHERE key = 'engine'").fetchone()
    saved = row["value"] if row else None
    yield
    with get_conn() as conn:
        if saved is None:
            conn.execute("DELETE FROM app_settings WHERE key = 'engine'")
        else:
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES ('engine', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (saved,))


# ------------------------------------------------------- connect API + flow
def test_connect_providers_endpoint_shape(auth_client):
    client, headers, _ = auth_client
    resp = client.get("/api/connect/providers", headers=headers)
    assert resp.status_code == 200
    providers = {p["id"]: p for p in resp.json()["providers"]}
    for pid in ("antigravity", "codex", "kilo", "opencode", "groq",
                "ollama", "mock"):
        assert pid in providers, pid
        p = providers[pid]
        assert p["instructions"]["summary"], pid
        assert "status" in p and "connected" in p, pid
        assert p["cost"] in ("free", "freemium", "paid"), pid
    assert providers["codex"]["cost"] == "paid"
    chain = client.get("/api/connect/chain", headers=headers)
    assert chain.status_code == 200
    entries = [link["entry"] for link in chain.json()["chain"]]
    assert entries[:4] == ["cli:antigravity", "cli:codex", "cli:kilo",
                           "cli:opencode"]


def test_connect_not_installed_cli_is_honest(auth_client, clean_env):
    client, headers, _ = auth_client
    resp = client.post("/api/connect/providers/kiro/connect", headers=headers)
    assert resp.status_code == 400
    assert "not installed" in resp.json()["detail"]


def test_fake_kilo_connect_flow_flips_connected_and_autoselects(
        auth_client, tmp_path, monkeypatch, preserve_engine_settings):
    """Full flow: fake `kilo` whose `auth login` writes the real auth file
    the detector reads. Connect launches it detached; status flips to
    Connected and the best free model is auto-selected."""
    client, headers, _ = auth_client
    bindir = tmp_path / "bin"
    bindir.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    _write_fake_cli(bindir, "kilo", """\
if [ "$1" = "--version" ]; then echo "kilo 7.0-fake"; exit 0; fi
if [ "$1" = "auth" ]; then
  mkdir -p "$HOME/.local/share/kilo"
  printf '{"kilo": {"type": "api", "key": "fake"}}' > "$HOME/.local/share/kilo/auth.json"
  exit 0
fi
echo "fake-kilo-run: $*"
""", win_body="""\
import os, sys
from pathlib import Path
args = sys.argv[1:]
if args and args[0] == "--version":
    print("kilo 7.0-fake"); sys.exit(0)
if args and args[0] == "auth":
    home = Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or Path.home())
    d = home / ".local" / "share" / "kilo"
    d.mkdir(parents=True, exist_ok=True)
    (d / "auth.json").write_text('{"kilo": {"type": "api", "key": "fake"}}')
    sys.exit(0)
print("fake-kilo-run: " + " ".join(args))
""")
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep
                       + os.environ.get("PATH", ""))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))  # expanduser on Windows
    from app.providers import registry

    registry.clear_cache()
    before = client.get("/api/connect/providers/kilo/status",
                        headers=headers).json()["provider"]
    assert before["status"] in ("not_connected", "not_installed") or \
        before["connected"] is False

    resp = client.post("/api/connect/providers/kilo/connect",
                       headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["launched"] is True

    deadline = time.time() + 10
    provider = None
    while time.time() < deadline:
        provider = client.get("/api/connect/providers/kilo/status",
                              headers=headers).json()["provider"]
        if provider["connected"]:
            break
        time.sleep(0.3)
    assert provider is not None and provider["connected"] is True, provider
    assert provider["status"] == "connected"
    # Best free model auto-selected on connect.
    assert provider["active_model"] == "kilo/kilo-auto/free"
    prefs = registry.get_engine_prefs()
    assert prefs["models"].get("kilo") == "kilo/kilo-auto/free"
    registry.clear_cache()


def test_api_key_connect_requires_test_before_connected(
        auth_client, preserve_engine_settings):
    """A saved key alone is 'key_saved', never Connected; a recorded
    successful test flips it, and the best free model is auto-selected."""
    client, headers, _ = auth_client
    resp = client.put("/api/settings/provider-keys", headers=headers,
                      json={"keys": {"groq": {"api_key": "gsk-fake-test-key"}}})
    assert resp.status_code == 200
    providers = {p["id"]: p for p in
                 client.get("/api/connect/providers",
                            headers=headers).json()["providers"]}
    assert providers["groq"]["status"] == "key_saved"
    assert providers["groq"]["connected"] is False
    assert providers["groq"]["key_masked"].endswith("t-key") is False  # masked
    assert "fake" not in providers["groq"]["key_masked"]

    from app.providers import registry

    registry.record_provider_test("groq", True, "Test call answered")
    providers = {p["id"]: p for p in
                 client.get("/api/connect/providers",
                            headers=headers).json()["providers"]}
    assert providers["groq"]["connected"] is True
    assert providers["groq"]["active_model"] == "llama-3.3-70b-versatile"


def test_engine_get_endpoint_and_model_setting(
        auth_client, preserve_engine_settings):
    client, headers, _ = auth_client
    resp = client.get("/api/settings/engine", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["priority"][:4] == [
        "cli:antigravity", "cli:codex", "cli:kilo", "cli:opencode"]
    resp = client.post("/api/connect/providers/groq/model",
                       headers=headers, json={"model": "llama-3.1-8b-instant"})
    assert resp.status_code == 200
    assert resp.json()["provider"]["active_model"] == "llama-3.1-8b-instant"
    # restore the auto-selected default for other tests
    client.post("/api/connect/providers/groq/model", headers=headers,
                json={"model": "llama-3.3-70b-versatile"})


# ------------------------------------------------------------- frontend
def test_connect_page_markup_hooks_served(client):
    app_js = client.get("/app.js")
    assert app_js.status_code == 200
    js = app_js.text
    for hook in ("prov-grid", "data-connect", "data-instructions",
                 "Setup Instructions", "Free Only", "grid grid-3",
                 "/api/connect/providers", "data-logo", "Fallback chain",
                 "I’ve finished"):
        assert hook in js, hook
    css = client.get("/styles.css").text
    assert ".prov-card" in css and ".prov-logo" in css
    assert "#app[hidden]" in css  # the auth-gate scroll-leak fix


def test_setup_scripts_install_the_toolchain():
    bat = (REPO / "setup.bat").read_bytes()
    assert b"\r\n" in bat  # CRLF line endings preserved
    text = bat.decode("utf-8", errors="ignore")
    for needle in ("@anthropic-ai/claude-code", "@openai/codex",
                   "opencode-ai", "@google/gemini-cli", "@kilocode/cli",
                   "@qwen-code/qwen-code", "@github/copilot",
                   "OpenJS.NodeJS.LTS", "Git.Git", "aider-chat",
                   "antigravity.google", "download_cli.ps1"):
        assert needle in text, needle
    sh = (REPO / "setup.sh").read_text(encoding="utf-8", errors="ignore")
    for needle in ("@kilocode/cli", "@anthropic-ai/claude-code"):
        assert needle in sh, needle


# ------------------------------------------------- Lane A audit-fix coverage
def test_provider_labels_are_not_duplicates():
    from app.providers import catalog, cli_bridge

    assert cli_bridge.CLI_META["codex"]["label"] == "Codex CLI"
    assert cli_bridge.CLI_META["copilot"]["label"] == "GitHub Copilot CLI"
    assert catalog.get("codex")["label"] == "Codex CLI"
    assert catalog.get("copilot")["label"] == "GitHub Copilot CLI"


def test_install_specs_cover_every_cli():
    from app.providers import catalog

    for pid in catalog.CLI_IDS:
        spec = catalog.install_spec(pid)
        assert spec.get("kind") in ("npm", "script", "venv", "manual"), pid
        if spec["kind"] == "npm":
            assert spec["package"], pid
        if spec["kind"] == "manual":
            assert spec["manual_url"], pid
    # Aider installs into the isolated venv, never the app venv.
    assert catalog.install_spec("aider")["kind"] == "venv"


def test_install_endpoint_kiro_is_manual_task(auth_client):
    client, headers, _ = auth_client
    resp = client.post("/api/connect/providers/kiro/install",
                       headers=headers)
    assert resp.status_code == 200, resp.text
    task_id = resp.json()["task_id"]
    assert resp.json()["install"]["manual_url"] == "https://kiro.dev"
    task = None
    deadline = time.time() + 10
    while time.time() < deadline:
        # GET /api/tasks/{id} returns the task row directly (+ logs).
        task = client.get(f"/api/tasks/{task_id}",
                          headers=headers).json()
        if task and task["status"] in ("done", "failed"):
            break
        time.sleep(0.2)
    assert task is not None and task["status"] == "failed"
    assert "kiro.dev" in (task.get("error") or "")


def test_configure_goose_writes_real_config_without_key(
        auth_client, tmp_path, monkeypatch):
    client, headers, _ = auth_client
    home = tmp_path / "home"
    home.mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    _write_fake_cli(bindir, "goose",
                    'if [ "$1" = "--version" ]; then echo "goose 7.7.7-fake"; exit 0; fi\n'
                    'echo "fake-goose"\n',
                    win_body="import sys\n"
                             "print('goose 7.7.7-fake' if sys.argv[1:] == ['--version'] else 'fake-goose')\n")
    monkeypatch.setenv("PATH", str(bindir) + os.pathsep
                       + os.environ.get("PATH", ""))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    resp = client.post("/api/connect/providers/goose/configure",
                       headers=headers,
                       json={"mode": "api_key", "provider": "groq",
                             "key": "gsk-configure-secret",
                             "model": "llama-3.3-70b-versatile"})
    assert resp.status_code == 200, resp.text
    cfg = Path(resp.json()["config_path"])
    assert cfg.is_file()
    text = cfg.read_text(encoding="utf-8")
    assert "GOOSE_PROVIDER" in text and "llama-3.3-70b-versatile" in text
    # The BYOK key is NEVER in the tool's config file — encrypted store only.
    assert "gsk-configure-secret" not in text
    from app.api.settings_api import _get_setting

    raw = _get_setting("provider_keys", {}) or {}
    assert raw["groq"]["api_key"] != "gsk-configure-secret"
    assert "gsk-configure-secret" not in str(raw)
    # Config file present = goose's real login signal flips connected.
    provider = client.get("/api/connect/providers/goose/status",
                          headers=headers).json()["provider"]
    assert provider["status"] == "connected"


def test_configure_rejects_non_terminal_cli(auth_client):
    client, headers, _ = auth_client
    resp = client.post("/api/connect/providers/kilo/configure",
                       headers=headers,
                       json={"mode": "ollama", "model": "x"})
    assert resp.status_code == 400

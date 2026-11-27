"""Free-provider coverage: new CLI bridges + OpenAI-compatible presets.

CLI tests use fake binaries (executable shell scripts in a tmp dir placed
first on PATH) — no real CLI and no network is involved. App imports are
deferred into the tests, matching the rest of the suite.
"""
from __future__ import annotations

import json
import os
import stat

import pytest

NEW_PRESETS = ["cerebras", "github", "huggingface", "nvidia", "cloudflare",
               "mistral", "sambanova", "cohere"]


def _write_fake_cli(tmp_path, binary: str, body: str) -> None:
    script = tmp_path / binary
    script.write_text("#!/bin/sh\n" + body)
    script.chmod(script.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP
                 | stat.S_IXOTH)


@pytest.fixture()
def fake_clis(tmp_path, monkeypatch):
    """Fake qwen / kiro-cli / goose / copilot binaries, first on PATH."""
    _write_fake_cli(tmp_path, "qwen", """\
if [ "$1" = "--version" ]; then echo "qwen-code 9.9.9-fake"; exit 0; fi
echo "fake-qwen-output: $*"
""")
    _write_fake_cli(tmp_path, "kiro-cli", """\
if [ "$1" = "--version" ]; then echo "kiro-cli 8.8.8-fake"; exit 0; fi
echo '{"ok": true, "via": "kiro-fake"}'
""")
    _write_fake_cli(tmp_path, "goose", """\
if [ "$1" = "--version" ]; then echo "goose 7.7.7-fake"; exit 0; fi
echo "fake-goose-output: $*"
""")
    _write_fake_cli(tmp_path, "copilot", """\
if [ "$1" = "--version" ]; then echo "copilot 6.6.6-fake"; exit 0; fi
echo "fake-copilot-output: $*"
""")
    monkeypatch.setenv(
        "PATH", str(tmp_path) + os.pathsep + os.environ.get("PATH", ""))
    return tmp_path


# --------------------------------------------------------------------- CLIs
def test_status_detects_new_clis_with_versions(fake_clis):
    from app.providers import cli_bridge

    entries = cli_bridge.status()
    by_name = {e["name"]: e for e in entries}
    expected_versions = {
        "qwen": "9.9.9-fake",
        "kiro": "8.8.8-fake",
        "goose": "7.7.7-fake",
        "copilot": "6.6.6-fake",
    }
    for name, version_bit in expected_versions.items():
        entry = by_name[name]
        assert entry["installed"] is True, name
        assert version_bit in entry["version"], (name, entry["version"])
        assert entry["label"], name
        assert entry["free_tier"], name
        assert entry["install_hint"], name
    # kiro's binary is kiro-cli, not "kiro"
    assert by_name["kiro"]["path"].endswith("kiro-cli")
    # full order: existing five first, then the new bridges
    assert [e["name"] for e in entries] == cli_bridge.CLI_ORDER
    assert cli_bridge.CLI_ORDER == [
        "claude", "codex", "opencode", "kilo", "gemini", "antigravity",
        "goose", "kiro", "copilot", "qwen", "amazonq", "aider", "continue",
    ]


def test_run_prompt_qwen(fake_clis):
    from app.providers import cli_bridge

    out = cli_bridge.run_prompt("hello", cli_name="qwen")
    assert "fake-qwen-output" in out
    assert "hello" in out


def test_cli_bridge_json_mode_kiro(fake_clis):
    from app.providers import cli_bridge

    provider = cli_bridge.CLIBridgeProvider(cli_name="kiro")
    out = provider.chat([{"role": "user", "content": "hi"}], json_mode=True)
    assert json.loads(out) == {"ok": True, "via": "kiro-fake"}


def test_cli_meta_free_tier_honesty():
    from app.providers import cli_bridge

    # Qwen's discontinued OAuth tier must be stated, not hidden.
    assert "discontinued" in cli_bridge.CLI_META["qwen"]["free_tier"]
    assert "Kiro CLI" in cli_bridge.CLI_META["amazonq"]["free_tier"]
    assert "Antigravity" in cli_bridge.CLI_META["gemini"]["free_tier"]
    assert "weekly quota" in cli_bridge.CLI_META["antigravity"]["free_tier"]


# ------------------------------------------------------------------ presets
def test_preset_requires_key():
    from app.providers import registry

    assert registry._build_named("cerebras", {}) is None
    for name in NEW_PRESETS:
        assert registry._build_named(name, {}) is None, name


def test_preset_builds_with_key_base_urls():
    from app.providers import registry

    provider = registry._build_named(
        "cerebras", {"cerebras": {"api_key": "x", "model": "", "base_url": ""}})
    assert provider is not None
    assert provider.base_url == "https://api.cerebras.ai/v1"

    provider = registry._build_named(
        "github", {"github": {"api_key": "x", "model": "", "base_url": ""}})
    assert provider is not None
    assert provider.base_url == "https://models.github.ai/inference"

    provider = registry._build_named(
        "cloudflare",
        {"cloudflare": {"api_key": "x", "model": "", "base_url": ""}})
    assert provider is not None
    assert provider.base_url == (
        "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1")


def test_list_provider_status_includes_new_presets():
    from app.providers import registry

    entries = registry.list_provider_status()
    by_name = {e["name"]: e for e in entries}
    for name in NEW_PRESETS:
        assert name in by_name, name
        assert by_name[name]["free_tier"], name
    assert by_name["cerebras"]["free_tier"]
    assert by_name["github"]["free_tier"]
    assert by_name["openrouter"]["free_models"] == [
        "openai/gpt-oss-20b:free", "meta-llama/llama-3.3-70b-instruct:free"]
    # CLI entries carry the new metadata too
    cli_entries = [e for e in entries if e["kind"] == "cli"]
    assert cli_entries
    assert all("free_tier" in e and "install_hint" in e and "version" in e
               for e in cli_entries)


def test_settings_known_providers():
    from app.api.settings_api import KNOWN_PROVIDERS

    for name in NEW_PRESETS:
        assert name in KNOWN_PROVIDERS, name

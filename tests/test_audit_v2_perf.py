"""Audit-v2 Lane B: provider-status performance.

The user's live Windows test still saw ~20.7s cold load on #/models even
after the P1-7 60s TTL cache, because the FIRST load paid every
--version subprocess probe (node .cmd shims) plus local-server HTTP
timeouts. The fix splits fast detection from version probing:

- plain GET /api/connect/providers + /chain answer from shutil.which +
  fresh login file checks + the version CACHE ('' until a probe lands)
  and <=300ms local-server probes — no --version subprocess, ever;
- the full probe runs ONCE in a background pre-warm at startup
  (registry.prewarm_provider_status, spawned by app.main) and fills the
  caches, versions included;
- the Doctor's providers check reuses the cached/fast snapshot.

These tests pin all three behaviours with fake CLIs whose --version
would take 5s each if anything dared to run it synchronously.
"""
from __future__ import annotations

import os
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest


def _write_fake_cli(bindir: Path, binary: str, body: str,
                    win_body: str | None = None) -> None:
    """Platform-correct fake CLI (same pattern as test_connect.py):
    POSIX shell script; on win32 a .cmd shim running a Python twin."""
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


# A --version that takes 5s: any synchronous probe of it blows the
# timing bound AND is visible to the subprocess counter below.
_SLOW_SH = (
    'if [ "$1" = "--version" ]; then sleep 5; echo "{name} 3.2.1-fake"; exit 0; fi\n'
    'echo "fake-{name}-output"\n'
)
_SLOW_PY = (
    "import sys, time\n"
    "if sys.argv[1:] and sys.argv[1] == '--version':\n"
    "    time.sleep(5)\n"
    "    print('{name} 3.2.1-fake')\n"
    "else:\n"
    "    print('fake-{name}-output')\n"
)
_FAST_SH = (
    'if [ "$1" = "--version" ]; then echo "{name} 3.2.1-fake"; exit 0; fi\n'
    'echo "fake-{name}-output"\n'
)
_FAST_PY = (
    "import sys\n"
    "if sys.argv[1:] and sys.argv[1] == '--version':\n"
    "    print('{name} 3.2.1-fake')\n"
    "else:\n"
    "    print('fake-{name}-output')\n"
)


@pytest.fixture()
def fake_env(tmp_path, monkeypatch):
    """PATH with ONLY a tmp bin dir, HOME in tmp, all provider caches
    cleared — the cold-cache state of a fresh Windows boot."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("PATH", str(bindir))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))  # expanduser on win32
    monkeypatch.delenv("OPENEXPLEE_PROVIDER", raising=False)
    from app.providers import registry

    registry.clear_cache()
    yield {"bin": bindir, "home": home}
    registry.clear_cache()


def _install_fakes(bindir: Path, names, slow: bool) -> None:
    sh, py = (_SLOW_SH, _SLOW_PY) if slow else (_FAST_SH, _FAST_PY)
    for name in names:
        _write_fake_cli(bindir, name, sh.format(name=name),
                        win_body=py.format(name=name))


@pytest.fixture()
def version_probe_counter(monkeypatch):
    """Count (and still execute) every subprocess.run whose argv carries
    --version, patched at the cli_bridge module's subprocess reference."""
    from app.providers import cli_bridge

    real_run = subprocess.run
    calls = {"version": 0}

    def counting_run(*args, **kwargs):
        argv = args[0] if args else kwargs.get("args") or []
        if "--version" in [str(a) for a in argv]:
            calls["version"] += 1
        return real_run(*args, **kwargs)

    monkeypatch.setattr(cli_bridge.subprocess, "run", counting_run)
    return calls


# ------------------------------------------------------------- fast GET path
def test_providers_get_is_fast_and_spawns_no_version_probes(
        auth_client, fake_env, version_probe_counter):
    """Plain GET providers + chain: <2s with cold caches and 5s-slow
    fake --version binaries on PATH, and ZERO version probes spawned."""
    client, headers, _ = auth_client
    _install_fakes(fake_env["bin"], ["qwen", "copilot", "codex"], slow=True)
    from app.providers import registry

    registry.clear_cache()  # cold, like a fresh boot before pre-warm

    start = time.monotonic()
    resp = client.get("/api/connect/providers", headers=headers)
    elapsed = time.monotonic() - start
    assert resp.status_code == 200, resp.text
    assert elapsed < 2.0, f"providers GET took {elapsed:.2f}s"
    assert version_probe_counter["version"] == 0

    providers = {p["id"]: p for p in resp.json()["providers"]}
    for pid in ("qwen", "copilot", "codex"):
        assert providers[pid]["status"] != "not_installed", pid
        # Version legitimately empty until the background probe lands.
        assert providers[pid].get("version", "") in ("", None), pid

    start = time.monotonic()
    resp = client.get("/api/connect/chain", headers=headers)
    elapsed = time.monotonic() - start
    assert resp.status_code == 200, resp.text
    assert elapsed < 2.0, f"chain GET took {elapsed:.2f}s"
    assert version_probe_counter["version"] == 0


def test_status_fast_never_probes_but_reports_install_and_login(
        fake_env, version_probe_counter):
    """cli_bridge.status_fast(): which-only detection + fresh login
    state, no subprocess — the primitive the GET path is built on."""
    _install_fakes(fake_env["bin"], ["qwen"], slow=True)
    # Give qwen a real login signal: its OAuth creds file.
    qwen_dir = fake_env["home"] / ".qwen"
    qwen_dir.mkdir()
    (qwen_dir / "oauth_creds.json").write_text("{}")
    from app.providers import cli_bridge

    start = time.monotonic()
    entries = {e["name"]: e for e in cli_bridge.status_fast()}
    elapsed = time.monotonic() - start
    assert elapsed < 2.0
    assert version_probe_counter["version"] == 0
    qwen = entries["qwen"]
    assert qwen["installed"] is True
    assert qwen["connected"] is True  # login read fresh, not cached
    assert qwen["version"] == ""      # no probe has run yet
    assert entries["codex"]["installed"] is False


# ------------------------------------------------------------------ pre-warm
def test_prewarm_populates_caches_with_versions(fake_env):
    """registry.prewarm_provider_status() (the startup thread's work)
    fills the version cache: afterwards the fast path serves the real
    version string without probing."""
    _install_fakes(fake_env["bin"], ["qwen", "copilot"], slow=False)
    from app.providers import cli_bridge, registry

    registry.clear_cache()
    assert cli_bridge._cached_version("qwen") == ""

    summary = registry.prewarm_provider_status()
    assert "qwen" in summary["clis_installed"]
    assert summary["providers"] >= 28

    assert "3.2.1-fake" in cli_bridge._cached_version("qwen")
    entries = {e["name"]: e for e in cli_bridge.status_fast()}
    assert "3.2.1-fake" in entries["qwen"]["version"]
    assert "3.2.1-fake" in entries["copilot"]["version"]


def test_main_prewarm_thread_populates_cache(fake_env):
    """app.main.start_provider_prewarm() — the exact helper _startup
    spawns — runs the snapshot on a daemon thread and warms the cache."""
    _install_fakes(fake_env["bin"], ["qwen"], slow=False)
    from app import main as app_main
    from app.providers import cli_bridge, registry

    registry.clear_cache()
    thread = app_main.start_provider_prewarm()
    assert thread.daemon is True
    thread.join(timeout=30)
    assert not thread.is_alive()
    assert "3.2.1-fake" in cli_bridge._cached_version("qwen")


# --------------------------------------------------------------- diagnostics
def test_diagnostics_providers_check_spawns_no_version_probes(
        fake_env, version_probe_counter):
    """The Doctor's providers check must reuse the cached/fast snapshot:
    no fresh --version subprocess probes, even with slow fakes on PATH."""
    _install_fakes(fake_env["bin"], ["qwen", "copilot"], slow=True)
    from app.diagnostics import checks as doctor_checks
    from app.providers import registry

    registry.clear_cache()
    start = time.monotonic()
    check = doctor_checks.check_providers()
    elapsed = time.monotonic() - start
    assert elapsed < 2.0, f"providers check took {elapsed:.2f}s"
    assert version_probe_counter["version"] == 0
    assert check["id"] == "providers"
    installed = {c["name"] for c in check["detail"]["cli"]
                 if c.get("installed")}
    assert {"qwen", "copilot"} <= installed

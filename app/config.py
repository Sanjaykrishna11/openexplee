"""Application settings, driven by environment variables.

Env vars:
- OPENEXPLEE_DATA_DIR  (default ./data)
- OPENEXPLEE_SECRET_KEY (if unset, generated once and persisted in the data dir)
- OPENEXPLEE_HOST      (default 127.0.0.1)
- OPENEXPLEE_PORT      (default 8000)
- OPENEXPLEE_PROVIDER  (optional provider override, see app.providers.registry)
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv is a declared dependency; stay bootable
    load_dotenv = None  # without it rather than crash at import time.

if load_dotenv is not None:
    # Load the repo-root .env (the one next to run.py, copied from
    # .env.example by the setup scripts) BEFORE Settings reads the
    # environment. override=False: real environment variables always win.
    load_dotenv(Path(__file__).resolve().parent.parent / ".env",
                override=False)


class Settings:
    def __init__(self) -> None:
        data_dir_env = os.environ.get("OPENEXPLEE_DATA_DIR", "").strip()
        if data_dir_env:
            self.data_dir = Path(data_dir_env).expanduser()
        else:
            self.data_dir = Path.cwd() / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.db_path = self.data_dir / "openexplee.db"
        self.host = os.environ.get("OPENEXPLEE_HOST", "127.0.0.1").strip() or "127.0.0.1"
        try:
            self.port = int(os.environ.get("OPENEXPLEE_PORT", "8000"))
        except ValueError:
            self.port = 8000

        self.secret_key = self._load_or_create_secret_key()

    def _load_or_create_secret_key(self) -> str:
        env_key = os.environ.get("OPENEXPLEE_SECRET_KEY", "").strip()
        if env_key:
            return env_key
        key_file = self.data_dir / ".secret_key"
        if key_file.exists():
            existing = key_file.read_text(encoding="utf-8").strip()
            if existing:
                return existing
        generated = secrets.token_urlsafe(48)
        try:
            key_file.write_text(generated, encoding="utf-8")
            try:
                key_file.chmod(0o600)
            except OSError:
                pass
        except OSError:
            # Data dir not writable; fall back to an ephemeral key for this run.
            pass
        return generated


settings = Settings()

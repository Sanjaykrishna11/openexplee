"""Shared types + provider-key resolution for the search stack."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str = ""
    source_provider: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# provider name -> (settings key inside 'provider_keys', env var)
PROVIDER_KEY_NAMES: dict[str, tuple[str, str]] = {
    "tavily": ("tavily", "TAVILY_API_KEY"),
    "linkup": ("linkup", "LINKUP_API_KEY"),
    "exa": ("exa", "EXA_API_KEY"),
    "langsearch": ("langsearch", "LANGSEARCH_API_KEY"),
    "serper": ("serper", "SERPER_API_KEY"),
}


def get_provider_key(provider: str) -> str:
    """Key lookup order: env var, then app_settings 'provider_keys' (values
    stored encrypted via app.security; plain values are tolerated)."""
    spec = PROVIDER_KEY_NAMES.get(provider)
    if spec is None:
        return ""
    settings_key, env_var = spec
    env_val = os.environ.get(env_var, "").strip()
    if env_val:
        return env_val
    try:
        from app.db import get_conn
        with get_conn() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = 'provider_keys'"
            ).fetchone()
        if row and row["value"]:
            data = json.loads(row["value"])
            raw = ""
            if isinstance(data, dict):
                entry = data.get(settings_key) or data.get(env_var) or ""
                raw = entry if isinstance(entry, str) else ""
            if raw:
                try:
                    from app.security import decrypt_secret
                    dec = decrypt_secret(raw)
                    return dec if dec else raw
                except Exception:  # noqa: BLE001
                    return raw
    except Exception:  # noqa: BLE001 - DB may not be initialised in unit contexts
        pass
    return ""

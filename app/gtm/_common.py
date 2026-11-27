"""Small shared helpers for the GTM modules (Lane 4 internal)."""
from __future__ import annotations

import json
from datetime import datetime, timezone


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def provider():
    try:
        from app.providers.registry import get_provider
        return get_provider()
    except Exception:  # noqa: BLE001 - Lane 1 registry may not exist yet
        from app.providers.mock import MockProvider
        return MockProvider()


def parse_json(raw: str):
    from app.crawl.extract import parse_json_defensive
    return parse_json_defensive(raw)


def rowdict(row) -> dict | None:
    return dict(row) if row is not None else None


def jload(value, default=None):
    if value is None or value == "":
        return default
    if isinstance(value, (list, dict)):
        return value
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return default


def jdump(value) -> str:
    return json.dumps(value, default=str)

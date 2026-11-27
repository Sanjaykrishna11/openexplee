"""Search router: priority order, per-provider monthly usage caps (from the
stack map), 24h result cache, and a mock provider for tests.

Priority: [tavily, linkup, exa, langsearch, serper, searxng, duckduckgo] —
first non-empty result wins. Soft monthly caps: tavily 1000, linkup 4000,
exa 2500, serper 2500, langsearch 100000 (searxng/duckduckgo uncapped).
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone

from . import providers as prov
from .base import SearchResult

CAPS: dict[str, int | None] = {
    "tavily": 1000,
    "linkup": 4000,
    "exa": 2500,
    "langsearch": 100000,
    "serper": 2500,
    "searxng": None,
    "duckduckgo": None,
    "mock": None,
}
CACHE_TTL_HOURS = 24


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _month() -> str:
    return _now().strftime("%Y-%m")


def mock_enabled() -> bool:
    return os.environ.get("OPENEXPLEE_SEARCH_MOCK", "").strip() == "1"


def _used_this_month(provider: str) -> int:
    try:
        from app.db import get_conn
        with get_conn() as conn:
            row = conn.execute(
                "SELECT count FROM search_usage WHERE provider = ? AND month = ?",
                (provider, _month()),
            ).fetchone()
        return int(row["count"]) if row else 0
    except Exception:  # noqa: BLE001
        return 0


def _bump_usage(provider: str, n: int = 1) -> None:
    try:
        from app.db import get_conn
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO search_usage (provider, month, count) VALUES (?, ?, ?) "
                "ON CONFLICT(provider, month) DO UPDATE SET count = count + excluded.count",
                (provider, _month(), n),
            )
    except Exception:  # noqa: BLE001
        pass


def _cache_get(query_hash: str) -> list[SearchResult] | None:
    try:
        from app.db import get_conn
        with get_conn() as conn:
            row = conn.execute(
                "SELECT results, expires_at FROM search_cache WHERE query_hash = ?",
                (query_hash,),
            ).fetchone()
        if row is None:
            return None
        exp = row["expires_at"]
        if exp:
            try:
                exp_dt = datetime.fromisoformat(exp)
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                if exp_dt < _now():
                    return None
            except ValueError:
                pass
        return [SearchResult(**r) for r in json.loads(row["results"])]
    except Exception:  # noqa: BLE001
        return None


def _cache_put(query_hash: str, query: str, provider: str, results: list[SearchResult]) -> None:
    try:
        from app.db import get_conn
        now = _now()
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO search_cache (query_hash, query, provider, results, created_at, "
                "expires_at) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(query_hash) DO UPDATE SET "
                "query = excluded.query, provider = excluded.provider, "
                "results = excluded.results, created_at = excluded.created_at, "
                "expires_at = excluded.expires_at",
                (query_hash, query, provider,
                 json.dumps([r.to_dict() for r in results]),
                 now.isoformat(), (now + timedelta(hours=CACHE_TTL_HOURS)).isoformat()),
            )
    except Exception:  # noqa: BLE001
        pass


def search(query: str, providers: list[str] | None = None, limit: int = 10,
           use_cache: bool = True) -> list[SearchResult]:
    """Try providers in priority order; first non-empty wins. The mock
    provider is used when OPENEXPLEE_SEARCH_MOCK=1 or explicitly requested."""
    if providers:
        order = [p for p in providers if p in prov.PROVIDERS]
    elif mock_enabled():
        order = ["mock"]
    else:
        order = list(prov.PRIORITY)

    query_hash = hashlib.sha256(f"{query}|{limit}".encode("utf-8")).hexdigest()
    if use_cache and "mock" not in order:
        cached = _cache_get(query_hash)
        if cached is not None:
            return cached[:limit]

    for name in order:
        cap = CAPS.get(name)
        if cap is not None and _used_this_month(name) >= cap:
            prov.LAST_STATUS[name] = f"skipped: monthly soft cap reached ({cap})"
            continue
        fn = prov.PROVIDERS[name]
        try:
            results = fn(query, limit)
        except Exception as exc:  # noqa: BLE001 - a provider must never break the router
            prov.LAST_STATUS[name] = f"error: {exc}"
            results = []
        if results:
            _bump_usage(name, 1)
            if use_cache:
                _cache_put(query_hash, query, name, results)
            return results[:limit]
    return []


def provider_status() -> dict:
    """Per-provider {configured, used_this_month, cap, note}."""
    from .base import get_provider_key
    out: dict[str, dict] = {}
    for name in prov.PRIORITY + ["mock"]:
        if name == "mock":
            configured = mock_enabled()
        elif name == "searxng":
            configured = bool(os.environ.get("SEARXNG_URL", "").strip())
        elif name == "duckduckgo":
            configured = True  # keyless
        else:
            configured = bool(get_provider_key(name))
        out[name] = {
            "configured": configured,
            "used_this_month": _used_this_month(name),
            "cap": CAPS.get(name),
            "note": prov.LAST_STATUS.get(name, ""),
        }
    return out

"""Search provider clients (httpx). Every provider is key-optional: with no
key configured it returns [] and records a note in LAST_STATUS instead of
raising. The `mock` provider returns deterministic fake results for tests.
"""
from __future__ import annotations

import os
import re

import httpx

from .base import SearchResult, get_provider_key

TIMEOUT = 20.0
LAST_STATUS: dict[str, str] = {}


def _note(provider: str, msg: str) -> list:
    LAST_STATUS[provider] = msg
    return []


def _ok(provider: str, results: list[SearchResult]) -> list[SearchResult]:
    LAST_STATUS[provider] = f"ok ({len(results)} results)"
    return results


def search_tavily(query: str, limit: int = 10) -> list[SearchResult]:
    key = get_provider_key("tavily")
    if not key:
        return _note("tavily", "not configured (no TAVILY_API_KEY)")
    try:
        resp = httpx.post("https://api.tavily.com/search",
                          json={"api_key": key, "query": query, "max_results": limit},
                          timeout=TIMEOUT, trust_env=False)
        resp.raise_for_status()
        data = resp.json()
        return _ok("tavily", [SearchResult(r.get("title", ""), r.get("url", ""),
                                           r.get("content", ""), "tavily")
                              for r in data.get("results", [])])
    except Exception as exc:  # noqa: BLE001
        return _note("tavily", f"error: {exc}")


def search_linkup(query: str, limit: int = 10) -> list[SearchResult]:
    key = get_provider_key("linkup")
    if not key:
        return _note("linkup", "not configured (no LINKUP_API_KEY)")
    try:
        resp = httpx.post("https://api.linkup.so/v1/search",
                          headers={"Authorization": f"Bearer {key}"},
                          json={"q": query, "depth": "standard", "outputType": "searchResults"},
                          timeout=TIMEOUT, trust_env=False)
        resp.raise_for_status()
        data = resp.json()
        return _ok("linkup", [SearchResult(r.get("name", ""), r.get("url", ""),
                                           r.get("content", "") or r.get("snippet", ""), "linkup")
                              for r in data.get("results", [])[:limit]])
    except Exception as exc:  # noqa: BLE001
        return _note("linkup", f"error: {exc}")


def search_exa(query: str, limit: int = 10) -> list[SearchResult]:
    key = get_provider_key("exa")
    if not key:
        return _note("exa", "not configured (no EXA_API_KEY)")
    try:
        resp = httpx.post("https://api.exa.ai/search",
                          headers={"x-api-key": key},
                          json={"query": query, "numResults": limit,
                                "contents": {"text": {"maxCharacters": 500}}},
                          timeout=TIMEOUT, trust_env=False)
        resp.raise_for_status()
        data = resp.json()
        return _ok("exa", [SearchResult(r.get("title", ""), r.get("url", ""),
                                        (r.get("text", "") or "")[:500], "exa")
                           for r in data.get("results", [])])
    except Exception as exc:  # noqa: BLE001
        return _note("exa", f"error: {exc}")


def search_langsearch(query: str, limit: int = 10) -> list[SearchResult]:
    key = get_provider_key("langsearch")
    if not key:
        return _note("langsearch", "not configured (no LANGSEARCH_API_KEY)")
    try:
        resp = httpx.post("https://api.langsearch.com/v1/web-search",
                          headers={"Authorization": f"Bearer {key}"},
                          json={"query": query, "freshness": "noLimit",
                                "summary": True, "count": limit},
                          timeout=TIMEOUT, trust_env=False)
        resp.raise_for_status()
        data = resp.json()
        items = (((data.get("data") or {}).get("webPages") or {}).get("value")) or []
        return _ok("langsearch", [SearchResult(r.get("name", ""), r.get("url", ""),
                                               r.get("summary", "") or r.get("snippet", ""),
                                               "langsearch") for r in items])
    except Exception as exc:  # noqa: BLE001
        return _note("langsearch", f"error: {exc}")


def search_serper(query: str, limit: int = 10) -> list[SearchResult]:
    key = get_provider_key("serper")
    if not key:
        return _note("serper", "not configured (no SERPER_API_KEY)")
    try:
        resp = httpx.post("https://google.serper.dev/search",
                          headers={"X-API-KEY": key},
                          json={"q": query, "num": limit}, timeout=TIMEOUT, trust_env=False)
        resp.raise_for_status()
        data = resp.json()
        return _ok("serper", [SearchResult(r.get("title", ""), r.get("link", ""),
                                           r.get("snippet", ""), "serper")
                              for r in data.get("organic", [])])
    except Exception as exc:  # noqa: BLE001
        return _note("serper", f"error: {exc}")


def search_searxng(query: str, limit: int = 10) -> list[SearchResult]:
    base = os.environ.get("SEARXNG_URL", "").strip().rstrip("/")
    if not base:
        return _note("searxng", "not configured (no SEARXNG_URL)")
    try:
        resp = httpx.get(f"{base}/search", params={"q": query, "format": "json"},
                         timeout=TIMEOUT, trust_env=False)
        resp.raise_for_status()
        data = resp.json()
        return _ok("searxng", [SearchResult(r.get("title", ""), r.get("url", ""),
                                            r.get("content", ""), "searxng")
                               for r in data.get("results", [])[:limit]])
    except Exception as exc:  # noqa: BLE001
        return _note("searxng", f"error: {exc}")


def search_duckduckgo(query: str, limit: int = 10) -> list[SearchResult]:
    """Keyless fallback: ddgs library when importable, else a light scrape of
    html.duckduckgo.com."""
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            rows = list(ddgs.text(query, max_results=limit))
        return _ok("duckduckgo", [SearchResult(r.get("title", ""), r.get("href", ""),
                                               r.get("body", ""), "duckduckgo")
                                  for r in rows])
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001
        LAST_STATUS["duckduckgo"] = f"ddgs error: {exc}; trying html scrape"
    try:
        resp = httpx.get("https://html.duckduckgo.com/html/",
                         params={"q": query},
                         headers={"User-Agent": "OpenExpleeBot/1.0"},
                         timeout=TIMEOUT, follow_redirects=True, trust_env=False)
        resp.raise_for_status()
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(resp.text, "html.parser")
        results: list[SearchResult] = []
        for a in soup.select("a.result__a")[:limit]:
            snippet = ""
            parent = a.find_parent("tr") or a.parent
            if parent is not None:
                sn = parent.select_one(".result__snippet")
                if sn is not None:
                    snippet = sn.get_text(" ", strip=True)
            results.append(SearchResult(a.get_text(" ", strip=True), a.get("href", ""),
                                        snippet, "duckduckgo"))
        return _ok("duckduckgo", results)
    except Exception as exc:  # noqa: BLE001
        return _note("duckduckgo", f"error: {exc}")


def search_mock(query: str, limit: int = 10) -> list[SearchResult]:
    """Deterministic fake results for tests/offline development: three
    fabricated companies derived from the query text."""
    slug_base = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")[:24] or "query"
    words = [w for w in re.split(r"[^A-Za-z0-9]+", query) if w]
    label = " ".join(words[:3]).title() or "Mock"
    companies = [
        (f"{label} Labs", f"{slug_base}-labs.example.com",
         f"{label} Labs builds software for teams searching '{query}'."),
        (f"{label} Works Inc", f"{slug_base}-works.example.com",
         f"{label} Works Inc — services and products related to {query}."),
        (f"{label} Digital", f"{slug_base}-digital.example.com",
         f"{label} Digital helps customers with {query}; contact via website."),
    ]
    results = [SearchResult(name, f"https://{domain}", snippet, "mock")
               for name, domain, snippet in companies]
    return _ok("mock", results[:limit])


PROVIDERS = {
    "tavily": search_tavily,
    "linkup": search_linkup,
    "exa": search_exa,
    "langsearch": search_langsearch,
    "serper": search_serper,
    "searxng": search_searxng,
    "duckduckgo": search_duckduckgo,
    "mock": search_mock,
}

PRIORITY = ["tavily", "linkup", "exa", "langsearch", "serper", "searxng", "duckduckgo"]

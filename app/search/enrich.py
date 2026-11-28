"""Company enrichment: fetch a company's site (SSRF-guarded, single page)
and extract structured data via the LLM provider (ScrapeGraphAI-style
prompt -> JSON), with regex fallbacks like app.crawl.extract.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

import httpx


def _provider():
    try:
        from app.providers.registry import get_provider
        return get_provider()
    except Exception:  # noqa: BLE001
        from app.providers.mock import MockProvider
        return MockProvider()


def enrich_company(name_or_url: str, provider=None) -> dict:
    """Return {name, domain, website, description, industry, size_guess,
    services, emails, phones, socials, founders}. Never raises."""
    from app.crawl.crawler import USER_AGENT, check_url_allowed
    from app.crawl.extract import (extract_page, find_emails, find_phones,
                                   find_socials, parse_json_defensive)

    if provider is None:
        provider = _provider()
    raw = (name_or_url or "").strip()
    url = raw if raw.startswith(("http://", "https://")) else ""
    domain = ""
    if url:
        domain = (urlparse(url).hostname or "").lower()
    elif "." in raw and " " not in raw:
        domain = raw.lower()
        url = f"https://{domain}"

    result = {
        "name": "" if url else raw,
        "domain": domain,
        "website": url,
        "description": "",
        "industry": "",
        "size_guess": "",
        "services": [],
        "emails": [],
        "phones": [],
        "socials": {},
        "founders": [],
    }
    page_text = ""
    if url:
        allowed, _reason = check_url_allowed(url)
        if allowed:
            try:
                resp = httpx.get(url, headers={"User-Agent": USER_AGENT},
                                 timeout=6.0, follow_redirects=True, trust_env=False)
                if resp.status_code < 400 and "text/html" in resp.headers.get("content-type", ""):
                    page = extract_page(resp.text, url)
                    page_text = page["text"]
                    if not result["name"]:
                        result["name"] = page["title"].split("|")[0].strip()
            except Exception:  # noqa: BLE001 - offline/unreachable is a normal outcome
                page_text = ""
        if len(page_text.strip()) < 200:
            # Thin/JS-rendered page: retry through the Jina Reader fallback
            # and use its markdown when it yields more text.
            try:
                from app.crawl.crawler import fetch_url_text
                jina_text = fetch_url_text(url)
                if len(jina_text.strip()) > len(page_text.strip()):
                    page_text = jina_text
            except Exception:  # noqa: BLE001 - fallback must never break enrich
                pass
    if page_text:
        result["emails"] = find_emails(page_text)
        result["phones"] = find_phones(page_text)
        result["socials"] = find_socials(page_text)
        paras = [p.strip() for p in re.split(r"\n+", page_text) if len(p.strip()) >= 40]
        if paras:
            result["description"] = paras[0][:500]

    prompt = (
        "Extract structured company data (company extraction) from the text below. "
        "Return ONLY JSON with keys: description, industry, size_guess, services "
        "(list), emails (list), phones (list), socials (object), founders (list of "
        f"names).\nCompany: {result['name'] or raw}\nWebsite: {url}\n\n"
        + (page_text[:3500] if page_text else "(no page content fetched)")
    )
    try:
        raw_out = provider.chat([{"role": "user", "content": prompt}], json_mode=True)
        data = parse_json_defensive(raw_out)
    except Exception:  # noqa: BLE001
        data = None
    if data:
        for key in ("description", "industry", "size_guess"):
            val = data.get(key)
            if isinstance(val, str) and val.strip():
                result[key] = val.strip()
        for key in ("services", "emails", "phones", "founders"):
            val = data.get(key)
            if isinstance(val, list):
                merged = list(result.get(key) or [])
                for item in val:
                    if isinstance(item, str) and item and item not in merged:
                        merged.append(item)
                result[key] = merged
        socials = data.get("socials")
        if isinstance(socials, dict):
            merged_s = dict(result.get("socials") or {})
            merged_s.update({k: v for k, v in socials.items() if isinstance(v, str)})
            result["socials"] = merged_s
        comp = data.get("company") or data.get("company_name")
        # Only trust a provider-supplied company name when real page content
        # backed the extraction (otherwise e.g. the mock's placeholder wins
        # over the actual search-result title the caller already has).
        if isinstance(comp, str) and comp.strip() and not result["name"] and page_text:
            result["name"] = comp.strip()
    if not result["name"] and raw and not raw.startswith(("http://", "https://")):
        result["name"] = raw
    return result

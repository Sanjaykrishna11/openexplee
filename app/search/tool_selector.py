"""Deterministic lead-hunt engine selector (Lane B, OpenExplee v3).

Pure functions, no I/O, no provider calls. Given a project dict (with an
optional parsed ``research_profile``) and an optional segment dict, pick
3-4 keyless hunt engines with a plain-language reason per pick.

Priority when several signal groups match:
local > ecommerce > enterprise > saas > default.
"""
from __future__ import annotations

import re

_CATALOG = [
    {"id": "jobspy", "label": "Job boards (JobSpy)",
     "blurb": "Companies actively hiring on Indeed/LinkedIn/Glassdoor — a live growth signal."},
    {"id": "maps", "label": "Local maps & directories",
     "blurb": "Local businesses near a target area, with web-discovery fallback."},
    {"id": "osint", "label": "Domain OSINT",
     "blurb": "Published emails, subdomains and names for known domains (crt.sh, theHarvester)."},
    {"id": "web", "label": "Web search",
     "blurb": "General web search across the configured search providers."},
    {"id": "linkedin", "label": "LinkedIn X-Ray",
     "blurb": "Public LinkedIn people/company pages found via search — no login, no scraping."},
    {"id": "community", "label": "Communities (GitHub / Reddit / YouTube)",
     "blurb": "Creators and builders active in public communities."},
]

_SAAS_SIGNALS = ("saas", "software", "app", "platform", "creator", "youtube",
                 "video", "ai", "api", "devtool")
_LOCAL_NOUNS = ("clinic", "gym", "restaurant", "salon", "agency", "local",
                "near", "dentist", "cafe", "bakery", "plumber", "law firm",
                "real estate", "shop", "store near")
_LOCAL_INTENT = ("local business", "local businesses", "nearby", "in my area",
                 "google maps", "foot traffic", "walk-in")
_ENTERPRISE_SIGNALS = ("enterprise", "corporate", "b2b", "decision maker",
                       "decision-maker", "c-suite", "vp ", "head of",
                       "chief", "fortune")
_ECOM_SIGNALS = ("ecommerce", "e-commerce", "shopify", "store", "brand",
                 "d2c", "retail", "woocommerce", "online shop")


def engine_catalog() -> list[dict]:
    """Static catalog of the keyless hunt engines: [{id, label, blurb}]."""
    return [dict(e) for e in _CATALOG]


def _as_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(_as_text(v) for v in value)
    if isinstance(value, dict):
        return " ".join(_as_text(v) for v in value.values())
    return str(value)


def _profile_text(project: dict, segment: dict | None) -> str:
    parts: list[str] = []
    profile = (project or {}).get("research_profile") or {}
    if isinstance(profile, dict):
        for key in ("industry", "icp", "summary"):
            parts.append(_as_text(profile.get(key)))
        parts.append(_as_text(profile.get("services")))
    parts.append(_as_text((project or {}).get("services")))
    parts.append(_as_text((project or {}).get("description")))
    parts.append(_as_text((project or {}).get("target_audience")))
    if segment:
        for key in ("name", "pain", "use_case", "decision_maker",
                    "target_company_size", "target_geo"):
            parts.append(_as_text(segment.get(key)))
        parts.append(_as_text(segment.get("keywords")))
        parts.append(_as_text(segment.get("positive_criteria")))
    return " ".join(parts).lower()


def _first_hit(text: str, signals) -> str | None:
    for sig in signals:
        if sig in text:
            return sig
    return None


def _is_enterprise_size(segment: dict | None, text: str) -> str | None:
    """Return a reason string when the segment targets 200+/enterprise."""
    size = _as_text((segment or {}).get("target_company_size")).lower()
    for src in (size, text):
        if "enterprise" in src:
            return "enterprise"
        m = re.search(r"(\d{3,})\s*\+?\s*(?:employees|staff|people)?", src)
        if m and int(m.group(1)) >= 200:
            return f"company size {m.group(1)}+"
        if re.search(r"\b(200|500|1000)\s*[-–]\s*\d+", src):
            return "large company size range"
    return None


def select_engines(project: dict, segment: dict | None = None) -> list[dict]:
    """Pick 3-4 engines: [{"id", "reason"}]. Deterministic; first matching
    group in priority order (local > ecommerce > enterprise > saas) wins."""
    project = project or {}
    text = _profile_text(project, segment)
    geo = _as_text((segment or {}).get("target_geo")).strip() if segment else ""

    # --- local / SMB -------------------------------------------------------
    local_hit = _first_hit(text, _LOCAL_NOUNS + _LOCAL_INTENT)
    if geo and local_hit:
        return [
            {"id": "maps", "reason": f"Local target: segment geo '{geo}' plus local signal '{local_hit}' — Maps finds nearby businesses first."},
            {"id": "osint", "reason": "OSINT pulls published contact emails for the local businesses found."},
            {"id": "web", "reason": f"Web search fills gaps for '{local_hit}' businesses in {geo} that Maps misses."},
        ]

    # --- e-commerce / D2C --------------------------------------------------
    ecom_hit = _first_hit(text, _ECOM_SIGNALS)
    if ecom_hit:
        return [
            {"id": "community", "reason": f"E-commerce signal '{ecom_hit}' — store owners and brand builders gather in communities."},
            {"id": "maps", "reason": f"Retail signal '{ecom_hit}' — Maps also surfaces physical stores and showrooms."},
            {"id": "osint", "reason": "OSINT finds published contact emails on store domains."},
        ]

    # --- B2B enterprise / high-ticket --------------------------------------
    ent_hit = _first_hit(text, _ENTERPRISE_SIGNALS) or _is_enterprise_size(segment, text)
    if ent_hit:
        return [
            {"id": "linkedin", "reason": f"Enterprise/B2B signal '{ent_hit}' — decision makers are most visible on LinkedIn."},
            {"id": "jobspy", "reason": "Hiring at larger companies is a strong buying signal worth ranking first."},
            {"id": "osint", "reason": "OSINT maps domains, subdomains and published emails for target accounts."},
            {"id": "web", "reason": "Web search broadens account discovery beyond LinkedIn."},
        ]

    # --- SaaS / creator / tech ---------------------------------------------
    saas_hit = _first_hit(text, _SAAS_SIGNALS)
    if saas_hit:
        return [
            {"id": "jobspy", "reason": f"SaaS/tech signal '{saas_hit}' — hiring companies are actively spending and growing."},
            {"id": "community", "reason": f"Signal '{saas_hit}' — builders and creators are findable on GitHub, Reddit and YouTube."},
            {"id": "linkedin", "reason": "LinkedIn X-Ray finds founders and decision makers at those companies."},
            {"id": "osint", "reason": "OSINT extracts published emails and subdomains for discovered companies."},
        ]

    # --- default ------------------------------------------------------------
    return [
        {"id": "web", "reason": "No strong niche signal — start with broad web search."},
        {"id": "osint", "reason": "OSINT enriches any discovered domain with published emails."},
        {"id": "linkedin", "reason": "LinkedIn X-Ray adds named decision makers."},
        {"id": "jobspy", "reason": "Job postings add a hiring/growth signal to rank leads."},
    ]

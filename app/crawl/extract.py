"""HTML extraction (BeautifulSoup) + LLM business-profile extraction.

extract_page(html, url) -> {title, text, meta_description, headings}
extract_business_profile(pages, provider) -> structured profile dict.

The LLM call is defensive: if the provider output is not valid JSON we fall
back to regex-extracted emails/phones and a first-paragraph description, so
the mock provider (and even a broken real one) still yields a usable profile.
"""
from __future__ import annotations

import json
import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
SOCIAL_RE = re.compile(
    r"https?://(?:www\.)?(linkedin\.com|twitter\.com|x\.com|facebook\.com|"
    r"instagram\.com|youtube\.com|github\.com)[^\s\"'<>)]*",
    re.IGNORECASE,
)

_STRIP_TAGS = ["script", "style", "nav", "footer", "header", "noscript",
               "iframe", "svg", "form"]


def extract_page(html: str, url: str) -> dict:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html or "", "html.parser")
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    meta_description = ""
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        meta_description = meta["content"].strip()
    headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"])]
    headings = [h for h in headings if h]
    if not title and headings:
        title = headings[0]
    for tag_name in _STRIP_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()
    text = soup.get_text("\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return {"title": title, "text": text, "meta_description": meta_description,
            "headings": headings}


def find_emails(text: str) -> list[str]:
    out: list[str] = []
    for m in EMAIL_RE.findall(text or ""):
        e = m.strip().lower()
        if e not in out and not e.endswith((".png", ".jpg", ".gif")):
            out.append(e)
    return out


def find_phones(text: str) -> list[str]:
    out: list[str] = []
    for m in PHONE_RE.findall(text or ""):
        p = re.sub(r"\s+", " ", m.strip())
        digits = re.sub(r"\D", "", p)
        if 8 <= len(digits) <= 15 and p not in out:
            out.append(p)
    return out[:10]


def find_socials(text: str) -> dict:
    socials: dict[str, str] = {}
    for match in SOCIAL_RE.finditer(text or ""):
        url = match.group(0).rstrip(".,")
        domain = match.group(1).lower().replace("www.", "")
        key = {"x.com": "twitter"}.get(domain, domain.split(".")[0])
        socials.setdefault(key, url)
    return socials


def parse_json_defensive(raw: str) -> dict | None:
    """Try to pull a JSON object out of provider output; None on failure."""
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except (ValueError, TypeError):
        pass
    start, end = raw.find("{"), raw.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(raw[start:end + 1])
            return data if isinstance(data, dict) else None
        except (ValueError, TypeError):
            return None
    return None


def _regex_profile(pages: list[dict]) -> dict:
    all_text = "\n".join(p.get("text", "") for p in pages)
    first_text = pages[0].get("text", "") if pages else ""
    first_para = ""
    for chunk in re.split(r"\n+", first_text):
        chunk = chunk.strip()
        if len(chunk) >= 40:
            first_para = chunk
            break
    if not first_para:
        first_para = first_text.strip()[:300]
    return {
        "company": (pages[0].get("title", "") if pages else "").split("|")[0].split("—")[0].strip(),
        "description": first_para[:500],
        "services": [],
        "products": [],
        "target_customers": "",
        "location": "",
        "emails": find_emails(all_text),
        "phones": find_phones(all_text),
        "socials": find_socials(all_text),
    }


def extract_business_profile(pages: list[dict], provider) -> dict:
    """Structured business profile from crawled pages via provider json_mode,
    with a regex fallback when the provider output is not valid JSON."""
    fallback = _regex_profile(pages)
    if not pages or provider is None:
        return fallback
    combined = "\n\n".join(
        f"--- {p.get('url', '')} ---\n{(p.get('text', '') or '')[:3000]}" for p in pages[:5]
    )
    prompt = (
        "Extract a business profile from this website content. Return ONLY a JSON "
        "object (profile extraction) with keys: company, description, services "
        "(list), products (list), target_customers, location, emails (list), "
        "phones (list), socials (object of network->url).\n\n" + combined
    )
    try:
        raw = provider.chat([{"role": "user", "content": prompt}], json_mode=True)
    except Exception:  # noqa: BLE001
        return fallback
    data = parse_json_defensive(raw)
    if data is None:
        return fallback
    # If the provider returned a generic echo (e.g. mock without profile keys),
    # merge: prefer real extracted contact data, keep any LLM fields present.
    profile = dict(fallback)
    for key in ("company", "description", "target_customers", "location"):
        val = data.get(key) or data.get("company_name" if key == "company" else key)
        if isinstance(val, str) and val.strip():
            profile[key] = val.strip()
    for key in ("services", "products", "emails", "phones"):
        val = data.get(key)
        if isinstance(val, list) and val:
            merged = list(profile.get(key) or [])
            for item in val:
                if isinstance(item, str) and item not in merged:
                    merged.append(item)
            profile[key] = merged
    socials = data.get("socials")
    if isinstance(socials, dict) and socials:
        merged_socials = dict(profile.get("socials") or {})
        merged_socials.update({k: v for k, v in socials.items() if isinstance(v, str)})
        profile["socials"] = merged_socials
    return profile

"""Keyless parallel lead hunt (Lane B, OpenExplee v3).

run_hunt(segment_id, ...) runs 3-4 keyless engines in parallel
(JobSpy hiring signals, Maps/local, domain OSINT, web search, LinkedIn
X-Ray, community sources), dedupes the candidates, enriches them, finds /
verifies emails, scores them with a BANT/MEDDIC-style rubric (provider
JSON first, deterministic rubric on any failure) and inserts the new
leads. Every engine degrades honestly: unavailable / timeout / error /
empty is recorded per source, and a zero-result hunt says so plainly.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from urllib.parse import quote_plus, urlparse

import httpx

_UA = {"User-Agent": "OpenExpleeBot/1.0"}
SOURCE_TIMEOUT = 20.0
_SKIP_DOMAINS = ("linkedin.com", "facebook.com", "youtube.com", "reddit.com",
                 "github.com", "twitter.com", "x.com", "instagram.com")
_DM_TITLES = ("ceo", "founder", "owner", "director", "head", "vp", "chief",
              "manager", "president", "partner")


class EngineUnavailable(Exception):
    """Raised by an engine when its underlying tool is not available."""


# ------------------------------------------------------------------ helpers
def _domain_of(url: str) -> str:
    if not url:
        return ""
    raw = url.strip()
    host = urlparse(raw if "://" in raw else f"https://{raw}").hostname or ""
    return host.lower().removeprefix("www.")


def _norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def _cand(**kw) -> dict:
    base = {"kind": "company", "name": "", "domain": "", "website": "",
            "email": "", "phone": "", "title": "", "company_name": "",
            "location": "", "linkedin_url": "", "source": "",
            "description": "", "raw": {}}
    base.update(kw)
    return base


def _keywords(segment: dict) -> list[str]:
    kws = [str(k).strip() for k in (segment.get("keywords") or []) if str(k).strip()]
    return kws


def _first_keyword(segment: dict) -> str:
    kws = _keywords(segment)
    if kws:
        return kws[0]
    return (segment.get("pain") or segment.get("name") or "").strip()


def _segment_query(segment: dict) -> str:
    kw = _first_keyword(segment)
    geo = (segment.get("target_geo") or "").strip()
    return f"{kw} {geo}".strip() or (segment.get("name") or "companies")


def _is_skipped_domain(domain: str) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in _SKIP_DOMAINS)


def _provider(prov=None):
    if prov is not None:
        return prov
    try:
        from app.providers.registry import get_provider
        return get_provider()
    except Exception:  # noqa: BLE001
        from app.providers.mock import MockProvider
        return MockProvider()


def _progress(task_id, payload: dict) -> None:
    if task_id is None:
        return
    try:
        from app.agents import tasks as task_store
        task_store.log_task(task_id, "info", "PROGRESS " + json.dumps(payload))
    except Exception:  # noqa: BLE001 - progress logging must never break a hunt
        pass


# ------------------------------------------------------------------- engines
def _engine_jobspy(segment: dict, ctx: dict) -> list[dict]:
    from . import adapters
    status = adapters.jobspy_status()
    if not status.get("available"):
        raise EngineUnavailable(status.get("error") or "JobSpy is not available")
    term = _first_keyword(segment)
    res = adapters.jobspy_search(term, segment.get("target_geo") or "")
    if not res.get("available"):
        raise EngineUnavailable(res.get("error") or "JobSpy search unavailable")
    out: list[dict] = []
    for row in (res.get("results") or [])[: ctx["limit"]]:
        if not isinstance(row, dict):
            continue
        company = str(row.get("company") or "").strip()
        if not company:
            continue
        company_url = str(row.get("company_url") or "")
        job_url = str(row.get("job_url") or row.get("url") or "")
        out.append(_cand(
            kind="company", name=company, company_name=company,
            domain=_domain_of(company_url),
            website=job_url or company_url,
            location=str(row.get("location") or ""),
            source="jobspy",
            description=str(row.get("description") or "")[:500],
            raw={"job": row, "job_title": str(row.get("title") or ""),
                 "hiring_signal": True},
        ))
    return out


def _engine_maps(segment: dict, ctx: dict) -> list[dict]:
    from . import adapters, router
    kw = _first_keyword(segment)
    geo = (segment.get("target_geo") or "").strip()
    gosom_note = "gosom not attempted"
    try:
        g = adapters.gosom_search(kw, geo)
        if g.get("available") and g.get("results"):
            out = []
            for row in g["results"][: ctx["limit"]]:
                if not isinstance(row, dict):
                    continue
                website = str(row.get("website") or row.get("link") or "")
                out.append(_cand(
                    kind="company",
                    name=str(row.get("name") or row.get("title") or ""),
                    company_name=str(row.get("name") or row.get("title") or ""),
                    domain=_domain_of(website), website=website,
                    email=str(row.get("email") or ""), phone=str(row.get("phone") or ""),
                    location=str(row.get("address") or row.get("location") or ""),
                    source="maps", raw={"maps_row": row, "via": "gosom"}))
            if out:
                return out
        gosom_note = ("gosom job created (async, no sync results); "
                      "fell back to web discovery") if g.get("available") \
            else f"gosom unavailable ({g.get('error', 'unknown')}); web discovery used"
    except Exception as exc:  # noqa: BLE001 - gosom is best-effort
        gosom_note = f"gosom failed ({exc}); web discovery used"
    results = router.search(f"{kw} {geo} business".strip(), limit=ctx["limit"])
    out = []
    for res in results:
        domain = _domain_of(res.url)
        if not domain:
            continue
        out.append(_cand(
            kind="company", name=res.title, company_name=res.title,
            domain=domain, website=res.url, location=geo, source="maps",
            description=(res.snippet or "")[:500],
            raw={"search_result": res.to_dict(), "via": "web-fallback",
                 "gosom": gosom_note}))
    return out


def _crtsh_subdomains(domain: str) -> list[str]:
    try:
        resp = httpx.get("https://crt.sh/", params={"q": f"%.{domain}", "output": "json"},
                         headers=_UA, timeout=10.0, trust_env=False)
        if resp.status_code >= 400:
            return []
        subs: set[str] = set()
        for row in resp.json() or []:
            for name in str(row.get("name_value", "")).splitlines():
                name = name.strip().lower().removeprefix("*.")
                if name.endswith(domain):
                    subs.add(name)
        return sorted(subs)
    except Exception:  # noqa: BLE001
        return []


def _engine_osint(segment: dict, ctx: dict) -> list[dict]:
    from . import adapters, router
    from .emailfinder import _site_emails

    seeds: list[str] = []
    for entry in segment.get("example_clients") or []:
        d = _domain_of(str(entry))
        if d and "." in d and d not in seeds:
            seeds.append(d)
    if len(seeds) < 5:
        try:
            for res in router.search(_segment_query(segment), limit=5):
                d = _domain_of(res.url)
                if d and "." in d and not _is_skipped_domain(d) and d not in seeds:
                    seeds.append(d)
                if len(seeds) >= 5:
                    break
        except Exception:  # noqa: BLE001 - seed search is best-effort
            pass
    seeds = seeds[:5]
    harvester_ok = False
    try:
        harvester_ok = bool(adapters.theharvester_status().get("available"))
    except Exception:  # noqa: BLE001
        harvester_ok = False
    out: list[dict] = []
    for domain in seeds:
        emails: list[str] = []
        names: list[str] = []
        try:
            emails = list(_site_emails(domain))
        except Exception:  # noqa: BLE001
            emails = []
        if harvester_ok:
            try:
                hv = adapters.theharvester_run(domain)
                for e in hv.get("emails") or []:
                    if e not in emails:
                        emails.append(e)
                names = list(hv.get("names") or [])
            except Exception:  # noqa: BLE001
                pass
        subs = _crtsh_subdomains(domain)
        name = domain.split(".")[0].replace("-", " ").title()
        out.append(_cand(
            kind="company", name=name, company_name=name, domain=domain,
            website=f"https://{domain}",
            email=emails[0] if emails else "", source="osint",
            raw={"emails": emails, "subdomains_count": len(subs),
                 "subdomains": subs[:50], "names": names,
                 "email_source": "published" if emails else ""}))
    return out


def _engine_web(segment: dict, ctx: dict) -> list[dict]:
    from . import router
    keywords = _keywords(segment) or [segment.get("name", "")]
    geo = (segment.get("target_geo") or "").strip()
    criteria = segment.get("positive_criteria") or []
    queries: list[str] = []
    for kw in keywords[:2]:
        queries.append(f"{kw} companies {geo}".strip())
        for crit in criteria[:1]:
            queries.append(f"{kw} {crit}".strip())
    out: list[dict] = []
    seen: set[str] = set()
    for query in queries:
        if len(out) >= ctx["limit"]:
            break
        for res in router.search(query, limit=ctx["limit"]):
            domain = _domain_of(res.url)
            if not domain or _is_skipped_domain(domain) or domain in seen:
                continue
            seen.add(domain)
            out.append(_cand(
                kind="company", name=res.title, company_name=res.title,
                domain=domain, website=res.url, source="web",
                description=(res.snippet or "")[:500],
                raw={"search_result": res.to_dict(), "query": query}))
    return out[: ctx["limit"]]


def _parse_linkedin_title(title: str) -> tuple[str, str, str]:
    """'Name - Job Title - Company | LinkedIn' -> (name, title, company)."""
    t = re.sub(r"\s*\|\s*LinkedIn\s*$", "", title or "").strip()
    parts = [p.strip() for p in re.split(r"\s+[-–—]\s+", t) if p.strip()]
    name = parts[0] if parts else t
    job = parts[1] if len(parts) > 1 else ""
    company = parts[2] if len(parts) > 2 else ""
    if job and " at " in job and not company:
        job, company = (s.strip() for s in job.split(" at ", 1))
    return name, job, company


def _engine_linkedin(segment: dict, ctx: dict) -> list[dict]:
    from . import router
    kw = " ".join(_keywords(segment)[:2]) or _first_keyword(segment)
    dm = (segment.get("decision_maker") or "").strip()
    out: list[dict] = []
    people_q = f"site:linkedin.com/in {kw} {dm}".strip()
    for res in router.search(people_q, limit=ctx["limit"]):
        if "linkedin.com/in/" not in (res.url or ""):
            continue
        name, job, company = _parse_linkedin_title(res.title)
        if not name:
            continue
        out.append(_cand(
            kind="person", name=name, title=job, company_name=company,
            linkedin_url=res.url, source="linkedin",
            description=(res.snippet or "")[:500],
            raw={"search_result": res.to_dict(), "xray": "people"}))
    for res in router.search(f"site:linkedin.com/company {kw}".strip(),
                             limit=ctx["limit"]):
        if "linkedin.com/company/" not in (res.url or ""):
            continue
        name, _job, _co = _parse_linkedin_title(res.title)
        if not name or name.lower() == "linkedin":
            continue
        out.append(_cand(
            kind="company", name=name, company_name=name,
            linkedin_url=res.url, source="linkedin",
            description=(res.snippet or "")[:500],
            raw={"search_result": res.to_dict(), "xray": "company"}))
    return out[: ctx["limit"]]


def _engine_community(segment: dict, ctx: dict) -> list[dict]:
    kw = _first_keyword(segment)
    if not kw:
        return []
    out: list[dict] = []
    # GitHub user search (keyless; 403/429 degrade silently).
    try:
        resp = httpx.get("https://api.github.com/search/users",
                         params={"q": kw, "per_page": 10},
                         headers={**_UA, "Accept": "application/vnd.github+json"},
                         timeout=10.0, trust_env=False)
        if resp.status_code < 400:
            for item in (resp.json().get("items") or [])[:10]:
                login = str(item.get("login") or "")
                if not login:
                    continue
                out.append(_cand(
                    kind="person", name=login, source="community:github",
                    raw={"github_login": login,
                         "profile_url": item.get("html_url", ""),
                         "account_type": item.get("type", "")}))
    except Exception:  # noqa: BLE001 - best-effort sub-source
        pass
    # Reddit: only posts linking an external domain count as company signals.
    try:
        resp = httpx.get("https://www.reddit.com/search.json",
                         params={"q": kw, "limit": 10},
                         headers=_UA, timeout=10.0, trust_env=False)
        if resp.status_code < 400:
            children = ((resp.json().get("data") or {}).get("children")) or []
            for child in children:
                data = child.get("data") or {}
                dest = data.get("url_overridden_by_dest") or data.get("url") or ""
                domain = _domain_of(dest)
                if not domain or "reddit.com" in domain or _is_skipped_domain(domain):
                    continue
                out.append(_cand(
                    kind="company", name=str(data.get("title") or domain)[:160],
                    company_name=str(data.get("title") or domain)[:160],
                    domain=domain, website=dest, source="community:reddit",
                    raw={"reddit_post": data.get("permalink", ""),
                         "subreddit": data.get("subreddit", "")}))
    except Exception:  # noqa: BLE001 - best-effort sub-source
        pass
    # YouTube: channel names/ids regex-extracted from ytInitialData.
    try:
        resp = httpx.get("https://www.youtube.com/results",
                         params={"search_query": kw}, headers=_UA,
                         timeout=10.0, trust_env=False, follow_redirects=True)
        if resp.status_code < 400:
            seen_channels: set[str] = set()
            for chunk in resp.text.split('"channelRenderer"')[1:11]:
                m_id = re.search(r'"channelId":\s*"(UC[\w-]{10,})"', chunk)
                m_name = re.search(r'"title":\s*\{\s*"runs":\s*\[\s*\{\s*"text":\s*"([^"]+)"', chunk)
                if not m_id or not m_name or m_id.group(1) in seen_channels:
                    continue
                seen_channels.add(m_id.group(1))
                out.append(_cand(
                    kind="person", name=m_name.group(1),
                    source="community:youtube",
                    raw={"channel_url": f"https://www.youtube.com/channel/{m_id.group(1)}",
                         "channel_id": m_id.group(1)}))
    except Exception:  # noqa: BLE001 - best-effort sub-source
        pass
    return out[: ctx["limit"]]


ENGINE_FUNCS = {
    "jobspy": _engine_jobspy,
    "maps": _engine_maps,
    "osint": _engine_osint,
    "web": _engine_web,
    "linkedin": _engine_linkedin,
    "community": _engine_community,
}


# ------------------------------------------------------------------- dedupe
def _cand_key(cand: dict) -> str:
    if cand.get("domain"):
        return "d:" + cand["domain"].lower()
    if cand.get("linkedin_url"):
        return "l:" + cand["linkedin_url"].rstrip("/").lower()
    return "n:" + _norm_name(cand.get("name", ""))


def _dedupe(candidates: list[dict]) -> list[dict]:
    merged: dict[str, dict] = {}
    order: list[str] = []
    for cand in candidates:
        key = _cand_key(cand)
        if not key or key in ("n:", "d:", "l:"):
            continue
        if key not in merged:
            merged[key] = dict(cand)
            merged[key]["_engines"] = [cand.get("_engine", "")]
            order.append(key)
            continue
        base = merged[key]
        for field in ("name", "domain", "website", "email", "phone", "title",
                      "company_name", "location", "linkedin_url", "description"):
            if not base.get(field) and cand.get(field):
                base[field] = cand[field]
        raw = dict(cand.get("raw") or {})
        raw.update(base.get("raw") or {})
        base["raw"] = raw
        eng = cand.get("_engine", "")
        if eng and eng not in base["_engines"]:
            base["_engines"].append(eng)
    return [merged[k] for k in order]


# ------------------------------------------------------------------ scoring
def _clamp25(value) -> int:
    try:
        return max(0, min(25, int(round(float(value)))))
    except (TypeError, ValueError):
        return 0


def _det_rubric(segment: dict, cand: dict) -> tuple[int, str, dict]:
    """Deterministic BANT/MEDDIC-style rubric, 0-25 per quarter."""
    text = " ".join(str(cand.get(k) or "") for k in
                    ("name", "title", "company_name", "location", "description"))
    text += " " + json.dumps(cand.get("raw") or {}, default=str)
    low = text.lower()
    signals: list[str] = []

    # Fit: segment keyword / criteria match.
    terms = [k.lower() for k in _keywords(segment)]
    terms += [str(c).lower() for c in (segment.get("positive_criteria") or [])]
    hits = [t for t in terms if t and t in low]
    fit = min(25, len(hits) * 8) if terms else (12 if cand.get("domain") else 6)
    if hits:
        signals.append(f"matches segment terms ({', '.join(hits[:3])})")

    # Access: reachable decision maker / published or verified email.
    access = 0
    raw = cand.get("raw") or {}
    if cand.get("email"):
        access = 25 if raw.get("email_source") == "published" or \
            raw.get("email_status") == "verified" else 18
        signals.append("has an email address")
    elif cand.get("linkedin_url"):
        access = 15
        signals.append("has a LinkedIn profile")
    if cand.get("phone"):
        access = min(25, access + 3)
    title_low = (cand.get("title") or "").lower()
    if any(t in title_low for t in _DM_TITLES):
        access = min(25, access + 5)
        signals.append(f"decision-maker title ({cand.get('title')})")

    # Opportunity: hiring / growth signals.
    opportunity = 0
    engines = cand.get("_engines") or []
    if "jobspy" in engines or raw.get("hiring_signal"):
        opportunity += 20
        signals.append("actively hiring (JobSpy signal)")
    for word in ("hiring", "growing", "growth", "raised", "funding",
                 "expanding", "series a", "series b", "launch"):
        if word in low:
            opportunity = min(25, opportunity + 3)
            signals.append(f"growth signal '{word}'")
            break
    if "community" in engines and opportunity == 0:
        opportunity = 8
        signals.append("active in public communities")

    # Readiness: contact/website completeness.
    readiness = 0
    if cand.get("website"):
        readiness += 8
    if cand.get("email"):
        readiness += 8
    if cand.get("phone"):
        readiness += 4
    if cand.get("location"):
        readiness += 3
    if cand.get("name"):
        readiness += 2
    readiness = min(25, readiness)

    breakdown = {"fit": fit, "access": access, "opportunity": opportunity,
                 "readiness": readiness}
    score = sum(breakdown.values())
    reason = ("Strong signals: " + "; ".join(signals) + ".") if signals else \
        "Basic listing with limited signals; worth a low-touch check."
    return score, reason, breakdown


def score_candidate(prov, segment: dict, cand: dict) -> tuple[int, str, dict]:
    """(score, score_reason, breakdown). Provider JSON first; ANY failure
    or invalid shape falls back to the deterministic rubric."""
    prov = _provider(prov)
    prompt = (
        "Score this lead against the segment ICP using a BANT/MEDDIC-style "
        "rubric. Return ONLY JSON {\"score\": 0-100, \"fit\": 0-25, "
        "\"access\": 0-25, \"opportunity\": 0-25, \"readiness\": 0-25, "
        "\"reason\": \"one plain sentence naming the signals\"}.\n"
        f"Segment: pain={segment.get('pain')}; keywords={segment.get('keywords')}; "
        f"positive_criteria={segment.get('positive_criteria')}; "
        f"decision_maker={segment.get('decision_maker')}; "
        f"target_company_size={segment.get('target_company_size')}\n"
        f"Candidate: {json.dumps({k: v for k, v in cand.items() if not k.startswith('_')}, default=str)[:1500]}"
    )
    breakdown = None
    reason = ""
    try:
        from app.crawl.extract import parse_json_defensive
        data = parse_json_defensive(prov.chat(
            [{"role": "user", "content": prompt}], json_mode=True))
        if data and all(isinstance(data.get(k), (int, float)) for k in
                        ("fit", "access", "opportunity", "readiness")) \
                and isinstance(data.get("reason"), str) and data["reason"].strip():
            breakdown = {k: _clamp25(data[k]) for k in
                         ("fit", "access", "opportunity", "readiness")}
            reason = data["reason"].strip()
    except Exception:  # noqa: BLE001 - any provider failure -> deterministic
        breakdown = None
    if breakdown is None:
        score, reason, breakdown = _det_rubric(segment, cand)
    else:
        score = sum(breakdown.values())
    full_reason = (f"{reason} (Fit {breakdown['fit']}/25 · Access "
                   f"{breakdown['access']}/25 · Opportunity "
                   f"{breakdown['opportunity']}/25 · Readiness "
                   f"{breakdown['readiness']}/25)")
    return score, full_reason, breakdown


# ----------------------------------------------------------------- pipeline
def _enrich_candidates(cands: list[dict], prov, task_id) -> int:
    from .enrich import enrich_company
    targets = [c for c in cands
               if not c.get("description") and not c.get("email")][:15]
    if not targets:
        _progress(task_id, {"engine": "_pipeline", "stage": "enrich", "count": 0})
        return 0

    def _one(cand):
        try:
            return cand, enrich_company(
                cand.get("website") or cand.get("domain") or cand.get("name"), prov)
        except Exception:  # noqa: BLE001
            return cand, {}

    with ThreadPoolExecutor(max_workers=5) as pool:
        for cand, enriched in pool.map(_one, targets):
            if not isinstance(enriched, dict):
                continue
            emails = enriched.get("emails") or []
            if emails and not cand.get("email"):
                cand["email"] = emails[0]
                cand.setdefault("raw", {})["email_source"] = "published"
            phones = enriched.get("phones") or []
            if phones and not cand.get("phone"):
                cand["phone"] = phones[0]
            if enriched.get("description") and not cand.get("description"):
                cand["description"] = enriched["description"]
            if enriched.get("name") and (not cand.get("name") or
                                         cand["name"] == cand.get("domain")):
                cand["name"] = enriched["name"]
    _progress(task_id, {"engine": "_pipeline", "stage": "enrich",
                        "count": len(targets)})
    return len(targets)


def _email_step(cands: list[dict], task_id) -> int:
    from . import emailfinder
    done = 0
    for cand in cands:
        if done >= 20:
            break
        if cand.get("email"):
            continue
        result = None
        try:
            if cand.get("kind") == "person" and cand.get("name") and cand.get("domain"):
                parts = cand["name"].split()
                first = parts[0]
                last = parts[-1] if len(parts) > 1 else ""
                result = emailfinder.find_email(first, last, cand["domain"],
                                                verify=True)
            elif cand.get("domain"):
                result = emailfinder.find_role_emails(cand["domain"], verify=True)
        except Exception:  # noqa: BLE001 - email step is best-effort per lead
            result = None
        done += 1
        if result and result.get("email"):
            cand["email"] = result["email"]
            cand.setdefault("raw", {})["email_status"] = result.get("status", "")
            cand["raw"]["email_pattern"] = result.get("pattern", "")
            if result.get("status") == "verified":
                cand["raw"]["email_source"] = "verified"
    _progress(task_id, {"engine": "_pipeline", "stage": "verify", "count": done})
    return done


# ------------------------------------------------------------------ run_hunt
def run_hunt(segment_id: int, engines=None, prov=None, task_id=None,
             limit_per_source: int = 20) -> dict:
    """Run the parallel keyless hunt for one segment and insert new leads."""
    from . import tool_selector
    from app.gtm import leads as leads_mod
    from app.gtm import projects as projects_mod
    from app.gtm import segments as segments_mod

    segment = segments_mod.get_segment(int(segment_id))
    if segment is None:
        raise ValueError(f"segment {segment_id} not found")
    project = {}
    if segment.get("project_id"):
        project = projects_mod.get_project(segment["project_id"]) or {}
    prov = _provider(prov)

    # Resolve engines: explicit list (ids or {id,...} dicts) or the selector.
    engines_selected: list[dict] = []
    if engines:
        for entry in engines:
            eid = entry.get("id") if isinstance(entry, dict) else str(entry)
            if eid in ENGINE_FUNCS and eid not in [e["id"] for e in engines_selected]:
                reason = entry.get("reason") if isinstance(entry, dict) else None
                engines_selected.append(
                    {"id": eid, "reason": reason or "Requested explicitly for this hunt."})
    if not engines_selected:
        engines_selected = tool_selector.select_engines(project, segment)
    engine_ids = [e["id"] for e in engines_selected]

    ctx = {"project": project, "prov": prov, "limit": int(limit_per_source)}
    sources: list[dict] = []
    collected: list[dict] = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {eid: pool.submit(ENGINE_FUNCS[eid], segment, ctx)
                   for eid in engine_ids}
        for eid in engine_ids:
            status, reason, rows = "done", "", []
            try:
                rows = futures[eid].result(timeout=SOURCE_TIMEOUT) or []
            except EngineUnavailable as exc:
                status, reason = "unavailable", str(exc)[:200]
            except FuturesTimeout:
                status, reason = "timeout", f"source exceeded {int(SOURCE_TIMEOUT)}s"
            except Exception as exc:  # noqa: BLE001 - per-source isolation
                status, reason = "error", str(exc)[:200]
            if status == "done" and not rows:
                status, reason = "empty", "no candidates returned"
            for row in rows:
                row["_engine"] = eid
                collected.append(row)
            sources.append({"engine": eid, "status": status,
                            "count": len(rows), "reason": reason})
            _progress(task_id, {"engine": eid, "status": status,
                                "count": len(rows)})

    found = len(collected)
    deduped = _dedupe(collected)

    _enrich_candidates(deduped, prov, task_id)
    _email_step(deduped, task_id)

    # Existing segment state: dedupe domains + respect the target cap.
    from app.db import get_conn
    with get_conn() as conn:
        existing = {r["domain"] for r in conn.execute(
            "SELECT domain FROM leads WHERE segment_id = ?",
            (int(segment_id),)).fetchall() if r["domain"]}
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM leads WHERE segment_id = ?",
            (int(segment_id),)).fetchone()["c"]
    target = int(segment.get("target_lead_count") or 50)

    inserted = 0
    verified_emails = 0
    scored = 0
    for cand in deduped:
        if total >= target:
            break
        domain = (cand.get("domain") or "").lower()
        if domain and domain in existing:
            continue
        if domain:
            existing.add(domain)
        score, score_reason, breakdown = score_candidate(prov, segment, cand)
        scored += 1
        raw = {
            "hunt": {"engines": cand.get("_engines") or [],
                     "engine": (cand.get("_engines") or [""])[0],
                     "candidate_raw": cand.get("raw") or {},
                     "description": cand.get("description", "")},
            "score_breakdown": breakdown,
            "linkedin_url": cand.get("linkedin_url", ""),
        }
        lead = leads_mod.create_lead(int(segment_id), {
            "kind": cand.get("kind") or "company",
            "name": cand.get("name") or cand.get("company_name") or domain,
            "company_name": cand.get("company_name") or "",
            "domain": domain,
            "website": cand.get("website") or "",
            "email": cand.get("email") or "",
            "phone": cand.get("phone") or "",
            "title": cand.get("title") or "",
            "location": cand.get("location") or "",
            "source": f"hunt:{(cand.get('_engines') or ['hunt'])[0]}",
            "score": score,
            "score_reason": score_reason,
            "raw": raw,
            "status": "new",
        })
        if lead:
            inserted += 1
            total += 1
            craw = cand.get("raw") or {}
            if cand.get("email") and (craw.get("email_status") == "verified"
                                      or craw.get("email_source") in ("published", "verified")):
                verified_emails += 1
    _progress(task_id, {"engine": "_pipeline", "stage": "score", "count": scored})

    if inserted == 0:
        ran = "; ".join(
            f"{s['engine']} ({s['status']}" + (f" — {s['reason']}" if s["reason"] else "") + ")"
            for s in sources)
        message = (f"No new leads found. Sources ran: {ran}. "
                   "Tip: add a free search API key in Connect AI "
                   "(Tavily/Exa free tiers) for more coverage.")
    else:
        per_source = ", ".join(f"{s['engine']}: {s['count']}" for s in sources)
        message = (f"Inserted {inserted} new lead(s) ({verified_emails} with "
                   f"verified/published emails) from {found} candidates. "
                   f"Per source — {per_source}.")
    return {"segment_id": int(segment_id), "engines_selected": engines_selected,
            "sources": sources, "found": found, "inserted": inserted,
            "verified_emails": verified_emails, "total_leads": total,
            "message": message}

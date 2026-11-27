"""Automatic project research: crawl the project's website, run a few
searches, synthesise a structured business profile with the provider,
store it on the project, remember it, and draft a first segment.

Runs as a queued agent task (kind "project_research", agent "scout") via
enqueue_research(); run_project_research() is the synchronous worker.
Every external step is guarded: a failed crawl or search degrades the
profile, it never crashes the run. Only a total failure (e.g. project
missing) marks research_status='failed' and raises.
"""
from __future__ import annotations

import json

from ._common import now, parse_json
from ._common import provider as _default_provider


def _set_status(project_id: int, status: str, error: str | None = None) -> None:
    from app.db import get_conn
    with get_conn() as conn:
        conn.execute(
            "UPDATE projects SET research_status = ?, research_error = ?, "
            "updated_at = ? WHERE id = ?",
            (status, error, now(), project_id),
        )


def _find_website(user_id, url: str) -> dict | None:
    from app.crawl.knowledge import list_websites
    for site in list_websites(user_id):
        if site.get("url") == url:
            return site
    return None


def _crawl_project_site(project: dict, sources: list[dict]) -> dict:
    """Ensure a websites row exists for the project URL, index it, and
    collect page sources + the extracted profile. {} on any failure."""
    url = project.get("website_url") or ""
    if not url:
        return {}
    try:
        from app.crawl.knowledge import (create_website, get_website_status,
                                          index_website)
        site = _find_website(project.get("user_id"), url)
        if site is None:
            site = create_website(project.get("user_id"), url)
        result = index_website(site["id"])
        profile = result.get("profile") or {}
        from app.db import get_conn
        with get_conn() as conn:
            pages = conn.execute(
                "SELECT url, title FROM crawl_pages WHERE website_id = ? ORDER BY id",
                (site["id"],)).fetchall()
        for p in pages:
            sources.append({"type": "page", "title": p["title"] or p["url"],
                            "url": p["url"]})
        site_after = get_website_status(site["id"]) or {}
        if site_after.get("status") == "indexed" and profile:
            sources.append({"type": "profile", "title": "Extracted website profile",
                            "url": url})
        return profile if isinstance(profile, dict) else {}
    except Exception:  # noqa: BLE001 - crawl is best-effort research input
        return {}


def _search_project(project: dict, sources: list[dict]) -> list[dict]:
    """Run the three research searches; collect snippets + sources."""
    from app.search.router import search
    name = project.get("name") or ""
    domain = project.get("domain") or ""
    snippets: list[dict] = []
    for query in (f"{name} {domain}".strip(), f"{name} competitors",
                  f"{name} reviews"):
        if not query.strip():
            continue
        try:
            results = search(query, limit=5)
        except Exception:  # noqa: BLE001 - one bad query must not sink research
            continue
        for r in results or []:
            d = r.to_dict() if hasattr(r, "to_dict") else dict(r)
            snippets.append({"title": d.get("title", ""), "url": d.get("url", ""),
                             "snippet": d.get("snippet", "")})
            if d.get("url"):
                sources.append({"type": "search", "title": d.get("title", ""),
                                "url": d.get("url", "")})
    return snippets


def _as_list(value) -> list:
    if isinstance(value, list):
        return value
    if value in (None, ""):
        return []
    return [value]


def _normalise_profile(data: dict, project: dict, crawl_profile: dict) -> dict:
    """Build the stored profile dict from whatever the provider returned,
    falling back to crawl-profile fields and empty lists. Never raises."""
    data = data if isinstance(data, dict) else {}
    profile: dict = {}
    profile["summary"] = (
        str(data.get("summary") or crawl_profile.get("description")
            or project.get("description") or ""))
    services = _as_list(data.get("services")) or _as_list(crawl_profile.get("services"))
    if not services and project.get("services"):
        services = [s.strip() for s in str(project["services"]).split(",") if s.strip()]
    profile["services"] = [str(s) for s in services]
    products = _as_list(data.get("products")) or _as_list(crawl_profile.get("products"))
    profile["products"] = [str(s) for s in products]
    profile["icp"] = str(
        data.get("icp") or data.get("target_customers")
        or crawl_profile.get("target_customers")
        or project.get("target_audience") or "")
    points = _as_list(data.get("selling_points"))
    profile["selling_points"] = [str(s) for s in points]
    competitors = []
    for c in _as_list(data.get("competitors")):
        if isinstance(c, dict):
            competitors.append({"name": str(c.get("name", "")),
                                "note": str(c.get("note", ""))})
        elif c:
            competitors.append({"name": str(c), "note": ""})
    profile["competitors"] = competitors
    goal = data.get("suggested_goal")
    profile["suggested_goal"] = goal if isinstance(goal, dict) else {
        "goal_type": "", "goal_text": "", "link": "", "surface": ""}
    seg = data.get("segment_draft")
    if not isinstance(seg, dict):
        # Tolerant path (e.g. the mock provider answers with a bare segment
        # object): treat segment-shaped top-level keys as the draft.
        seg_keys = ("name", "pain", "use_case", "keywords", "positive_criteria",
                    "negative_criteria", "example_clients", "decision_maker",
                    "target_geo", "target_company_size")
        if any(k in data for k in seg_keys):
            seg = {k: data[k] for k in seg_keys if k in data}
    profile["segment_draft"] = seg if isinstance(seg, dict) else {}
    # Flow-3: carry the crawler's low-text / JS-rendering warning through
    # so the stored research profile (and the UI) can surface it.
    profile["extraction_warning"] = (
        data.get("extraction_warning") or crawl_profile.get("extraction_warning"))
    return profile


def _synthesise(project: dict, crawl_profile: dict, snippets: list[dict],
                prov) -> dict:
    prompt = (
        "Research this business and return ONLY a JSON object with keys: "
        "summary (str), services (list), products (list), icp (target "
        "customers, str), selling_points (list), competitors (list of "
        "{\"name\": str, \"note\": str}), suggested_goal {goal_type, "
        "goal_text, link, surface}, segment_draft {name, pain, use_case, "
        "keywords[], positive_criteria[], negative_criteria[], "
        "example_clients[], decision_maker, target_geo, "
        "target_company_size}.\n\n"
        f"Project: {project.get('name', '')} ({project.get('domain', '')})\n"
        f"Description: {project.get('description', '')}\n"
        f"Services: {project.get('services', '')}\n"
        f"Target audience: {project.get('target_audience', '')}\n"
        f"Details: {project.get('details', '')}\n\n"
        f"Website profile: {json.dumps(crawl_profile, default=str)[:3000]}\n\n"
        "Search findings:\n"
        + "\n".join(f"- {s.get('title', '')} ({s.get('url', '')}): "
                    f"{s.get('snippet', '')}" for s in snippets[:10])[:3000]
    )
    data: dict = {}
    try:
        raw = prov.chat([{"role": "user", "content": prompt}], json_mode=True)
        data = parse_json(raw) or {}
    except Exception:  # noqa: BLE001 - fall back to crawl-only profile
        data = {}
    return _normalise_profile(data, project, crawl_profile)


def _remember_profile(project: dict, profile: dict) -> None:
    """Best-effort: write the profile into business memory."""
    try:
        from app.memory.service import remember_business_fact
        remember_business_fact(
            title=f"Business profile — {project.get('name', '')}",
            content=json.dumps(profile, default=str),
            owner=f"project:{project['id']}",
            agent="scout",
            source="project_research",
        )
    except Exception:  # noqa: BLE001 - memory is best-effort
        pass


def _create_segment_draft(project_id: int, profile: dict) -> int | None:
    """Create the profile's segment draft (status 'draft') unless an
    identical draft name already exists for the project."""
    seg = profile.get("segment_draft") or {}
    if not (seg.get("name") or seg.get("pain")):
        return None
    try:
        from . import segments as segments_mod
        name = str(seg.get("name") or "")
        if name:
            for existing in segments_mod.list_segments(project_id):
                if (existing.get("name") or "") == name and \
                        existing.get("status") == "draft":
                    return existing.get("id")
        fields = segments_mod.segment_from_provider_data(seg)
        fields["status"] = "draft"
        created = segments_mod.create_segment(project_id, fields)
        return created.get("id")
    except Exception:  # noqa: BLE001 - segment draft is a bonus, not a blocker
        return None


def run_project_research(project_id: int, provider=None) -> dict:
    """Crawl + search + synthesise + store a business profile for a project.

    On success returns {"status": "done", "project_id", "profile",
    "sources", "segment_id"}. On failure persists research_status='failed'
    with the error, then raises RuntimeError so the calling task fails too.
    """
    from app.db import get_conn
    from . import projects as projects_mod

    project = projects_mod.get_project(project_id)
    if project is None:
        _set_status(project_id, "failed", f"project {project_id} not found")
        raise RuntimeError(f"project {project_id} not found")
    _set_status(project_id, "running")
    try:
        sources: list[dict] = []
        crawl_profile = _crawl_project_site(project, sources)
        snippets = _search_project(project, sources)
        prov = provider if provider is not None else _default_provider()
        profile = _synthesise(project, crawl_profile, snippets, prov)
        # De-duplicate sources by (type, url), preserving order.
        seen: set = set()
        unique_sources = []
        for s in sources:
            key = (s.get("type"), s.get("url"))
            if key in seen:
                continue
            seen.add(key)
            unique_sources.append(s)
        ts = now()
        with get_conn() as conn:
            conn.execute(
                "UPDATE projects SET research_profile = ?, research_sources = ?, "
                "research_status = 'done', research_error = NULL, "
                "researched_at = ?, updated_at = ? WHERE id = ?",
                (json.dumps(profile, default=str),
                 json.dumps(unique_sources, default=str), ts, ts, project_id),
            )
        _remember_profile(project, profile)
        segment_id = _create_segment_draft(project_id, profile)
        return {"status": "done", "project_id": project_id, "profile": profile,
                "sources": unique_sources, "segment_id": segment_id}
    except Exception as exc:  # noqa: BLE001 - persist, then fail the task
        _set_status(project_id, "failed", str(exc)[:500])
        raise RuntimeError(str(exc)) from exc


def enqueue_research(project_id: int, user_id: int) -> int:
    """Queue a project_research task for the scout agent; returns task id."""
    from app.agents.tasks import create_task
    from . import projects as projects_mod
    project = projects_mod.get_project(project_id)
    name = (project or {}).get("name") or f"#{project_id}"
    return create_task(
        agent="scout",
        kind="project_research",
        title=f"Research: {name}",
        payload={"project_id": project_id, "user_id": user_id},
    )

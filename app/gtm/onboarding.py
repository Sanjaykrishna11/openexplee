"""Project onboarding: persisted status/answers + the Smart Q&A builder.

Onboarding state lives on the projects row (onboarding_status /
onboarding_answers columns). build_smart_qa() turns whatever research
learned about the business into three questions the frontend renders:
who to target first, the conversion goal, and which hunt engines to use
(engine catalog/selection come from Lane B's app.search.tool_selector,
imported lazily so this module never breaks when it is absent).
"""
from __future__ import annotations

import json

from ._common import now

VALID_STATUSES = ("", "completed", "skipped")

# Canonical goal options (values are app.gtm.goal.GOAL_TYPES).
_GOAL_OPTIONS = [
    {"value": "call", "label": "Book a call"},
    {"value": "signup", "label": "Get signups"},
    {"value": "writing", "label": "Get replies"},
    {"value": "meeting", "label": "Book a meeting"},
    {"value": "link", "label": "Send to a link"},
]

# Fallback engine catalog used only when Lane B's tool_selector is not
# importable yet; ids match its contract (6 engines).
_FALLBACK_CATALOG = [
    {"id": "jobspy", "label": "JobSpy (hiring signals)", "blurb": ""},
    {"id": "maps", "label": "Google Maps (local businesses)", "blurb": ""},
    {"id": "osint", "label": "OSINT (domain enrichment)", "blurb": ""},
    {"id": "web", "label": "Web search", "blurb": ""},
    {"id": "linkedin", "label": "LinkedIn X-Ray", "blurb": ""},
    {"id": "community", "label": "Community mining", "blurb": ""},
]


def set_onboarding(project_id: int, status: str, answers: dict | None = None) -> dict:
    """Persist onboarding status + answers on the project row.

    Raises ValueError for a status outside VALID_STATUSES (the API maps
    that to 422). Returns {"status", "answers"} as stored."""
    from app.db import get_conn
    if status not in VALID_STATUSES:
        raise ValueError(
            f"onboarding status must be one of {VALID_STATUSES}, got {status!r}")
    if answers is None:
        answers = {}
    if not isinstance(answers, dict):
        raise ValueError("onboarding answers must be an object")
    with get_conn() as conn:
        conn.execute(
            "UPDATE projects SET onboarding_status = ?, onboarding_answers = ?, "
            "updated_at = ? WHERE id = ?",
            (status, json.dumps(answers, default=str), now(), project_id),
        )
    return {"status": status, "answers": answers}


# ------------------------------------------------------------- text helpers
def _item_text(item) -> str:
    """profItems-style tolerance: a profile entry may be a plain string
    or a dict carrying its text under name/title (or similar keys)."""
    if item is None:
        return ""
    if isinstance(item, dict):
        for key in ("name", "title", "label", "text", "value"):
            val = item.get(key)
            if val:
                return str(val).strip()
        return ""
    return str(item).strip()


def _items(value) -> list[str]:
    """Normalise a profile field (list / string / single dict) to texts."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [t for t in (_item_text(v) for v in value) if t]
    if isinstance(value, dict):
        text = _item_text(value)
        return [text] if text else []
    text = str(value).strip()
    if not text:
        return []
    # Free-text fields arrive comma- or newline-separated.
    parts = text.replace("\n", ",").split(",")
    return [p.strip() for p in parts if p.strip()]


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        text = _item_text(value)
        if text:
            return text
        return ", ".join(str(v).strip() for v in value.values() if v)
    if isinstance(value, list):
        return ", ".join(_items(value))
    return str(value).strip()


def _learned(project: dict, profile: dict) -> dict:
    summary = _text(profile.get("summary") or profile.get("overview")) \
        or _text(project.get("description"))
    services = _items(profile.get("services")) or _items(project.get("services"))
    products = _items(profile.get("products"))
    icp = ""
    for key in ("icp", "target_customers", "target_audience",
                "ideal_customer_profile"):
        icp = _text(profile.get(key))
        if icp:
            break
    if not icp:
        icp = _text(project.get("target_audience"))
    return {"summary": summary, "services": services,
            "products": products, "icp": icp}


def _engine_questions(project: dict, first_segment: dict | None) -> dict:
    catalog: list[dict] = []
    selected: dict[str, str] = {}
    try:
        from app.search.tool_selector import engine_catalog, select_engines
        catalog = engine_catalog() or []
        try:
            for entry in select_engines(project, first_segment) or []:
                if isinstance(entry, dict) and entry.get("id"):
                    selected[str(entry["id"])] = str(entry.get("reason") or "")
        except Exception:  # noqa: BLE001 - selection is advisory only
            selected = {}
    except Exception:  # noqa: BLE001 - Lane B module not landed yet
        catalog = list(_FALLBACK_CATALOG)
    options = []
    for eng in catalog:
        if not isinstance(eng, dict) or not eng.get("id"):
            continue
        eid = str(eng["id"])
        options.append({
            "value": eid,
            "label": str(eng.get("label") or eid),
            "selected": eid in selected,
            "reason": selected.get(eid, ""),
        })
    return {"id": "engines", "title": "Which channels should the hunt use?",
            "multi": True, "options": options}


def build_smart_qa(project: dict) -> dict:
    """Build the Smart Q&A payload for a project dict (from
    projects.get_project, so research_profile/onboarding are parsed)."""
    profile = project.get("research_profile")
    if not isinstance(profile, dict):
        profile = {}
    learned = _learned(project, profile)
    project_id = project.get("id")

    # Existing segments feed both Q1 options and Q3's first segment.
    existing: list[dict] = []
    if project_id is not None:
        try:
            from . import segments as segments_mod
            existing = segments_mod.list_segments(project_id) or []
        except Exception:  # noqa: BLE001 - segments are a bonus source
            existing = []

    # ---- Q1: who to target first -------------------------------------
    candidates: list[str] = []
    draft = profile.get("segment_draft")
    if isinstance(draft, dict) and draft.get("name"):
        candidates.append(str(draft["name"]).strip())
    suggested = profile.get("suggested_segment")
    if suggested:
        candidates.append(_item_text(suggested) if isinstance(suggested, dict)
                            else str(suggested).strip())
    if learned["icp"]:
        candidates.append(learned["icp"])
    for service in learned["services"]:
        candidates.append(f"Companies that need {service}")
    for seg in existing:
        if isinstance(seg, dict) and seg.get("name"):
            candidates.append(str(seg["name"]).strip())
    options: list[str] = []
    seen: set[str] = set()
    for cand in candidates:
        cand = (cand or "").strip()
        if cand and cand.lower() not in seen:
            seen.add(cand.lower())
            options.append(cand)
        if len(options) >= 5:
            break
    q_target = {"id": "target", "title": "Who should we target first?",
                "allow_custom": True, "options": options}

    # ---- Q2: the goal -------------------------------------------------
    q_goal = {"id": "goal", "title": "What is your main goal?",
              "allow_custom": False, "link_input": True,
              "options": [dict(o) for o in _GOAL_OPTIONS]}

    # ---- Q3: hunt engines ---------------------------------------------
    first_segment = existing[0] if existing else None
    q_engines = _engine_questions(project, first_segment)

    answers = project.get("onboarding_answers")
    return {
        "project_id": project_id,
        "learned": learned,
        "questions": [q_target, q_goal, q_engines],
        "onboarding": {
            "status": project.get("onboarding_status") or "",
            "answers": answers if isinstance(answers, dict) else {},
        },
    }

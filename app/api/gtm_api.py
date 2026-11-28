"""GTM API (Lane 4): projects, goals, segments, chat, leads, outreach,
inbox classification, analytics, search, email finder, adapters.

All routes require auth via app.security.get_current_user.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app.gtm import (analytics, chat, goal, inbox_gtm, leads, outreach,
                     projects, segments)
from app.security import get_current_user

router = APIRouter(tags=["gtm"])


# --------------------------------------------------------------------- models
class ProjectIn(BaseModel):
    name: str
    website_url: str = ""
    description: str = ""
    status: str = "active"
    services: str = ""
    target_audience: str = ""
    tone_notes: str = ""
    details: str = ""
    email_account_id: int | None = None


class ProjectFromWebsiteIn(BaseModel):
    url: str
    name: str = ""


class GoalIn(BaseModel):
    goal_type: str
    goal_text: str = ""
    link: str = ""
    surface: str = ""


class SegmentIn(BaseModel):
    name: str = ""
    pain: str = ""
    use_case: str = ""
    keywords: list = []
    positive_criteria: list = []
    negative_criteria: list = []
    example_clients: list = []
    decision_maker: str = ""
    target_geo: str = ""
    target_company_size: str = ""
    daily_limit_usd: float = 0
    target_lead_count: int = 50
    max_rounds: int = 5
    min_new_leads: int = 5
    status: str = "draft"


class ChatSessionIn(BaseModel):
    project_id: int | None = None
    segment_id: int | None = None
    title: str = ""


class ChatMessageIn(BaseModel):
    content: str


class SegmentFromChatIn(BaseModel):
    messages: list[dict]


class LeadIn(BaseModel):
    kind: str = "company"
    name: str = ""
    domain: str = ""
    website: str = ""
    email: str = ""
    phone: str = ""
    title: str = ""
    company_name: str = ""
    location: str = ""
    source: str = ""
    score: float | None = None
    score_reason: str = ""
    status: str = "new"


class SequenceIn(BaseModel):
    name: str
    steps: list[dict] = []
    status: str = "active"


class OutreachSequenceIn(BaseModel):
    segment_id: int
    name: str
    steps: list[dict] = []
    status: str = "draft"


class OnboardingIn(BaseModel):
    status: str
    answers: dict = {}


class HuntIn(BaseModel):
    engines: list[str] | None = None


class SegmentSearchIn(BaseModel):
    engines: list[str] | None = None


class SearchIn(BaseModel):
    query: str
    providers: list[str] | None = None
    limit: int = 10


class FindEmailIn(BaseModel):
    first: str = ""
    last: str = ""
    domain: str
    verify: bool = True
    names: list = []


# ------------------------------------------------------------------- projects
@router.post("/api/projects")
def create_project(body: ProjectIn, user=Depends(get_current_user)):
    project = projects.create_project(
        user["id"], body.name, body.website_url, body.description, body.status,
        services=body.services, target_audience=body.target_audience,
        tone_notes=body.tone_notes, details=body.details)
    if body.email_account_id is not None:
        projects.bind_email_account(project["id"], body.email_account_id,
                                    user["id"])
        project = projects.get_project(project["id"])
    # Automatic research when there is anything to research.
    if body.website_url or body.description or body.services:
        from app.gtm import research
        project["research_task_id"] = research.enqueue_research(
            project["id"], user["id"])
    return project


@router.post("/api/projects/{project_id}/research")
def research_project(project_id: int, user=Depends(get_current_user)):
    if projects.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="project not found")
    from app.gtm import research
    task_id = research.enqueue_research(project_id, user["id"])
    return {"task_id": task_id, "status": "queued"}


@router.post("/api/projects/from-website")
def create_project_from_website(body: ProjectFromWebsiteIn, user=Depends(get_current_user)):
    return projects.create_from_website(user["id"], body.url, body.name)


@router.get("/api/projects")
def list_projects(user=Depends(get_current_user)):
    return {"projects": projects.list_projects(user["id"])}


@router.get("/api/projects/{project_id}")
def get_project(project_id: int, user=Depends(get_current_user)):
    p = projects.get_project(project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="project not found")
    return p


@router.put("/api/projects/{project_id}")
def update_project(project_id: int, body: ProjectIn, user=Depends(get_current_user)):
    fields = body.model_dump()
    email_account_id = fields.pop("email_account_id", None)
    p = projects.update_project(project_id, **fields)
    if p is None:
        raise HTTPException(status_code=404, detail="project not found")
    if email_account_id is not None:
        projects.bind_email_account(project_id, email_account_id, user["id"])
        p = projects.get_project(project_id)
    return p


@router.delete("/api/projects/{project_id}")
def delete_project(project_id: int, user=Depends(get_current_user)):
    if not projects.delete_project(project_id):
        raise HTTPException(status_code=404, detail="project not found")
    return {"deleted": True}


# -------------------------------------------------------------- onboarding
@router.get("/api/projects/{project_id}/smart-qa")
def get_smart_qa(project_id: int, user=Depends(get_current_user)):
    project = projects.get_project(project_id)
    if project is None or project.get("user_id") != user["id"]:
        raise HTTPException(status_code=404, detail="project not found")
    from app.gtm import onboarding
    return onboarding.build_smart_qa(project)


@router.get("/api/projects/{project_id}/onboarding")
def get_onboarding(project_id: int, user=Depends(get_current_user)):
    project = projects.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    return {"status": project.get("onboarding_status") or "",
            "answers": project.get("onboarding_answers") or {}}


@router.post("/api/projects/{project_id}/onboarding")
def post_onboarding(project_id: int, body: OnboardingIn,
                    user=Depends(get_current_user)):
    if projects.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="project not found")
    from app.gtm import onboarding
    try:
        result = onboarding.set_onboarding(project_id, body.status, body.answers)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"status": result["status"], "answers": result["answers"]}


# ----------------------------------------------------------------------- goal
@router.get("/api/projects/{project_id}/goal")
def get_goal(project_id: int, user=Depends(get_current_user)):
    return {"goal": goal.get_goal(project_id)}


@router.put("/api/projects/{project_id}/goal")
def put_goal(project_id: int, body: GoalIn, user=Depends(get_current_user)):
    if projects.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="project not found")
    try:
        return goal.set_goal(project_id, body.goal_type, body.goal_text,
                             body.link, body.surface)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


# ------------------------------------------------------------------- segments
@router.post("/api/projects/{project_id}/segments")
def create_segment(project_id: int, body: SegmentIn, user=Depends(get_current_user)):
    if projects.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="project not found")
    return segments.create_segment(project_id, body.model_dump())


@router.post("/api/projects/{project_id}/segments/from-chat")
def segment_from_chat(project_id: int, body: SegmentFromChatIn,
                      user=Depends(get_current_user)):
    if projects.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="project not found")
    return segments.build_segment_from_chat(project_id, body.messages)


@router.get("/api/projects/{project_id}/segments")
def list_project_segments(project_id: int, user=Depends(get_current_user)):
    return {"segments": segments.list_segments(project_id)}


@router.get("/api/segments")
def list_segments_alias(project_id: int | None = None,
                        user=Depends(get_current_user)):
    """Flat alias the frontend calls as /api/segments?project_id=N — same
    payload shape as the nested project route above."""
    return {"segments": segments.list_segments(project_id)}


@router.get("/api/projects/{project_id}/docs")
def list_project_docs(project_id: int, user=Depends(get_current_user)):
    project = projects.get_project(project_id)
    if project is None or project.get("user_id") != user["id"]:
        raise HTTPException(status_code=404, detail="project not found")
    from app.crawl.knowledge import list_project_docs as _list_docs
    return {"docs": _list_docs(project_id)}


@router.get("/api/segments/{segment_id}")
def get_segment(segment_id: int, user=Depends(get_current_user)):
    s = segments.get_segment(segment_id)
    if s is None:
        raise HTTPException(status_code=404, detail="segment not found")
    return s


@router.put("/api/segments/{segment_id}")
def update_segment(segment_id: int, body: SegmentIn, user=Depends(get_current_user)):
    s = segments.update_segment(segment_id, body.model_dump())
    if s is None:
        raise HTTPException(status_code=404, detail="segment not found")
    return s


@router.post("/api/segments/{segment_id}/approve")
def approve_segment(segment_id: int, user=Depends(get_current_user)):
    s = segments.approve_segment(segment_id)
    if s is None:
        raise HTTPException(status_code=404, detail="segment not found")
    return s


@router.delete("/api/segments/{segment_id}")
def delete_segment(segment_id: int, user=Depends(get_current_user)):
    if not segments.delete_segment(segment_id):
        raise HTTPException(status_code=404, detail="segment not found")
    return {"deleted": True}


@router.post("/api/segments/{segment_id}/search")
def run_segment_search(segment_id: int, body: SegmentSearchIn | None = None,
                       user=Depends(get_current_user)):
    engines = body.engines if body is not None else None
    try:
        try:
            from app.search.parallel_hunt import run_hunt
        except ImportError:
            # Lane B's parallel hunt not landed yet: legacy engine.
            return leads.run_segment_search(segment_id)
        return run_hunt(segment_id, engines=engines)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/segments/{segment_id}/hunt")
def hunt_segment(segment_id: int, body: HuntIn | None = None,
                 user=Depends(get_current_user)):
    segment = segments.get_segment(segment_id)
    if segment is None:
        raise HTTPException(status_code=404, detail="segment not found")
    engines = body.engines if body is not None else None
    project = None
    if segment.get("project_id") is not None:
        project = projects.get_project(segment["project_id"])
    if engines:
        engines_selected = list(engines)
    else:
        engines_selected = []
        try:
            from app.search.tool_selector import select_engines
            engines_selected = [e["id"] for e in
                                select_engines(project, segment) or []
                                if isinstance(e, dict) and e.get("id")]
        except Exception:  # noqa: BLE001 - selector unavailable: no preselect
            engines_selected = []
    from app.agents import tasks as task_store
    task_id = task_store.create_task(
        agent="scout", kind="lead_hunt",
        title=f"Lead hunt — {segment.get('name', '')}",
        payload={"segment_id": segment_id, "engines": engines})
    return {"task_id": task_id, "status": "queued",
            "engines_selected": engines_selected}


# ----------------------------------------------------------------------- chat
@router.post("/api/chat/sessions")
def create_chat_session(body: ChatSessionIn, user=Depends(get_current_user)):
    return chat.create_session(body.project_id, body.segment_id, body.title)


@router.get("/api/chat/sessions")
def list_chat_sessions(project_id: int | None = None, user=Depends(get_current_user)):
    return {"sessions": chat.list_sessions(project_id)}


@router.get("/api/chat/sessions/{session_id}/messages")
def list_chat_messages(session_id: int, user=Depends(get_current_user)):
    if chat.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="chat session not found")
    return {"messages": chat.list_messages(session_id)}


@router.post("/api/chat/sessions/{session_id}/messages")
def post_chat_message(session_id: int, body: ChatMessageIn, user=Depends(get_current_user)):
    try:
        return chat.post_message(session_id, body.content)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


# ---------------------------------------------------------------------- leads
@router.get("/api/leads")
def list_leads(segment_id: int | None = None, project_id: int | None = None,
               user=Depends(get_current_user)):
    return {"leads": leads.list_leads(segment_id=segment_id, project_id=project_id)}


@router.get("/api/leads/export.csv")
def export_leads(segment_id: int | None = None, project_id: int | None = None,
                 user=Depends(get_current_user)):
    csv_text = leads.export_leads_csv(segment_id=segment_id, project_id=project_id)
    return Response(content=csv_text, media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=leads.csv"})


@router.post("/api/segments/{segment_id}/leads")
def create_lead(segment_id: int, body: LeadIn, user=Depends(get_current_user)):
    if segments.get_segment(segment_id) is None:
        raise HTTPException(status_code=404, detail="segment not found")
    return leads.create_lead(segment_id, body.model_dump())


@router.get("/api/leads/{lead_id}")
def get_lead(lead_id: int, user=Depends(get_current_user)):
    lead = leads.get_lead(lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="lead not found")
    return lead


@router.put("/api/leads/{lead_id}")
def update_lead(lead_id: int, body: LeadIn, user=Depends(get_current_user)):
    lead = leads.update_lead(lead_id, body.model_dump())
    if lead is None:
        raise HTTPException(status_code=404, detail="lead not found")
    return lead


@router.delete("/api/leads/{lead_id}")
def delete_lead(lead_id: int, user=Depends(get_current_user)):
    if not leads.delete_lead(lead_id):
        raise HTTPException(status_code=404, detail="lead not found")
    return {"deleted": True}


# ------------------------------------------------------------------ outreach
@router.get("/api/outreach/sequences")
def list_sequences(segment_id: int | None = None, user=Depends(get_current_user)):
    return {"sequences": outreach.list_sequences(segment_id)}


@router.post("/api/outreach/sequences")
def create_sequence_flat(body: OutreachSequenceIn, user=Depends(get_current_user)):
    if segments.get_segment(body.segment_id) is None:
        raise HTTPException(status_code=404, detail="segment not found")
    return outreach.create_sequence(body.segment_id, body.name, body.steps,
                                    body.status)


@router.post("/api/segments/{segment_id}/sequences")
def create_sequence(segment_id: int, body: SequenceIn, user=Depends(get_current_user)):
    if segments.get_segment(segment_id) is None:
        raise HTTPException(status_code=404, detail="segment not found")
    return outreach.create_sequence(segment_id, body.name, body.steps, body.status)


@router.post("/api/segments/{segment_id}/sequences/generate")
def generate_sequence(segment_id: int, user=Depends(get_current_user)):
    try:
        return outreach.generate_sequence(segment_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/api/outreach/sequences/{sequence_id}")
def get_sequence(sequence_id: int, user=Depends(get_current_user)):
    s = outreach.get_sequence(sequence_id)
    if s is None:
        raise HTTPException(status_code=404, detail="sequence not found")
    return s


@router.put("/api/outreach/sequences/{sequence_id}")
def update_sequence(sequence_id: int, body: SequenceIn, user=Depends(get_current_user)):
    s = outreach.update_sequence(sequence_id, body.model_dump())
    if s is None:
        raise HTTPException(status_code=404, detail="sequence not found")
    return s


@router.delete("/api/outreach/sequences/{sequence_id}")
def delete_sequence(sequence_id: int, user=Depends(get_current_user)):
    if not outreach.delete_sequence(sequence_id):
        raise HTTPException(status_code=404, detail="sequence not found")
    return {"deleted": True}


@router.post("/api/outreach/sequences/{sequence_id}/build-outbox")
def build_outbox(sequence_id: int, user=Depends(get_current_user)):
    try:
        return outreach.build_outbox(sequence_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/api/outreach/outbox")
def list_outbox(status: str | None = None, sequence_id: int | None = None,
                user=Depends(get_current_user)):
    return {"outbox": outreach.list_outbox(status=status, sequence_id=sequence_id)}


@router.post("/api/outreach/outbox/{outbox_id}/approve")
def approve_outbox(outbox_id: int, user=Depends(get_current_user)):
    item = outreach.approve_outbox(outbox_id)
    if item is None:
        raise HTTPException(status_code=404, detail="outbox item not found")
    return item


@router.post("/api/outreach/outbox/{outbox_id}/reject")
def reject_outbox(outbox_id: int, user=Depends(get_current_user)):
    item = outreach.reject_outbox(outbox_id)
    if item is None:
        raise HTTPException(status_code=404, detail="outbox item not found")
    return item


@router.post("/api/outreach/send-approved")
def send_approved(user=Depends(get_current_user)):
    return outreach.send_approved()


@router.post("/api/outreach/heartbeat")
def heartbeat(user=Depends(get_current_user)):
    return outreach.heartbeat()


# ---------------------------------------------------------------------- inbox
@router.get("/api/inbox/classified")
def list_classified(category: str | None = None, user=Depends(get_current_user)):
    return {"messages": inbox_gtm.list_classified(category)}


@router.post("/api/inbox/classify/{message_id}")
def classify_message(message_id: int, user=Depends(get_current_user)):
    res = inbox_gtm.classify_message(message_id)
    if res is None:
        raise HTTPException(status_code=404, detail="email message not found")
    return res


@router.post("/api/inbox/classify-pending")
def classify_pending(user=Depends(get_current_user)):
    return inbox_gtm.classify_pending()


# ------------------------------------------------------------------ analytics
@router.get("/api/analytics")
def get_analytics(project_id: int | None = None, user=Depends(get_current_user)):
    return analytics.analytics(project_id)


# --------------------------------------------------------------------- search
@router.post("/api/search/query")
def search_query(body: SearchIn, user=Depends(get_current_user)):
    from app.search.router import search
    results = search(body.query, providers=body.providers, limit=body.limit)
    return {"query": body.query, "results": [r.to_dict() for r in results]}


@router.get("/api/search/status")
def search_status(user=Depends(get_current_user)):
    from app.search.router import provider_status
    return {"providers": provider_status()}


@router.post("/api/search/find-email")
def find_email(body: FindEmailIn, user=Depends(get_current_user)):
    from app.search.emailfinder import find_email as _find, find_for_domain
    if body.names:
        return {"results": find_for_domain(body.domain, body.names)}
    return _find(body.first, body.last, body.domain, verify=body.verify)


@router.post("/api/search/enrich")
def enrich(body: dict, user=Depends(get_current_user)):
    from app.search.enrich import enrich_company
    target = str(body.get("name_or_url") or body.get("url") or body.get("name") or "")
    if not target:
        raise HTTPException(status_code=422, detail="name_or_url is required")
    return enrich_company(target, None)


@router.get("/api/adapters/status")
def adapters_status(user=Depends(get_current_user)):
    from app.search.adapters import adapters_status as _status
    return _status()

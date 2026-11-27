"""Websites API (Lane 4): /api/websites — create+index, list, status, reindex.
All routes require auth via app.security.get_current_user.

Indexing is ASYNC (Flow-1): create/reindex only enqueue a 'website_index'
background task and return immediately with {website, task_id,
status: "queued", index: {...queued...}}; the worker runs the crawl and
updates the website row (status/pages_count/error/extraction_warning).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.crawl import knowledge
from app.security import get_current_user

router = APIRouter(prefix="/api/websites", tags=["websites"])


class WebsiteCreate(BaseModel):
    url: str
    project_id: int | None = None


def _owned_website(website_id: int, user) -> dict:
    """Fetch a website and enforce ownership: another user's website is
    indistinguishable from a missing one (404), per app convention."""
    site = knowledge.get_website_status(website_id)
    if site is None or site.get("user_id") != user["id"]:
        raise HTTPException(status_code=404, detail="website not found")
    return site


def _queued_response(site: dict, task_id: int) -> dict:
    return {
        "website": site,
        "task_id": task_id,
        "status": "queued",
        "index": {"website_id": site["id"], "status": "queued", "task_id": task_id},
    }


@router.post("")
def create_website(body: WebsiteCreate, user=Depends(get_current_user)):
    if not body.url.strip():
        raise HTTPException(status_code=422, detail="url is required")
    if body.project_id is not None:
        # The linked project must exist and belong to the caller (Flow-5).
        from app.db import get_conn
        with get_conn() as conn:
            owned = conn.execute(
                "SELECT id FROM projects WHERE id = ? AND user_id = ?",
                (body.project_id, user["id"]),
            ).fetchone()
        if owned is None:
            raise HTTPException(status_code=422, detail="project not found")
    site = knowledge.create_website(user["id"], body.url.strip(),
                                    project_id=body.project_id)
    task_id = knowledge.enqueue_website_index(
        site["id"], user_id=user["id"], project_id=body.project_id)
    return _queued_response(knowledge.get_website_status(site["id"]), task_id)


@router.get("")
def list_websites(user=Depends(get_current_user)):
    return {"websites": knowledge.list_websites(user["id"])}


@router.get("/{website_id}")
def website_status(website_id: int, user=Depends(get_current_user)):
    return {"website": _owned_website(website_id, user)}


@router.post("/{website_id}/reindex")
def reindex_website(website_id: int, user=Depends(get_current_user)):
    site = _owned_website(website_id, user)
    task_id = knowledge.enqueue_website_index(site["id"], user_id=user["id"])
    return _queued_response(knowledge.get_website_status(site["id"]), task_id)

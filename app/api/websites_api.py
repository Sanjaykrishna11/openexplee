"""Websites API (Lane 4): /api/websites — create+index, list, status, reindex.
All routes require auth via app.security.get_current_user."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.crawl import knowledge
from app.security import get_current_user

router = APIRouter(prefix="/api/websites", tags=["websites"])


class WebsiteCreate(BaseModel):
    url: str


@router.post("")
def create_website(body: WebsiteCreate, user=Depends(get_current_user)):
    if not body.url.strip():
        raise HTTPException(status_code=422, detail="url is required")
    site = knowledge.create_website(user["id"], body.url.strip())
    result = knowledge.index_website(site["id"])
    return {"website": knowledge.get_website_status(site["id"]), "index": result}


@router.get("")
def list_websites(user=Depends(get_current_user)):
    return {"websites": knowledge.list_websites(user["id"])}


@router.get("/{website_id}")
def website_status(website_id: int, user=Depends(get_current_user)):
    site = knowledge.get_website_status(website_id)
    if site is None:
        raise HTTPException(status_code=404, detail="website not found")
    return {"website": site}


@router.post("/{website_id}/reindex")
def reindex_website(website_id: int, user=Depends(get_current_user)):
    if knowledge.get_website_status(website_id) is None:
        raise HTTPException(status_code=404, detail="website not found")
    result = knowledge.index_website(website_id)
    return {"website": knowledge.get_website_status(website_id), "index": result}

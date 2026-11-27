"""Memory + contacts API (Lane 2). All routes require auth."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.db import get_conn
from app.memory import service
from app.memory.store import SCOPES, MemoryStore
from app.security import get_current_user

router = APIRouter(tags=["memory"])
store = MemoryStore()


def _audit(user, action: str, detail: str) -> None:
    try:
        from app.audit import log

        user_id = user["id"] if isinstance(user, dict) else getattr(user, "id", None)
        if user_id is None:
            try:
                user_id = user["id"]
            except Exception:
                user_id = None
        log(user_id, action, detail)
    except Exception:
        pass


class MemoryIn(BaseModel):
    scope: str
    owner: str = ""
    agent: str = ""
    kind: str = "note"
    title: str
    content: str
    source: str = ""
    expires_at: str | None = None


class MemoryUpdate(BaseModel):
    scope: str | None = None
    owner: str | None = None
    agent: str | None = None
    kind: str | None = None
    title: str | None = None
    content: str | None = None
    source: str | None = None
    expires_at: str | None = None


class SummarizeIn(BaseModel):
    scope: str
    owner: str = ""


class ContactIn(BaseModel):
    name: str = ""
    email: str = ""
    company: str = ""
    role: str = ""
    notes: str = ""


# ------------------------------------------------------------------ memories
@router.post("/api/memory")
def create_memory(body: MemoryIn, user=Depends(get_current_user)):
    if body.scope not in SCOPES:
        raise HTTPException(status_code=422, detail=f"unknown scope: {body.scope}")
    memory_id = store.add(
        scope=body.scope,
        owner=body.owner,
        agent=body.agent,
        kind=body.kind,
        title=body.title,
        content=body.content,
        source=body.source,
        expires_at=body.expires_at,
    )
    _audit(user, "memory.create", f"memory {memory_id} scope={body.scope}")
    return store.get(memory_id)


@router.get("/api/memory")
def list_memories(
    q: str | None = Query(default=None),
    scope: str | None = None,
    owner: str | None = None,
    agent: str | None = None,
    kind: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user=Depends(get_current_user),
):
    if q:
        hits = store.search(q, scope=scope, limit=limit)
        return {"items": hits, "total": len(hits)}
    return store.list(scope=scope, owner=owner, agent=agent, kind=kind,
                      limit=limit, offset=offset)


@router.get("/api/memory/stats")
def memory_stats(user=Depends(get_current_user)):
    return store.stats()


@router.post("/api/memory/summarize")
def summarize_memory(body: SummarizeIn, user=Depends(get_current_user)):
    if body.scope not in SCOPES:
        raise HTTPException(status_code=422, detail=f"unknown scope: {body.scope}")
    result = store.summarize_scope(body.scope, body.owner)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"no memories to summarize for scope={body.scope} owner={body.owner}",
        )
    _audit(user, "memory.summarize", f"scope={body.scope} owner={body.owner}")
    return result


@router.get("/api/memory/{memory_id}")
def get_memory(memory_id: int, user=Depends(get_current_user)):
    memory = store.get(memory_id)
    if memory is None:
        raise HTTPException(status_code=404, detail="memory not found")
    return memory


@router.put("/api/memory/{memory_id}")
def update_memory(memory_id: int, body: MemoryUpdate, user=Depends(get_current_user)):
    try:
        updated = store.update(memory_id, **body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="memory not found")
    return updated


@router.delete("/api/memory/{memory_id}")
def delete_memory(memory_id: int, user=Depends(get_current_user)):
    if not store.delete(memory_id):
        raise HTTPException(status_code=404, detail="memory not found")
    _audit(user, "memory.delete", f"memory {memory_id}")
    return {"deleted": True, "id": memory_id}


# ------------------------------------------------------------------ contacts
@router.get("/api/contacts")
def list_contacts(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user=Depends(get_current_user),
):
    with get_conn() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM contacts").fetchone()["c"]
        rows = conn.execute(
            "SELECT * FROM contacts ORDER BY updated_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return {"items": [dict(r) for r in rows], "total": int(total)}


@router.post("/api/contacts")
def upsert_contact(body: ContactIn, user=Depends(get_current_user)):
    if not body.name and not body.email:
        raise HTTPException(status_code=422, detail="name or email is required")
    contact_id = service.save_contact_memory(body.model_dump())
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
    _audit(user, "contact.upsert", f"contact {contact_id}")
    return dict(row)


@router.delete("/api/contacts/{contact_id}")
def delete_contact(contact_id: int, user=Depends(get_current_user)):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
        conn.commit()
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="contact not found")
    _audit(user, "contact.delete", f"contact {contact_id}")
    return {"deleted": True, "id": contact_id}

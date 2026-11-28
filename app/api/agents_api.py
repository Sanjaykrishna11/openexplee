"""Agents + tasks API (Lane 2). All routes require auth."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.agents import runner, tasks as task_store
from app.agents.definitions import get_agent, list_agents, seed_agent_configs, update_agent
from app.db import get_conn
from app.security import get_current_user

router = APIRouter(tags=["agents"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentUpdate(BaseModel):
    role: str | None = None
    instructions: str | None = None
    tools: list[str] | None = None
    enabled: bool | None = None
    provider_pref: str | None = None


class ChatIn(BaseModel):
    message: str
    session_id: int | None = None
    project_id: int | None = None
    segment_id: int | None = None
    title: str | None = None
    run_async: bool = False


class TaskIn(BaseModel):
    agent: str
    kind: str
    title: str
    payload: dict = {}
    priority: int = 5
    run_at: str | None = None


# -------------------------------------------------------------------- agents
@router.get("/api/agents")
def get_agents(user=Depends(get_current_user)):
    seed_agent_configs()
    return {"items": list_agents()}


@router.put("/api/agents/{name}")
def put_agent(name: str, body: AgentUpdate, user=Depends(get_current_user)):
    updated = update_agent(name, **body.model_dump(exclude_unset=True))
    if updated is None:
        raise HTTPException(status_code=404, detail=f"agent not found: {name}")
    return updated


@router.post("/api/agents/{name}/chat")
def agent_chat_endpoint(name: str, body: ChatIn, user=Depends(get_current_user)):
    cfg = get_agent(name)
    if cfg is None:
        seed_agent_configs()
        cfg = get_agent(name)
    if cfg is None:
        raise HTTPException(status_code=404, detail=f"agent not found: {name}")
    if not cfg.get("enabled", 1):
        raise HTTPException(status_code=403, detail=f"agent {name} is disabled")
    if not body.message.strip():
        raise HTTPException(status_code=422, detail="message is required")

    session_id = body.session_id
    # Optional project context: create a chat session when a project is given.
    if body.project_id is not None and session_id is None:
        with get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO chat_sessions (project_id, segment_id, title, created_at) "
                "VALUES (?, ?, ?, ?)",
                (
                    body.project_id,
                    body.segment_id,
                    body.title or f"Chat with {name}",
                    _now(),
                ),
            )
            conn.commit()
            session_id = int(cur.lastrowid)

    if body.run_async:
        task_id = task_store.create_task(
            agent=name,
            kind="chat",
            title=f"Chat with {name}",
            payload={"message": body.message, "session_id": session_id},
        )
        return {"task_id": task_id, "session_id": session_id, "status": "queued"}

    payload: dict = {"message": body.message}
    if session_id is not None:
        payload["session_id"] = session_id
    task = {"id": 0, "agent": name, "kind": "chat", "payload": payload}
    try:
        result = runner._handle_chat(task)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"chat failed: {exc}") from exc
    return {"reply": result.get("reply", ""), "session_id": session_id, "agent": name}


# --------------------------------------------------------------------- tasks
@router.get("/api/tasks")
def get_tasks(
    agent: str | None = None,
    kind: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user=Depends(get_current_user),
):
    return task_store.list_tasks(agent=agent, kind=kind, status=status,
                                 limit=limit, offset=offset)


@router.post("/api/tasks")
def create_task_endpoint(body: TaskIn, user=Depends(get_current_user)):
    if get_agent(body.agent) is None:
        seed_agent_configs()
        if get_agent(body.agent) is None:
            raise HTTPException(status_code=422, detail=f"unknown agent: {body.agent}")
    task_id = task_store.create_task(
        agent=body.agent,
        kind=body.kind,
        title=body.title,
        payload=body.payload,
        priority=body.priority,
        run_at=body.run_at,
    )
    return task_store.get_task(task_id)


@router.get("/api/tasks/{task_id}")
def get_task_endpoint(task_id: int, user=Depends(get_current_user)):
    task = task_store.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    task["logs"] = task_store.get_task_logs(task_id)
    return task


@router.get("/api/tasks/{task_id}/logs")
def get_task_logs_endpoint(task_id: int, user=Depends(get_current_user)):
    if task_store.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task not found")
    return {"logs": task_store.get_task_logs(task_id)}


@router.post("/api/tasks/{task_id}/cancel")
def cancel_task_endpoint(task_id: int, user=Depends(get_current_user)):
    task = task_store.cancel_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return task


@router.post("/api/tasks/{task_id}/run")
def run_task_endpoint(task_id: int, user=Depends(get_current_user)):
    if task_store.get_task(task_id) is None:
        raise HTTPException(status_code=404, detail="task not found")
    return runner.run_task_now(task_id)

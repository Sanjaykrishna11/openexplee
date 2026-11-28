"""Tools Directory API — serves the static catalog in app/tools_catalog/data.json.

Routes (auth required):
- GET /api/tools            list, with ?category=&status=&q= filters
- GET /api/tools/meta       categories + counts (declared before /{tool_id})
- GET /api/tools/{tool_id}  single entry or 404
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..security import get_current_user

router = APIRouter(prefix="/api/tools", tags=["tools"])

_DATA_PATH = Path(__file__).resolve().parent.parent / "tools_catalog" / "data.json"


@lru_cache(maxsize=1)
def _load_catalog() -> dict:
    try:
        return json.loads(_DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"meta": {}, "tools": []}


def _tools() -> list[dict]:
    return _load_catalog().get("tools", [])


@router.get("")
def list_tools(
    request: Request,
    category: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    _user=Depends(get_current_user),
):
    items = _tools()
    if category:
        items = [t for t in items if t.get("category") == category]
    if status:
        items = [t for t in items if t.get("integration_status") == status]
    if q:
        needle = q.lower()
        items = [
            t for t in items
            if needle in " ".join(
                str(t.get(f) or "") for f in ("id", "name", "description", "use_case", "category")
            ).lower()
        ]
    return {"tools": items, "count": len(items)}


@router.get("/meta")
def tools_meta(request: Request, _user=Depends(get_current_user)):
    items = _tools()
    categories: dict[str, int] = {}
    statuses: dict[str, int] = {}
    for t in items:
        categories[t.get("category")] = categories.get(t.get("category"), 0) + 1
        statuses[t.get("integration_status")] = statuses.get(t.get("integration_status"), 0) + 1
    return {
        "total": len(items),
        "categories": categories,
        "statuses": statuses,
        "catalog_meta": _load_catalog().get("meta", {}),
    }


@router.get("/{tool_id}")
def get_tool(tool_id: str, request: Request, _user=Depends(get_current_user)):
    for t in _tools():
        if t.get("id") == tool_id:
            return t
    raise HTTPException(status_code=404, detail=f"Tool '{tool_id}' not found in catalog")


# ------------------------------------------------------------------- install
# Manual-only tools: no honest one-click install exists, so the endpoint
# says so plainly instead of faking one.
_MANUAL_TOOLS: dict[str, str] = {
    "gosom-google-maps-scraper": (
        "gosom is a Go binary (or Docker image) — it cannot be pip-installed. "
        "Download the binary for your OS from the GitHub releases page, or run "
        "the Docker image, on your own PC; it then serves its API locally "
        "(default http://localhost:8080) and OpenExplee detects it."),
    "gosom": (
        "gosom is a Go binary (or Docker image) — it cannot be pip-installed. "
        "Download the binary for your OS from the GitHub releases page, or run "
        "the Docker image, on your own PC; it then serves its API locally "
        "(default http://localhost:8080) and OpenExplee detects it."),
    "agent-reach": (
        "Agent Reach is installed from its GitHub repository only — follow "
        "the install instructions there. Do NOT pip install 'agent-reach': "
        "the PyPI package of that name is squatted and is not this project."),
}

# tool_id -> (pip package, importable module used for the already-installed
# check)
_PIP_TOOLS: dict[str, tuple[str, str]] = {
    "jobspy": ("python-jobspy", "jobspy"),
    "theharvester": ("theHarvester", "theHarvester"),
}


def _run_tool_install_task(task_id: int, tool_id: str, package: str) -> None:
    """Background pip install driving the task row (mirrors
    connect_api._run_install_task). Only the command line and output tail
    are logged — install commands carry no secrets."""
    from ..agents import tasks as task_store

    task_store.mark_running(task_id)
    cmd = [sys.executable, "-m", "pip", "install", package]
    try:
        task_store.log_task(task_id, "info", "Running: " + " ".join(cmd))
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        tail = ((proc.stdout or "") + (proc.stderr or "")).strip()[-500:]
        if tail:
            task_store.log_task(task_id, "info", tail)
        if proc.returncode != 0:
            raise RuntimeError(f"pip install exited {proc.returncode}")
        task_store.complete_task(task_id, {"tool_id": tool_id, "package": package,
                                          "installed": True})
    except Exception as exc:  # noqa: BLE001 - failure is task data
        task_store.fail_task(task_id, f"{type(exc).__name__}: {exc}"[:500])


@router.post("/{tool_id}/install")
def install_tool(tool_id: str, request: Request, _user=Depends(get_current_user)):
    tool = None
    for t in _tools():
        if t.get("id") == tool_id:
            tool = t
            break
    if tool is None:
        raise HTTPException(status_code=404,
                            detail=f"Tool '{tool_id}' not found in catalog")
    if tool.get("integration_status") != "installable":
        raise HTTPException(
            status_code=400,
            detail=f"Tool '{tool_id}' is not installable "
                   f"(status: {tool.get('integration_status')})")
    if tool_id in _MANUAL_TOOLS:
        return {"ok": False, "manual": True, "message": _MANUAL_TOOLS[tool_id],
                "url": tool.get("github") or tool.get("website")}
    if tool_id not in _PIP_TOOLS:
        return {"ok": False, "manual": True,
                "message": tool.get("install_requirements") or
                           "Install this tool manually, then Refresh.",
                "url": tool.get("github") or tool.get("website")}
    package, module = _PIP_TOOLS[tool_id]
    try:
        already = importlib.util.find_spec(module) is not None
    except Exception:  # noqa: BLE001
        already = False
    if already:
        return {"ok": True, "already_installed": True,
                "message": f"{tool.get('name') or tool_id} is already installed."}
    from ..agents import tasks as task_store

    task_id = task_store.create_task(
        agent="system", kind="tool_install",
        title=f"Install {tool.get('name') or tool_id}",
        payload={"tool_id": tool_id, "package": package})
    threading.Thread(target=_run_tool_install_task,
                     args=(task_id, tool_id, package),
                     name=f"openexplee-tool-install-{tool_id}",
                     daemon=True).start()
    return {"ok": True, "task_id": task_id,
            "message": f"Install started — watch task #{task_id}"}

"""Tools Directory API — serves the static catalog in app/tools_catalog/data.json.

Routes (auth required):
- GET /api/tools            list, with ?category=&status=&q= filters
- GET /api/tools/meta       categories + counts (declared before /{tool_id})
- GET /api/tools/{tool_id}  single entry or 404
"""
from __future__ import annotations

import json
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

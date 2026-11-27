"""System routes: health, stats, audit trail, engine status."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..db import get_conn
from ..providers import registry
from ..providers.cli_bridge import status as cli_status
from ..security import get_current_user

router = APIRouter(prefix="/api/system", tags=["system"])


def _count(conn, table: str) -> int:
    try:
        return conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]
    except Exception:
        return 0


@router.get("/health")
def health():
    db_ok = False
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1").fetchone()
        db_ok = True
    except Exception:
        db_ok = False
    try:
        provider_name = registry.get_provider().name
    except Exception:
        provider_name = "unknown"
    return {"status": "ok" if db_ok else "degraded", "db_ok": db_ok,
            "provider": provider_name}


@router.get("/stats")
def stats(user=Depends(get_current_user)):
    with get_conn() as conn:
        return {
            "users": _count(conn, "users"),
            "projects": _count(conn, "projects"),
            "leads": _count(conn, "leads"),
            "tasks": _count(conn, "tasks"),
            "memories": _count(conn, "memories"),
            "emails": _count(conn, "email_messages"),
        }


@router.get("/audit")
def audit_list(limit: int = 50, user=Depends(get_current_user)):
    limit = max(1, min(int(limit or 50), 500))
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, user_id, action, detail, created_at FROM audit_log "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return {"audit": [dict(r) for r in rows]}


@router.get("/engine-status")
def engine_status(user=Depends(get_current_user)):
    prefs = registry.get_engine_prefs()
    return {
        "provider": registry.get_provider().name,
        "priority": prefs["priority"],
        "use_cli": prefs["use_cli"],
        "cli": cli_status(),
        "ollama_reachable": registry.ollama_reachable(),
        "scheduler": {
            "running": False,
            "note": "Scheduler is started by app.agents.scheduler when Lane 2 "
                    "is present; see /api/system/health for core status.",
        },
    }

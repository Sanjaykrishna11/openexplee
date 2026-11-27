"""OpenExplee FastAPI application.

Boots the DB, mounts every lane's router (missing lanes log a warning and are
skipped), tries to start the agents scheduler, and serves the vanilla-JS
frontend from frontend/ at / when it exists. Same-origin only: no CORS.
"""
from __future__ import annotations

import importlib
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .db import init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("openexplee")

ROUTER_MODULES = [
    "app.api.auth",
    "app.api.settings_api",
    "app.api.system",
    "app.api.memory_api",
    "app.api.agents_api",
    "app.api.email_api",
    "app.api.gtm_api",
    "app.api.websites_api",
    "app.api.tools_api",
    "app.api.diagnostics_api",
    "app.api.connect_api",
]

app = FastAPI(title="OpenExplee", version="0.1.0")


@app.on_event("startup")
def _startup() -> None:
    init_db()
    logger.info("OpenExplee database ready")
    # Seed default agent configs (Lane 2) — also repairs rows seeded with
    # empty tool lists. Idempotent.
    try:
        from app.agents.definitions import seed_agent_configs

        seed_agent_configs()
    except Exception as exc:  # never break boot
        logger.warning("Agent config seeding skipped: %s", exc)
    # Background task worker (Lane 2). Skipped under pytest so tests stay
    # deterministic (they run tasks synchronously via run_task_now).
    import sys

    if "pytest" not in sys.modules:
        try:
            from app.agents import runner as agents_runner

            start_worker = getattr(agents_runner, "start_worker", None)
            if callable(start_worker):
                start_worker()
                logger.info("Agents task worker started")
        except Exception as exc:  # never break boot
            logger.warning("Agents task worker failed to start: %s", exc)
    # Agents scheduler (Lane 2) — optional; the app must boot without it.
    try:
        from app.agents import scheduler as agents_scheduler

        start = getattr(agents_scheduler, "start_scheduler", None)
        if callable(start):
            start()
            logger.info("Agents scheduler started")
        else:
            logger.info("Agents scheduler module present but has no start_scheduler()")
    except ImportError:
        logger.info("Agents scheduler not present (Lane 2 not built yet); skipping")
    except Exception as exc:  # never let the scheduler break boot
        logger.warning("Agents scheduler failed to start: %s", exc)
    # Doctor auto-fix (Lane C): if enabled (default ON), run checks in a
    # background thread and apply the safe fixes. Never blocks or breaks
    # startup; skipped under pytest like the worker above.
    if "pytest" not in sys.modules:
        try:
            import threading

            from app.diagnostics.fixes import run_startup_autofix

            threading.Thread(
                target=run_startup_autofix,
                name="openexplee-doctor-autofix", daemon=True).start()
            logger.info("Doctor startup auto-fix scheduled")
        except Exception as exc:  # never break boot
            logger.warning("Doctor startup auto-fix skipped: %s", exc)


for module_name in ROUTER_MODULES:
    try:
        module = importlib.import_module(module_name)
        router = getattr(module, "router", None)
        if router is not None:
            app.include_router(router)
            logger.info("Mounted router %s", module_name)
        else:
            logger.warning("Module %s has no `router`; skipped", module_name)
    except ImportError as exc:
        logger.warning("Router %s not available yet (%s); skipped", module_name, exc)
    except Exception as exc:
        logger.warning("Router %s failed to mount: %s", module_name, exc)

_frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if _frontend_dir.is_dir() and any(_frontend_dir.iterdir()):
    app.mount("/", StaticFiles(directory=str(_frontend_dir), html=True),
              name="frontend")
    logger.info("Serving frontend from %s", _frontend_dir)
else:
    logger.info("No frontend/ build present yet; API-only mode")

    @app.get("/")
    def _root():
        return {"name": "OpenExplee", "status": "api-only",
                "docs": "/docs", "health": "/api/system/health"}

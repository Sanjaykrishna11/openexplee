"""OpenExplee FastAPI application.

Boots the DB, mounts every lane's router (missing lanes log a warning and are
skipped), tries to start the agents scheduler, and serves the vanilla-JS
frontend from frontend/ at / when it exists. Same-origin only: no CORS.
"""
from __future__ import annotations

import importlib
import logging
import threading
from contextlib import asynccontextmanager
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

def _prewarm_provider_status() -> None:
    """Thread target: compute the provider status snapshot once so the
    first Connect/Models page load is served from warm caches (the full
    --version probes on Windows measured ~20s cold). Swallows/logs every
    failure — a failed pre-warm only means a slower first page load."""
    try:
        from app.providers import registry

        summary = registry.prewarm_provider_status()
        logger.info("Provider status pre-warm complete: %s", summary)
    except Exception as exc:  # never break startup
        logger.warning("Provider status pre-warm failed: %s", exc)


def start_provider_prewarm() -> threading.Thread:
    """Spawn the provider pre-warm daemon thread (cheap, idempotent —
    the snapshot is cache writes only). Returns the started thread."""
    thread = threading.Thread(target=_prewarm_provider_status,
                              name="openexplee-provider-prewarm",
                              daemon=True)
    thread.start()
    return thread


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
    # background thread and apply the safe fixes. DELAYED ~4s after boot so
    # it never competes with startup writes or the first requests. Never
    # blocks or breaks startup; skipped under pytest like the worker above.
    if "pytest" not in sys.modules:
        try:
            from app.diagnostics.fixes import run_startup_autofix

            timer = threading.Timer(4.0, run_startup_autofix)
            timer.name = "openexplee-doctor-autofix"
            timer.daemon = True
            timer.start()
            logger.info("Doctor startup auto-fix scheduled (delayed 4s)")
        except Exception as exc:  # never break boot
            logger.warning("Doctor startup auto-fix skipped: %s", exc)
    # Provider status pre-warm: a daemon thread computes the full status
    # snapshot (real --version probes + local-server probes) in the
    # background so the first #/models visit hits warm caches instead of
    # paying ~20s of cold probing on Windows. Never blocks startup;
    # skipped under pytest like the worker/autofix above (tests call
    # start_provider_prewarm() directly when they want it).
    if "pytest" not in sys.modules:
        try:
            start_provider_prewarm()
            logger.info("Provider status pre-warm started (background)")
        except Exception as exc:  # never break boot
            logger.warning("Provider status pre-warm skipped: %s", exc)


def _shutdown() -> None:
    """Stop background work gracefully: task worker, then scheduler."""
    try:
        from app.agents import runner as agents_runner

        stop_worker = getattr(agents_runner, "stop_worker", None)
        if callable(stop_worker):
            stop_worker()
            logger.info("Agents task worker stopped")
    except Exception as exc:  # never break shutdown
        logger.warning("Agents task worker stop failed: %s", exc)
    try:
        from app.agents import scheduler as agents_scheduler

        shutdown = getattr(agents_scheduler, "shutdown_scheduler", None)
        if callable(shutdown):
            shutdown()
            logger.info("Agents scheduler stopped")
    except Exception as exc:  # never break shutdown
        logger.warning("Agents scheduler stop failed: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _startup()
    try:
        yield
    finally:
        _shutdown()


app = FastAPI(title="OpenExplee", version="0.1.0", lifespan=lifespan)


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

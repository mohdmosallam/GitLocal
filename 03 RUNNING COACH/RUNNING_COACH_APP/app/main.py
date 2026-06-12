"""
FastAPI application factory, lifespan, route mounts, static mount.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import ensure_data_dir
from app.db import init_db

log = logging.getLogger(__name__)

_scheduler_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: init DB, seed, start scheduler. Shutdown: cancel scheduler."""
    global _scheduler_task

    ensure_data_dir()
    init_db()

    # Seed reference data
    from app.db import get_db
    from app import seed
    with get_db() as conn:
        seed.run(conn)

    # Start scheduler (runs startup sync + daily 05:00 Qatar)
    from app.services.scheduler import scheduler_loop
    _scheduler_task = asyncio.create_task(scheduler_loop())

    yield

    # Shutdown
    if _scheduler_task and not _scheduler_task.done():
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="AI Running Coach",
    version="1.0.0",
    lifespan=lifespan,
)


# ── Global exception handler → uniform error envelope ─────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    log.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL",
                "message": "An unexpected error occurred.",
                "detail": {"type": type(exc).__name__, "msg": str(exc)[:200]},
            }
        },
    )


# ── API routers ────────────────────────────────────────────────────────────────
from app.routes.sync import router as sync_router
from app.routes.upload import router as upload_router
from app.routes.activities import router as activities_router
from app.routes.dashboard import router as dashboard_router
from app.routes.plan import router as plan_router
from app.routes.weight import router as weight_router
from app.routes.coach import router as coach_router

app.include_router(sync_router)
app.include_router(upload_router)
app.include_router(activities_router)
app.include_router(dashboard_router)
app.include_router(plan_router)
app.include_router(weight_router)
app.include_router(coach_router)


# ── Static files (frontend) — mounted LAST so /api routes take priority ────────
_STATIC_DIR = Path(__file__).parent / "static"
if _STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_STATIC_DIR), html=True), name="static")

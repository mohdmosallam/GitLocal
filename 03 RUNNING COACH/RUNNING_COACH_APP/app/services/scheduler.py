"""
Asyncio scheduler: runs sync daily at 05:00 Asia/Qatar (02:00 UTC).
Also fires a startup sync. Integrated via FastAPI lifespan.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

log = logging.getLogger(__name__)

# Asia/Qatar = UTC+3 (no DST)
_QAT_OFFSET = timedelta(hours=3)
_SYNC_HOUR_LOCAL = 5  # 05:00 local


def _next_sync_utc() -> datetime:
    """Compute the next 05:00 Qatar time as UTC datetime."""
    now_utc = datetime.now(timezone.utc)
    # Current local time
    now_local = now_utc + _QAT_OFFSET
    # Next 05:00 local
    target_local = now_local.replace(hour=_SYNC_HOUR_LOCAL, minute=0, second=0, microsecond=0)
    if target_local <= now_local:
        target_local += timedelta(days=1)
    # Convert back to UTC (naive)
    target_utc = target_local - _QAT_OFFSET
    return target_utc.replace(tzinfo=timezone.utc)


async def _sync_job() -> None:
    """Run a single sync job (trigger=scheduled). Never raises."""
    try:
        from app.services.garmin_sync import run_sync
        await asyncio.get_event_loop().run_in_executor(None, run_sync, "scheduled")
        log.info("Scheduled sync completed.")
    except Exception as e:
        log.error("Scheduled sync error: %s", e)


async def scheduler_loop() -> None:
    """
    Main scheduler loop. Runs startup sync, then sleeps until 05:00 Qatar daily.
    Cancelled cleanly on shutdown.
    """
    # Startup sync
    try:
        from app.services.garmin_sync import run_sync
        await asyncio.get_event_loop().run_in_executor(None, run_sync, "startup")
        log.info("Startup sync completed.")
    except Exception as e:
        log.error("Startup sync error: %s", e)

    while True:
        try:
            next_run = _next_sync_utc()
            now = datetime.now(timezone.utc)
            delta = (next_run - now).total_seconds()
            log.info("Next scheduled sync in %.0f seconds (at %s UTC).", delta, next_run)
            await asyncio.sleep(max(0, delta))
            await _sync_job()
        except asyncio.CancelledError:
            log.info("Scheduler cancelled.")
            return
        except Exception as e:
            log.error("Scheduler loop error: %s — retrying next cycle.", e)
            # Prevent tight loop
            await asyncio.sleep(60)

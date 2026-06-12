"""
/api/coach/* routes.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.db import get_db
from app.services.coach_notes import per_session_note, weekly_summary

router = APIRouter(prefix="/api/coach", tags=["coach"])


def _iso_week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _current_week_start() -> date:
    """Current local week start (Monday) in Asia/Qatar."""
    from datetime import timezone
    from datetime import datetime
    now = datetime.now(timezone.utc) + timedelta(hours=3)
    return _iso_week_start(now.date())


@router.get("/notes")
def get_coach_notes(activity_id: int = Query(...)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM activities WHERE id=?", (activity_id,)
        ).fetchone()
        if row is None:
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "NOT_FOUND",
                                   "message": "Activity not found.", "detail": {}}},
            )

        act = dict(row)
        laps = [dict(r) for r in conn.execute(
            "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index", (activity_id,)
        ).fetchall()]

        # Find last similar
        dist = act["distance_km"]
        low, high = dist * 0.75, dist * 1.25
        prior_row = conn.execute(
            """
            SELECT * FROM activities
            WHERE id < ? AND activity_type=?
              AND distance_km BETWEEN ? AND ?
            ORDER BY start_date_local DESC, start_time_utc DESC LIMIT 1
            """,
            (activity_id, act["activity_type"], low, high),
        ).fetchone()
        prior = dict(prior_row) if prior_row else None
        prior_laps = []
        if prior:
            prior_laps = [dict(r) for r in conn.execute(
                "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index", (prior["id"],)
            ).fetchall()]

    return per_session_note(act, laps, prior, prior_laps)


@router.get("/weekly")
def get_weekly_coach(week_start: Optional[str] = Query(None)):
    if week_start:
        try:
            ws = date.fromisoformat(week_start)
        except ValueError:
            return JSONResponse(
                status_code=400,
                content={"error": {"code": "VALIDATION",
                                   "message": "week_start must be YYYY-MM-DD.", "detail": {}}},
            )
    else:
        ws = _current_week_start()

    week_end = ws + timedelta(days=6)
    prior_start = ws - timedelta(days=7)
    prior_end = ws - timedelta(days=1)

    with get_db() as conn:
        week_acts = [dict(r) for r in conn.execute(
            "SELECT * FROM activities WHERE start_date_local BETWEEN ? AND ? "
            "ORDER BY start_date_local ASC",
            (ws.strftime("%Y-%m-%d"), week_end.strftime("%Y-%m-%d")),
        ).fetchall()]

        prior_acts = [dict(r) for r in conn.execute(
            "SELECT * FROM activities WHERE start_date_local BETWEEN ? AND ? "
            "ORDER BY start_date_local ASC",
            (prior_start.strftime("%Y-%m-%d"), prior_end.strftime("%Y-%m-%d")),
        ).fetchall()]

    return weekly_summary(ws, week_acts, prior_acts)

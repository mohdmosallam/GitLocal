"""
/api/dashboard/* routes.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.db import get_db
from app.services.riegel import moving_average, project_activity

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

MARATHON_KM = 42.195
HALF_KM = 21.0975
MARATHON_GOAL_SEC = 12300
HALF_GOAL_LINE_SEC = 5897


def _iso_week_start(d: date) -> date:
    """Monday of the ISO week containing d."""
    return d - timedelta(days=d.weekday())


@router.get("/projection")
def get_projection(race: str = Query("marathon")):
    if race not in ("marathon", "half"):
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "VALIDATION",
                               "message": "race must be 'marathon' or 'half'", "detail": {}}},
        )

    target_km = MARATHON_KM if race == "marathon" else HALF_KM
    goal_sec = MARATHON_GOAL_SEC if race == "marathon" else HALF_GOAL_LINE_SEC
    stretch_sec = 11700 if race == "marathon" else None  # half stretch not in spec

    with get_db() as conn:
        settings = conn.execute("SELECT * FROM settings WHERE id=1").fetchone()
        if settings:
            goal_sec_settings = settings["goal_target_sec"] if race == "marathon" else HALF_GOAL_LINE_SEC
            stretch_sec = settings["goal_stretch_sec"] if race == "marathon" else stretch_sec
        else:
            goal_sec_settings = goal_sec

        # Get all quality activities ordered by date
        acts = conn.execute(
            """
            SELECT * FROM activities
            WHERE is_quality=1
            ORDER BY start_date_local ASC, start_time_utc ASC
            """
        ).fetchall()

        points = []
        for act in acts:
            act_dict = dict(act)
            laps = [dict(r) for r in conn.execute(
                "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index",
                (act_dict["id"],)
            ).fetchall()]
            pt = project_activity(act_dict, laps, target_km)
            if pt:
                points.append(pt)

        trend = moving_average(points) if points else []

        glide = conn.execute(
            "SELECT point_date, target_sec FROM glide_path WHERE race=? ORDER BY point_date ASC",
            (race,)
        ).fetchall()
        glide_path = [{"date": r["point_date"], "target_sec": r["target_sec"]} for r in glide]

    return {
        "race": race,
        "target_distance_km": target_km,
        "goal_sec": goal_sec_settings if race == "marathon" else HALF_GOAL_LINE_SEC,
        "stretch_sec": stretch_sec,
        "points": points,
        "trend": trend,
        "glide_path": glide_path,
        "goal_line_sec": goal_sec_settings if race == "marathon" else HALF_GOAL_LINE_SEC,
    }


@router.put("/projection/glide")
def update_glide(body: dict):
    race = body.get("race")
    pts = body.get("points", [])

    if race not in ("marathon", "half"):
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "VALIDATION",
                               "message": "race must be 'marathon' or 'half'", "detail": {}}},
        )
    if len(pts) < 2:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "VALIDATION",
                               "message": "Minimum 2 glide path points required.", "detail": {}}},
        )
    # Validate ascending dates and positive target_sec
    dates = [p.get("point_date") for p in pts]
    if dates != sorted(dates):
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "VALIDATION",
                               "message": "Glide path dates must be ascending.", "detail": {}}},
        )
    for p in pts:
        if (p.get("target_sec") or 0) <= 0:
            return JSONResponse(
                status_code=400,
                content={"error": {"code": "VALIDATION",
                                   "message": "target_sec must be > 0.", "detail": {}}},
            )

    with get_db() as conn:
        conn.execute("DELETE FROM glide_path WHERE race=?", (race,))
        for p in pts:
            conn.execute(
                "INSERT INTO glide_path (race, point_date, target_sec) VALUES (?,?,?)",
                (race, p["point_date"], p["target_sec"]),
            )
        stored = conn.execute(
            "SELECT point_date, target_sec FROM glide_path WHERE race=? ORDER BY point_date",
            (race,)
        ).fetchall()

    return {"race": race, "points": [dict(r) for r in stored]}


@router.get("/weekly")
def get_weekly():
    with get_db() as conn:
        acts = conn.execute(
            "SELECT start_date_local, distance_km FROM activities ORDER BY start_date_local ASC"
        ).fetchall()

        phases = conn.execute(
            "SELECT name, start_date, end_date, weekly_min_km, weekly_max_km FROM plan_phases "
            "ORDER BY sort_order"
        ).fetchall()

        if not acts:
            return {"weeks": []}

        # Group by ISO week
        from collections import defaultdict
        week_totals: dict[str, float] = defaultdict(float)
        for act in acts:
            d = date.fromisoformat(act["start_date_local"])
            ws = _iso_week_start(d).strftime("%Y-%m-%d")
            week_totals[ws] += act["distance_km"] or 0.0

        weeks_sorted = sorted(week_totals.keys())

        def _phase_for_week(ws: str) -> Optional[dict]:
            for ph in phases:
                if ph["start_date"] <= ws <= ph["end_date"]:
                    return dict(ph)
            return None

        result = []
        for ws in weeks_sorted:
            ph = _phase_for_week(ws)
            result.append({
                "week_start": ws,
                "actual_km": round(week_totals[ws], 2),
                "planned_min_km": ph["weekly_min_km"] if ph else None,
                "planned_max_km": ph["weekly_max_km"] if ph else None,
                "phase": ph["name"] if ph else None,
            })

        return {"weeks": result}


@router.get("/efficiency")
def get_efficiency():
    """Pace at HR 150–160 over time."""
    with get_db() as conn:
        acts = conn.execute(
            "SELECT * FROM activities ORDER BY start_date_local ASC, start_time_utc ASC"
        ).fetchall()

        points = []
        for act in acts:
            act_dict = dict(act)
            activity_id = act_dict["id"]

            laps = [dict(r) for r in conn.execute(
                "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index", (activity_id,)
            ).fetchall()]

            # Step 1: prefer laps with avg_hr in [150, 160]
            band_laps = [
                l for l in laps
                if l.get("avg_hr") is not None
                and 150 <= l["avg_hr"] <= 160
                and l.get("pace_sec_per_km") is not None
            ]

            if band_laps:
                # Distance-weighted mean pace
                total_dist = sum(l.get("distance_km") or 0.0 for l in band_laps)
                if total_dist > 0:
                    w_pace = sum(
                        (l["pace_sec_per_km"] or 0.0) * (l.get("distance_km") or 0.0)
                        for l in band_laps
                    ) / total_dist
                else:
                    w_pace = sum(l["pace_sec_per_km"] for l in band_laps) / len(band_laps)

                points.append({
                    "date": act_dict["start_date_local"],
                    "activity_id": activity_id,
                    "pace_sec_per_km": round(w_pace, 2),
                    "sample_basis": "laps",
                    "n_laps": len(band_laps),
                })

            elif (
                act_dict.get("avg_hr") is not None
                and 150 <= act_dict["avg_hr"] <= 160
                and act_dict.get("avg_pace_sec_per_km") is not None
            ):
                points.append({
                    "date": act_dict["start_date_local"],
                    "activity_id": activity_id,
                    "pace_sec_per_km": round(act_dict["avg_pace_sec_per_km"], 2),
                    "sample_basis": "activity",
                    "n_laps": 0,
                })

        return {"points": points}

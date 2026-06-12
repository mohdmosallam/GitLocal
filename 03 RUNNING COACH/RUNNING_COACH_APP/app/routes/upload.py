"""
/api/upload route.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Optional

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse

from app.db import get_db
from app.services.classify import classify
from app.services.heat import check_heat
from app.services.parser import parse_file

router = APIRouter(prefix="/api", tags=["upload"])


def _insert_activity_and_laps(
    conn: sqlite3.Connection,
    activity: dict,
    laps: list[dict],
) -> int:
    """Insert a new upload activity and its laps. Returns activity_id."""
    cur = conn.execute(
        """
        INSERT INTO activities
            (source, title, start_time_utc, start_date_local,
             distance_km, duration_sec, avg_pace_sec_per_km, avg_hr, max_hr,
             avg_cadence_spm, avg_power_w, avg_temp_c,
             activity_type, type_overridden, is_quality, heat_violation, raw_json)
        VALUES ('upload', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, NULL)
        """,
        (
            activity.get("title"),
            activity["start_time_utc"],
            activity["start_date_local"],
            activity["distance_km"],
            activity["duration_sec"],
            activity.get("avg_pace_sec_per_km"),
            activity.get("avg_hr"),
            activity.get("max_hr"),
            activity.get("avg_cadence_spm"),
            activity.get("avg_power_w"),
            activity.get("avg_temp_c"),
            activity.get("activity_type", "easy"),
            activity.get("is_quality", 0),
            activity.get("heat_violation"),
        ),
    )
    activity_id = cur.lastrowid

    for lap in laps:
        conn.execute(
            """
            INSERT OR IGNORE INTO laps
                (activity_id, lap_index, step_type, distance_km, duration_sec,
                 pace_sec_per_km, avg_hr, max_hr, avg_cadence_spm, avg_power_w, avg_temp_c)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                activity_id,
                lap["lap_index"],
                lap.get("step_type"),
                lap.get("distance_km"),
                lap.get("duration_sec"),
                lap.get("pace_sec_per_km"),
                lap.get("avg_hr"),
                lap.get("max_hr"),
                lap.get("avg_cadence_spm"),
                lap.get("avg_power_w"),
                lap.get("avg_temp_c"),
            ),
        )
    return activity_id


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    activity_date: Optional[str] = Form(None),
):
    content = await file.read()
    result = parse_file(file.filename or "upload.csv", content, activity_date)

    if result.get("error") == "VALIDATION":
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "code": "VALIDATION",
                    "message": result.get("message", "Parse error."),
                    "detail": {"unmatched_headers": result.get("unmatched_headers", [])},
                }
            },
        )

    activity = result["activity"]
    laps = result.get("laps", [])
    fmt = result.get("format", "simple_lap")

    imported = []
    skipped = []

    with get_db() as conn:
        # Dedupe check
        date_local = activity["start_date_local"]
        dist_km = activity["distance_km"]
        dup = conn.execute(
            """
            SELECT id FROM activities
            WHERE start_date_local=?
              AND ABS(distance_km - ?) <= 0.30
            ORDER BY id ASC LIMIT 1
            """,
            (date_local, dist_km),
        ).fetchone()

        if dup:
            skipped.append({
                "reason": f"duplicate of activity {dup['id']}",
                "distance_km": round(dist_km, 2),
                "date": date_local,
            })
        else:
            # Run classifier on the parsed activity
            atype, is_quality = classify(activity, laps)
            activity["activity_type"] = atype
            activity["is_quality"] = is_quality
            heat_viol = check_heat(activity)
            activity["heat_violation"] = heat_viol

            activity_id = _insert_activity_and_laps(conn, activity, laps)
            # Update with computed fields
            conn.execute(
                "UPDATE activities SET activity_type=?, is_quality=?, heat_violation=? WHERE id=?",
                (atype, is_quality, heat_viol, activity_id),
            )

            imported.append({
                "id": activity_id,
                "start_date_local": date_local,
                "distance_km": round(dist_km, 2),
                "activity_type": atype,
            })

    return {
        "imported": imported,
        "skipped": skipped,
        "format_detected": fmt,
    }

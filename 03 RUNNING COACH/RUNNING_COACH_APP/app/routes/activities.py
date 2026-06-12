"""
/api/activities* routes.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse

from app.db import get_db
from app.services.classify import classify
from app.services.coach_notes import per_session_note
from app.services.heat import check_heat

router = APIRouter(prefix="/api", tags=["activities"])


def _activity_to_dict(row) -> dict:
    d = dict(row)
    # Remove raw_json from list responses
    d.pop("raw_json", None)
    d.pop("created_at", None)
    return d


def _find_last_similar(conn, activity_id: int, activity_type: str, distance_km: float) -> Optional[dict]:
    """Find the most recent prior activity of same type within ±25% distance."""
    low = distance_km * 0.75
    high = distance_km * 1.25
    row = conn.execute(
        """
        SELECT * FROM activities
        WHERE id < ? AND activity_type=?
          AND distance_km BETWEEN ? AND ?
        ORDER BY start_date_local DESC, start_time_utc DESC
        LIMIT 1
        """,
        (activity_id, activity_type, low, high),
    ).fetchone()
    return dict(row) if row else None


@router.get("/activities")
def list_activities(
    type: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    source: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    with get_db() as conn:
        clauses = []
        params = []
        if type:
            clauses.append("activity_type=?")
            params.append(type)
        if from_date:
            clauses.append("start_date_local >= ?")
            params.append(from_date)
        if to_date:
            clauses.append("start_date_local <= ?")
            params.append(to_date)
        if source:
            clauses.append("source=?")
            params.append(source)

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""

        total = conn.execute(
            f"SELECT COUNT(*) FROM activities {where}", params
        ).fetchone()[0]

        rows = conn.execute(
            f"SELECT * FROM activities {where} ORDER BY start_date_local DESC, start_time_utc DESC "
            f"LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()

        return {
            "total": total,
            "items": [_activity_to_dict(r) for r in rows],
        }


@router.get("/activities/{activity_id}")
def get_activity(activity_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM activities WHERE id=?", (activity_id,)
        ).fetchone()
        if row is None:
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "NOT_FOUND", "message": "Activity not found.", "detail": {}}},
            )

        act = dict(row)
        act.pop("raw_json", None)
        act.pop("created_at", None)

        laps = [dict(r) for r in conn.execute(
            "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index", (activity_id,)
        ).fetchall()]

        # Coach note
        prior = _find_last_similar(conn, activity_id, act["activity_type"], act["distance_km"])
        prior_laps = []
        if prior:
            prior_laps = [dict(r) for r in conn.execute(
                "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index", (prior["id"],)
            ).fetchall()]
            prior.pop("raw_json", None)
            prior.pop("created_at", None)

        note = per_session_note(act, laps, prior, prior_laps)

        lap_dicts = []
        for l in laps:
            l.pop("id", None)
            l.pop("activity_id", None)
            lap_dicts.append(l)

        return {
            "activity": act,
            "laps": lap_dicts,
            "coach_note": note,
        }


@router.post("/activities/reclassify")
def reclassify_all():
    """Re-run classification + heat rules on every non-overridden activity.

    Used after classification-rule changes; overridden activities are
    untouched per spec.
    """
    changed = []
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM activities WHERE type_overridden=0"
        ).fetchall()
        for row in rows:
            act = dict(row)
            laps = [dict(l) for l in conn.execute(
                "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index",
                (act["id"],),
            ).fetchall()]
            new_type, is_quality = classify(act, laps)
            act["activity_type"] = new_type
            act["is_quality"] = is_quality
            heat_viol = check_heat(act)
            if (new_type != row["activity_type"]
                    or is_quality != row["is_quality"]
                    or heat_viol != row["heat_violation"]):
                conn.execute(
                    "UPDATE activities SET activity_type=?, is_quality=?, heat_violation=? WHERE id=?",
                    (new_type, is_quality, heat_viol, act["id"]),
                )
                if new_type != row["activity_type"]:
                    changed.append({
                        "id": act["id"],
                        "date": act["start_date_local"],
                        "from": row["activity_type"],
                        "to": new_type,
                    })
        counts = {
            r["activity_type"]: r["n"]
            for r in conn.execute(
                "SELECT activity_type, COUNT(*) AS n FROM activities GROUP BY activity_type"
            ).fetchall()
        }
    return {"reclassified": len(changed), "changes": changed, "type_counts": counts}


@router.put("/activities/{activity_id}/override")
def override_activity_type(activity_id: int, body: dict):
    new_type = body.get("activity_type")
    valid_types = {"easy", "long", "interval", "tempo", "race"}
    if new_type not in valid_types:
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "code": "VALIDATION",
                    "message": f"activity_type must be one of: {sorted(valid_types)}",
                    "detail": {},
                }
            },
        )

    with get_db() as conn:
        row = conn.execute("SELECT * FROM activities WHERE id=?", (activity_id,)).fetchone()
        if row is None:
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "NOT_FOUND", "message": "Activity not found.", "detail": {}}},
            )

        is_quality = 1 if new_type in ("interval", "tempo", "race") else 0

        # Recompute heat with new type
        act = dict(row)
        act["activity_type"] = new_type
        act["is_quality"] = is_quality
        heat_viol = check_heat(act)

        conn.execute(
            """
            UPDATE activities
            SET activity_type=?, type_overridden=1, is_quality=?, heat_violation=?
            WHERE id=?
            """,
            (new_type, is_quality, heat_viol, activity_id),
        )

        updated = dict(conn.execute(
            "SELECT * FROM activities WHERE id=?", (activity_id,)
        ).fetchone())
        updated.pop("raw_json", None)
        updated.pop("created_at", None)
        return updated

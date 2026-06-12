"""
/api/plan routes.
"""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import get_db

router = APIRouter(prefix="/api/plan", tags=["plan"])


def _iso_week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _weeks_for_phase(conn, phase: dict) -> list[dict]:
    """Compute actual km per week for a phase."""
    start = date.fromisoformat(phase["start_date"])
    end = date.fromisoformat(phase["end_date"])

    acts = conn.execute(
        """
        SELECT start_date_local, distance_km FROM activities
        WHERE start_date_local BETWEEN ? AND ?
        ORDER BY start_date_local ASC
        """,
        (phase["start_date"], phase["end_date"]),
    ).fetchall()

    from collections import defaultdict
    week_totals: dict[str, float] = defaultdict(float)
    for act in acts:
        d = date.fromisoformat(act["start_date_local"])
        ws = _iso_week_start(d).strftime("%Y-%m-%d")
        week_totals[ws] += act["distance_km"] or 0.0

    # Generate all weeks in phase range
    ws = _iso_week_start(start)
    result = []
    while ws <= end:
        ws_str = ws.strftime("%Y-%m-%d")
        result.append({
            "week_start": ws_str,
            "actual_km": round(week_totals.get(ws_str, 0.0), 2),
        })
        ws += timedelta(weeks=1)

    return result


@router.get("")
def get_plan():
    with get_db() as conn:
        phases = conn.execute(
            "SELECT * FROM plan_phases ORDER BY sort_order ASC, start_date ASC"
        ).fetchall()

        result = []
        for ph in phases:
            ph_dict = dict(ph)
            ph_dict["weeks"] = _weeks_for_phase(conn, ph_dict)
            result.append(ph_dict)

    return {"phases": result}


@router.post("")
def create_phase(body: dict):
    required = {"name", "start_date", "end_date"}
    missing = required - body.keys()
    if missing:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "VALIDATION",
                               "message": f"Missing fields: {missing}", "detail": {}}},
        )

    with get_db() as conn:
        sort_order = body.get("sort_order", 99)
        cur = conn.execute(
            """
            INSERT INTO plan_phases
                (name, start_date, end_date, weekly_min_km, weekly_max_km,
                 long_run_max_km, notes, sort_order)
            VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                body["name"],
                body["start_date"],
                body["end_date"],
                body.get("weekly_min_km"),
                body.get("weekly_max_km"),
                body.get("long_run_max_km"),
                body.get("notes"),
                sort_order,
            ),
        )
        new_id = cur.lastrowid
        row = dict(conn.execute("SELECT * FROM plan_phases WHERE id=?", (new_id,)).fetchone())

    return row


@router.put("/{phase_id}")
def update_phase(phase_id: int, body: dict):
    editable = {"name", "start_date", "end_date", "weekly_min_km",
                "weekly_max_km", "long_run_max_km", "notes"}
    updates = {k: v for k, v in body.items() if k in editable}
    if not updates:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "VALIDATION",
                               "message": "No editable fields provided.", "detail": {}}},
        )

    with get_db() as conn:
        existing = conn.execute("SELECT * FROM plan_phases WHERE id=?", (phase_id,)).fetchone()
        if existing is None:
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "NOT_FOUND", "message": "Phase not found.", "detail": {}}},
            )

        set_clause = ", ".join(f"{k}=?" for k in updates)
        conn.execute(
            f"UPDATE plan_phases SET {set_clause} WHERE id=?",
            list(updates.values()) + [phase_id],
        )
        row = dict(conn.execute("SELECT * FROM plan_phases WHERE id=?", (phase_id,)).fetchone())

    return row


@router.delete("/{phase_id}")
def delete_phase(phase_id: int):
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM plan_phases WHERE id=?", (phase_id,)).fetchone()
        if existing is None:
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "NOT_FOUND", "message": "Phase not found.", "detail": {}}},
            )
        conn.execute("DELETE FROM plan_phases WHERE id=?", (phase_id,))
    return {"deleted": phase_id}

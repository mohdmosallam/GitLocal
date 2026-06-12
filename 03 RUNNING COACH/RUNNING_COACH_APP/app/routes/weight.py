"""
/api/weight routes.
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db import get_db

router = APIRouter(prefix="/api/weight", tags=["weight"])


@router.get("")
def get_weight():
    with get_db() as conn:
        entries = conn.execute(
            "SELECT * FROM weight_log ORDER BY log_date DESC"
        ).fetchall()
        targets = conn.execute(
            "SELECT target_date, target_kg FROM weight_targets ORDER BY target_date ASC"
        ).fetchall()

    return {
        "entries": [dict(r) for r in entries],
        "targets": [dict(r) for r in targets],
    }


@router.post("")
def log_weight(body: dict):
    log_date = body.get("log_date")
    weight_kg = body.get("weight_kg")
    note = body.get("note")

    if not log_date or weight_kg is None:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "VALIDATION",
                               "message": "log_date and weight_kg required.", "detail": {}}},
        )

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO weight_log (log_date, weight_kg, note)
            VALUES (?, ?, ?)
            ON CONFLICT(log_date) DO UPDATE SET weight_kg=excluded.weight_kg, note=excluded.note
            """,
            (log_date, weight_kg, note),
        )
        row = conn.execute(
            "SELECT * FROM weight_log WHERE log_date=?", (log_date,)
        ).fetchone()

    return dict(row)


@router.delete("/{entry_id}")
def delete_weight(entry_id: int):
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM weight_log WHERE id=?", (entry_id,)
        ).fetchone()
        if existing is None:
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "NOT_FOUND", "message": "Entry not found.", "detail": {}}},
            )
        conn.execute("DELETE FROM weight_log WHERE id=?", (entry_id,))
    return {"deleted": entry_id}

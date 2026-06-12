"""
/api/sync/* routes.
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.get("/status")
def get_sync_status():
    from app.services.garmin_sync import get_sync_status
    return get_sync_status()


@router.post("/now")
def trigger_sync():
    from app.services.garmin_sync import get_sync_status, run_sync
    status = get_sync_status()
    state = status.get("state", "NO_CREDS")

    if state in ("NO_CREDS", "NEEDS_MFA"):
        msg = (
            "MFA required; run cli garmin_login"
            if state == "NEEDS_MFA"
            else "No Garmin credentials configured."
        )
        return JSONResponse(
            status_code=409,
            content={"error": {"code": "SYNC_STATE", "message": msg, "detail": {"state": state}}},
        )

    result = run_sync("manual")
    return {
        "state": result.get("state"),
        "new_activities": result.get("activities_last_run", 0),
        "last_sync_utc": result.get("last_sync_utc"),
    }

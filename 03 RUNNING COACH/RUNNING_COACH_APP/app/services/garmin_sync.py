"""
Garmin sync service: state machine, upsert, connection management.
All garminconnect imports are lazy/guarded; this module boots even if the lib is absent or fails.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Optional

from app import config

log = logging.getLogger(__name__)

# ── Lazy garminconnect import ──────────────────────────────────────────────────
_garmin_module = None
_garmin_import_error: Optional[str] = None


def _import_garmin():
    global _garmin_module, _garmin_import_error
    if _garmin_module is not None:
        return _garmin_module
    try:
        import garminconnect
        _garmin_module = garminconnect
        return garminconnect
    except ImportError as e:
        _garmin_import_error = str(e)
        return None


# ── State helpers ──────────────────────────────────────────────────────────────

def _get_state(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT * FROM sync_state WHERE id=1").fetchone()
    if row is None:
        return {"state": "NO_CREDS", "last_sync_utc": None, "last_error": None,
                "activities_last_run": 0}
    return dict(row)


def _set_state(
    conn: sqlite3.Connection,
    state: str,
    last_error: Optional[str] = None,
    activities_last_run: int = 0,
    last_sync_utc: Optional[str] = None,
) -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        """
        UPDATE sync_state
        SET state=?, last_sync_utc=COALESCE(?, last_sync_utc),
            last_error=?, activities_last_run=?
        WHERE id=1
        """,
        (state, last_sync_utc or now, last_error, activities_last_run),
    )


def _log_sync(
    conn: sqlite3.Connection,
    trigger: str,
    state_after: str,
    new_activities: int,
    message: Optional[str],
) -> None:
    conn.execute(
        "INSERT INTO sync_log (trigger, state_after, new_activities, message) VALUES (?,?,?,?)",
        (trigger, state_after, new_activities, message),
    )


# ── Local-date helper ─────────────────────────────────────────────────────────

def _utc_now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _local_date_str(dt_utc: datetime, tz_offset_hours: int = 3) -> str:
    """Convert UTC datetime to local date string (YYYY-MM-DD). Qatar = UTC+3."""
    local = dt_utc + timedelta(hours=tz_offset_hours)
    return local.strftime("%Y-%m-%d")


def _today_local() -> str:
    return _local_date_str(datetime.now(timezone.utc))


# ── Upsert helpers ─────────────────────────────────────────────────────────────

def _upsert_activity(conn: sqlite3.Connection, act: dict, laps: list[dict]) -> tuple[int, bool]:
    """
    Upsert an activity. Returns (activity_id, is_new).
    Preserves type_overridden and overridden activity_type.
    """
    existing = conn.execute(
        "SELECT id, type_overridden, activity_type FROM activities WHERE garmin_activity_id=?",
        (act["garmin_activity_id"],),
    ).fetchone()

    if existing is None:
        cur = conn.execute(
            """
            INSERT INTO activities
                (garmin_activity_id, source, title, start_time_utc, start_date_local,
                 distance_km, duration_sec, avg_pace_sec_per_km, avg_hr, max_hr,
                 avg_cadence_spm, avg_power_w, avg_temp_c, activity_type,
                 type_overridden, is_quality, heat_violation, raw_json)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,0,NULL,?)
            """,
            (
                act.get("garmin_activity_id"),
                "garmin",
                act.get("title"),
                act.get("start_time_utc"),
                act.get("start_date_local"),
                act.get("distance_km"),
                act.get("duration_sec"),
                act.get("avg_pace_sec_per_km"),
                act.get("avg_hr"),
                act.get("max_hr"),
                act.get("avg_cadence_spm"),
                act.get("avg_power_w"),
                act.get("avg_temp_c"),
                act.get("activity_type", "easy"),
                json.dumps(act.get("raw_data")) if act.get("raw_data") else None,
            ),
        )
        activity_id = cur.lastrowid
        is_new = True
    else:
        activity_id = existing["id"]
        type_overridden = existing["type_overridden"]
        # Preserve overridden type
        new_type = existing["activity_type"] if type_overridden else act.get("activity_type", "easy")
        conn.execute(
            """
            UPDATE activities SET
                title=?, start_time_utc=?, start_date_local=?,
                distance_km=?, duration_sec=?, avg_pace_sec_per_km=?,
                avg_hr=?, max_hr=?, avg_cadence_spm=?, avg_power_w=?, avg_temp_c=?,
                activity_type=?,
                raw_json=COALESCE(?, raw_json)
            WHERE id=?
            """,
            (
                act.get("title"),
                act.get("start_time_utc"),
                act.get("start_date_local"),
                act.get("distance_km"),
                act.get("duration_sec"),
                act.get("avg_pace_sec_per_km"),
                act.get("avg_hr"),
                act.get("max_hr"),
                act.get("avg_cadence_spm"),
                act.get("avg_power_w"),
                act.get("avg_temp_c"),
                new_type,
                json.dumps(act.get("raw_data")) if act.get("raw_data") else None,
                activity_id,
            ),
        )
        is_new = False
        # Delete old laps for re-insertion
        conn.execute("DELETE FROM laps WHERE activity_id=?", (activity_id,))

    # Insert laps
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
                lap.get("lap_index"),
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

    return activity_id, is_new


def _reclassify_and_heat(conn: sqlite3.Connection, activity_id: int) -> None:
    """Re-run classify + heat on an activity (only if not overridden)."""
    from app.services.classify import classify
    from app.services.heat import check_heat

    act_row = conn.execute("SELECT * FROM activities WHERE id=?", (activity_id,)).fetchone()
    if act_row is None:
        return
    act = dict(act_row)
    if act.get("type_overridden", 0):
        # Still need to recompute heat with existing type
        laps = [dict(r) for r in conn.execute(
            "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index", (activity_id,)
        ).fetchall()]
        heat_violation = check_heat(act)
        conn.execute(
            "UPDATE activities SET heat_violation=? WHERE id=?",
            (heat_violation, activity_id),
        )
        return

    laps = [dict(r) for r in conn.execute(
        "SELECT * FROM laps WHERE activity_id=? ORDER BY lap_index", (activity_id,)
    ).fetchall()]

    atype, is_quality = classify(act, laps)
    act["activity_type"] = atype
    act["is_quality"] = is_quality
    heat_violation = check_heat(act)

    conn.execute(
        "UPDATE activities SET activity_type=?, is_quality=?, heat_violation=? WHERE id=?",
        (atype, is_quality, heat_violation, activity_id),
    )


# ── Garmin API helpers ─────────────────────────────────────────────────────────

_RUNNING_TYPES = {
    "running", "trail_running", "treadmill_running", "track_running",
    "indoor_running", "virtual_run",
}


def _map_garmin_activity(raw: dict, detail: Optional[dict] = None,
                         splits: Optional[dict] = None) -> tuple[dict, list[dict]]:
    """Map Garmin API dicts to our schema dicts."""
    garmin_id = raw.get("activityId") or raw.get("activityid")

    # Date/time
    start_time_raw = raw.get("startTimeGMT") or raw.get("startTimeLocal", "")
    try:
        if start_time_raw:
            # Garmin returns "YYYY-MM-DD HH:MM:SS"
            dt = datetime.strptime(start_time_raw.replace("T", " ").split(".")[0],
                                   "%Y-%m-%d %H:%M:%S")
            dt = dt.replace(tzinfo=timezone.utc)
            start_time_utc = dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            start_date_local = _local_date_str(dt)
        else:
            start_time_utc = _utc_now_str()
            start_date_local = _today_local()
    except Exception:
        start_time_utc = _utc_now_str()
        start_date_local = _today_local()

    # Metrics
    distance_m = raw.get("distance") or 0.0
    distance_km = distance_m / 1000.0 if distance_m > 100 else float(distance_m)
    duration_sec = int(raw.get("duration") or raw.get("elapsedDuration") or 0)
    avg_hr = raw.get("averageHR") or raw.get("avgHr")
    max_hr_val = raw.get("maxHR") or raw.get("maxHr")
    avg_cadence = raw.get("averageRunningCadenceInStepsPerMinute")
    if avg_cadence:
        avg_cadence = round(avg_cadence * 2)  # single-foot → spm
    avg_power = raw.get("avgPower")
    avg_temp = raw.get("avgTemperature")

    # Pace
    avg_pace = None
    if distance_km > 0 and duration_sec > 0:
        avg_pace = round(duration_sec / distance_km, 2)

    title = raw.get("activityName", "")

    act = {
        "garmin_activity_id": garmin_id,
        "source": "garmin",
        "title": title,
        "start_time_utc": start_time_utc,
        "start_date_local": start_date_local,
        "distance_km": round(distance_km, 4),
        "duration_sec": duration_sec,
        "avg_pace_sec_per_km": avg_pace,
        "avg_hr": int(avg_hr) if avg_hr else None,
        "max_hr": int(max_hr_val) if max_hr_val else None,
        "avg_cadence_spm": avg_cadence,
        "avg_power_w": int(avg_power) if avg_power else None,
        "avg_temp_c": float(avg_temp) if avg_temp is not None else None,
        "activity_type": "easy",
        "raw_data": raw,
    }

    # Parse laps from splits
    laps = []
    if splits:
        lap_data = (
            splits.get("lapDTOs") or
            splits.get("laps") or
            []
        )
        for i, lap in enumerate(lap_data, 1):
            lap_dist_m = lap.get("distance") or 0.0
            lap_dist_km = lap_dist_m / 1000.0 if lap_dist_m > 100 else float(lap_dist_m)
            lap_dur = int(lap.get("duration") or lap.get("elapsedDuration") or 0)
            lap_hr = lap.get("averageHR") or lap.get("avgHr")
            lap_max_hr = lap.get("maxHR") or lap.get("maxHr")
            lap_cad = lap.get("averageRunningCadenceInStepsPerMinute")
            if lap_cad:
                lap_cad = round(lap_cad * 2)
            lap_power = lap.get("avgPower")
            lap_temp = lap.get("avgTemperature")
            lap_pace = None
            if lap_dist_km > 0 and lap_dur > 0:
                lap_pace = round(lap_dur / lap_dist_km, 2)

            laps.append({
                "lap_index": i,
                "step_type": None,
                "distance_km": round(lap_dist_km, 4),
                "duration_sec": lap_dur,
                "pace_sec_per_km": lap_pace,
                "avg_hr": int(lap_hr) if lap_hr else None,
                "max_hr": int(lap_max_hr) if lap_max_hr else None,
                "avg_cadence_spm": lap_cad,
                "avg_power_w": int(lap_power) if lap_power else None,
                "avg_temp_c": float(lap_temp) if lap_temp is not None else None,
            })

    return act, laps


# ── Main sync function ─────────────────────────────────────────────────────────

def run_sync(trigger: str = "manual") -> dict:
    """
    Run a full Garmin sync. Never raises; returns result dict.
    Result: { state, new_activities, last_sync_utc, last_error }
    """
    from app.db import get_db

    gc = _import_garmin()

    with get_db() as conn:
        # Check credentials
        if not config.GARMIN_EMAIL or not config.GARMIN_PASSWORD:
            _set_state(conn, "NO_CREDS", last_error="No Garmin credentials configured.")
            _log_sync(conn, trigger, "NO_CREDS", 0, "No credentials.")
            return _get_state(conn)

        if gc is None:
            msg = f"garminconnect not available: {_garmin_import_error}"
            _set_state(conn, "SYNC_FAILED", last_error=msg)
            _log_sync(conn, trigger, "SYNC_FAILED", 0, msg)
            return _get_state(conn)

        garmin = None
        try:
            garmin = gc.Garmin(config.GARMIN_EMAIL, config.GARMIN_PASSWORD)
            garmin_dir = str(config.GARTH_DIR)
            config.GARTH_DIR.mkdir(parents=True, exist_ok=True)
            garmin.login(tokenstore=garmin_dir)
        except Exception as e:
            err_str = str(e)[:500]
            ename = type(e).__name__
            # Detect MFA / auth errors
            if any(x in ename.lower() for x in ("mfa", "twofactor", "authentication")):
                _set_state(conn, "NEEDS_MFA", last_error=err_str)
                _log_sync(conn, trigger, "NEEDS_MFA", 0, "MFA required.")
            elif any(x in err_str.lower() for x in ("expired", "invalid token", "unauthorized")):
                _set_state(conn, "TOKEN_EXPIRED", last_error=err_str)
                _log_sync(conn, trigger, "TOKEN_EXPIRED", 0, "Token expired.")
            elif "mfa" in err_str.lower() or "two" in err_str.lower():
                _set_state(conn, "NEEDS_MFA", last_error=err_str)
                _log_sync(conn, trigger, "NEEDS_MFA", 0, "MFA required.")
            else:
                _set_state(conn, "SYNC_FAILED", last_error=err_str)
                _log_sync(conn, trigger, "SYNC_FAILED", 0, f"Login failed: {err_str}")
            return _get_state(conn)

        # Determine date window. last_sync_utc alone is unreliable for the
        # first run (the CLI login stamps it), so backfill whenever there are
        # no Garmin activities stored yet; otherwise last_sync − 3 days → today.
        state = _get_state(conn)
        garmin_rows = conn.execute(
            "SELECT COUNT(*) FROM activities WHERE source = 'garmin'"
        ).fetchone()[0]
        if garmin_rows and state.get("last_sync_utc"):
            try:
                last_dt = datetime.fromisoformat(state["last_sync_utc"].replace("Z", "+00:00"))
                start_date = (last_dt - timedelta(days=3)).strftime("%Y-%m-%d")
            except Exception:
                start_date = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
        else:
            # First sync: backfill history (SYNC_BACKFILL_DAYS, default 365)
            start_date = (
                datetime.now(timezone.utc) - timedelta(days=config.sync_backfill_days())
            ).strftime("%Y-%m-%d")

        end_date = _today_local()

        try:
            activities_raw = garmin.get_activities_by_date(start_date, end_date)
        except Exception as e:
            err_str = str(e)[:500]
            _set_state(conn, "SYNC_FAILED", last_error=err_str)
            _log_sync(conn, trigger, "SYNC_FAILED", 0, f"Fetch activities failed: {err_str}")
            return _get_state(conn)

        new_count = 0
        for raw in activities_raw:
            try:
                type_key = (raw.get("activityType") or {}).get("typeKey", "")
                if type_key not in _RUNNING_TYPES:
                    continue

                garmin_id = raw.get("activityId")
                detail = None
                splits = None
                try:
                    detail = garmin.get_activity_details(garmin_id)
                except Exception:
                    pass
                try:
                    splits = garmin.get_activity_splits(garmin_id)
                except Exception:
                    pass

                act, laps = _map_garmin_activity(raw, detail, splits)
                _, is_new = _upsert_activity(conn, act, laps)
                if is_new:
                    new_count += 1

                # Get the activity_id just inserted/updated
                act_row = conn.execute(
                    "SELECT id FROM activities WHERE garmin_activity_id=?", (garmin_id,)
                ).fetchone()
                if act_row:
                    _reclassify_and_heat(conn, act_row["id"])

            except Exception as e:
                log.warning("Error processing activity %s: %s", raw.get("activityId"), e)
                continue

        now_str = _utc_now_str()
        _set_state(conn, "SYNC_OK", activities_last_run=new_count, last_sync_utc=now_str)
        _log_sync(conn, trigger, "SYNC_OK", new_count, f"Synced {new_count} new activities.")
        return _get_state(conn)


def get_sync_status() -> dict:
    """Return current sync state + recent log (last 10 entries)."""
    from app.db import get_db
    with get_db() as conn:
        state = _get_state(conn)
        log_rows = conn.execute(
            "SELECT * FROM sync_log ORDER BY ts_utc DESC LIMIT 10"
        ).fetchall()
        state["recent_log"] = [dict(r) for r in log_rows]
        return state

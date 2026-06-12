"""
Per-session + weekly coach note rule engine. Pure functions.
Inputs are plain dicts/lists (sqlite rows or parsed objects).
"""
from __future__ import annotations

import statistics
from datetime import date, timedelta
from typing import Optional


# ── Per-session notes ──────────────────────────────────────────────────────────

def _work_laps(activity: dict, laps: list[dict]) -> list[dict]:
    """Return the work laps in order (interval Run laps, or all laps for tempo/long/easy)."""
    atype = activity.get("activity_type", "easy")
    if atype == "interval":
        structured = [l for l in laps if l.get("step_type") == "Run"]
        if structured:
            return structured
        return [l for l in laps if (l.get("avg_hr") or 0) >= 166]
    return list(laps)


def _median_pace(laps: list[dict]) -> Optional[float]:
    paces = [l["pace_sec_per_km"] for l in laps if l.get("pace_sec_per_km") is not None]
    if not paces:
        return None
    return statistics.median(paces)


def _pace_band_hr(laps: list[dict], median_pace: float) -> Optional[float]:
    """Mean HR of laps whose pace is within ±10 s/km of median_pace."""
    band = [
        l for l in laps
        if l.get("pace_sec_per_km") is not None and l.get("avg_hr") is not None
        and abs(l["pace_sec_per_km"] - median_pace) <= 10
    ]
    if not band:
        return None
    return sum(l["avg_hr"] for l in band) / len(band)


def _flag_hr_drift(
    current_act: dict,
    current_laps: list[dict],
    prior_act: Optional[dict],
    prior_laps: Optional[list[dict]],
) -> Optional[str]:
    """HR drift ≥5 bpm at comparable pace vs last similar session."""
    if prior_act is None or prior_laps is None:
        return None
    cur_med = _median_pace(current_laps)
    pri_med = _median_pace(prior_laps)
    if cur_med is None or pri_med is None:
        return None
    cur_hr = _pace_band_hr(current_laps, cur_med)
    pri_hr = _pace_band_hr(prior_laps, pri_med)
    if cur_hr is None or pri_hr is None:
        return None
    delta = cur_hr - pri_hr
    if delta >= 5:
        prior_date = prior_act.get("start_date_local", "?")
        return f"HR drift +{delta:.0f} bpm at comparable pace vs {prior_date} — possible aerobic decoupling or heat."
    return None


def _flag_pace_fade(work_laps: list[dict]) -> Optional[str]:
    """Pace fade ≥8 s/km from first-third to last-third of work laps."""
    n = len(work_laps)
    if n < 3:
        return None
    paces = [l.get("pace_sec_per_km") for l in work_laps]
    if any(p is None for p in paces):
        # Use only laps with pace
        paces_valid = [p for p in paces if p is not None]
        if len(paces_valid) < 3:
            return None
        paces = paces_valid
        n = len(paces)

    third = max(1, n // 3)
    first_mean = sum(paces[:third]) / third
    last_mean = sum(paces[n - third:]) / third
    delta = last_mean - first_mean
    if delta >= 8:
        return f"Pace fade {delta:.0f} s/km from first to last third — positive split."
    return None


def _flag_cadence_drop(work_laps: list[dict]) -> Optional[str]:
    """Cadence drop >5 spm in final quarter vs first 75%."""
    cads = [l.get("avg_cadence_spm") for l in work_laps if l.get("avg_cadence_spm") is not None]
    if len(cads) < 4:
        return None
    n = len(cads)
    quarter = max(1, n // 4)
    first_75 = cads[: n - quarter]
    last_25 = cads[n - quarter:]
    if not first_75 or not last_25:
        return None
    mean_first = sum(first_75) / len(first_75)
    mean_last = sum(last_25) / len(last_25)
    drop = mean_first - mean_last
    if drop > 5:
        return f"Cadence dropped {drop:.0f} spm in final quarter — fatigue indicator."
    return None


def per_session_note(
    activity: dict,
    laps: list[dict],
    prior_activity: Optional[dict] = None,
    prior_laps: Optional[list[dict]] = None,
) -> dict:
    """
    Produce per-session coach note.
    Returns: { activity_id, flags, summary, compared_to, heat_violation }
    """
    flags: list[str] = []

    work = _work_laps(activity, laps)

    # Flag 1: HR drift
    hr_flag = _flag_hr_drift(activity, work, prior_activity, prior_laps or [])
    if hr_flag:
        flags.append(hr_flag)

    # Flag 2: pace fade
    fade_flag = _flag_pace_fade(work)
    if fade_flag:
        flags.append(fade_flag)

    # Flag 3: cadence drop
    cad_flag = _flag_cadence_drop(work)
    if cad_flag:
        flags.append(cad_flag)

    heat_viol = activity.get("heat_violation")
    if heat_viol:
        flags.append(heat_viol)

    summary = " ".join(flags) if flags else "Clean session — no fatigue or drift flags."

    return {
        "activity_id": activity.get("id"),
        "flags": [f for f in flags if f != heat_viol] if heat_viol else flags,
        "summary": summary,
        "compared_to": prior_activity.get("id") if prior_activity else None,
        "heat_violation": heat_viol,
    }


# ── Weekly summary ─────────────────────────────────────────────────────────────

def _iso_week_start(d: date) -> date:
    """Monday of the ISO week containing d."""
    return d - timedelta(days=d.weekday())


def weekly_summary(
    week_start: date,
    week_activities: list[dict],
    prior_activities: list[dict],
) -> dict:
    """
    Produce weekly coach summary.
    week_activities: activities with start_date_local in [week_start, week_start+6].
    prior_activities: activities in the prior week.
    """
    volume_km = sum(a.get("distance_km") or 0.0 for a in week_activities)
    prior_volume_km = sum(a.get("distance_km") or 0.0 for a in prior_activities)
    quality_sessions = sum(1 for a in week_activities if a.get("is_quality", 0))

    # Days since rest: consecutive training days ending at latest activity or week end
    # Scan trailing 14 days for a rest day
    all_dates = set()
    for a in week_activities:
        d = a.get("start_date_local")
        if d:
            all_dates.add(d)
    for a in prior_activities:
        d = a.get("start_date_local")
        if d:
            all_dates.add(d)

    week_end = week_start + timedelta(days=6)
    # Count consecutive days from the latest training day backward
    latest_day = week_end
    consecutive = 0
    d = latest_day
    while True:
        ds = d.strftime("%Y-%m-%d")
        if ds in all_dates:
            consecutive += 1
            d -= timedelta(days=1)
        else:
            break
        if consecutive > 14:
            break

    days_since_rest = consecutive

    warnings: list[str] = []

    # Volume jump warning
    if prior_volume_km > 0:
        pct = (volume_km - prior_volume_km) / prior_volume_km * 100
        if pct > 20:
            warnings.append(f"Volume up {pct:.1f}% vs prior week (>20% jump).")

    # Quality warning: >3 (strictly)
    if quality_sessions > 3:
        warnings.append(
            f"{quality_sessions} quality sessions this week (>3 is excessive — monitor)."
        )

    # Rest warning
    if days_since_rest > 6:
        warnings.append(
            f"{days_since_rest} days since last rest day (>6) — schedule recovery."
        )

    return {
        "week_start": week_start.strftime("%Y-%m-%d"),
        "volume_km": round(volume_km, 2),
        "prior_volume_km": round(prior_volume_km, 2),
        "quality_sessions": quality_sessions,
        "days_since_rest": days_since_rest,
        "warnings": warnings,
    }

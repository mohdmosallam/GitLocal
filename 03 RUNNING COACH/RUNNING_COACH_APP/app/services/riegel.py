"""
Riegel projection module. Pure functions, no external dependencies.
All inputs/outputs use plain Python types (dicts, lists, ints, floats).
"""
from __future__ import annotations

import math
from typing import Optional

RIEGEL_EXP = 1.06
MARATHON_KM = 42.195
HALF_KM = 21.0975
LTHR = 173  # lactate threshold HR, bpm


def riegel(t1_sec: float, d1_km: float, d2_km: float) -> int:
    """T2 = T1 × (D2/D1)^1.06. Returns rounded integer seconds."""
    if d1_km <= 0:
        raise ValueError("d1_km must be > 0")
    return round(t1_sec * (d2_km / d1_km) ** RIEGEL_EXP)


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _hr_ratio(segment_avg_hr: Optional[float], lthr: int = LTHR) -> tuple[float, bool]:
    """
    Compute HR ratio for equivalent-effort scaling.
    ratio = clamp(LTHR / segment_avg_hr, 0.94, 1.06)
    Returns (ratio, hr_was_null).
    If segment_avg_hr is None → ratio = 1.0, hr_was_null = True.
    """
    if segment_avg_hr is None or segment_avg_hr <= 0:
        return 1.0, True
    raw = lthr / segment_avg_hr
    return _clamp(raw, 0.94, 1.06), False


def _work_laps_for_tempo(laps: list[dict]) -> list[dict]:
    """Contiguous laps with avg_hr in [166, 178]."""
    # Find all maximal contiguous runs in the tempo HR band
    best: list[dict] = []
    current: list[dict] = []
    best_dur = 0
    for lap in laps:
        hr = lap.get("avg_hr")
        if hr is not None and 166 <= hr <= 178:
            current.append(lap)
        else:
            if current:
                dur = sum(l.get("duration_sec") or 0 for l in current)
                if dur > best_dur:
                    best_dur = dur
                    best = list(current)
            current = []
    if current:
        dur = sum(l.get("duration_sec") or 0 for l in current)
        if dur > best_dur:
            best = list(current)
    return best


def _work_laps_for_interval(laps: list[dict]) -> list[dict]:
    """Work laps: step_type='Run', or if unstructured, laps with avg_hr ≥ 166."""
    structured_run = [l for l in laps if l.get("step_type") == "Run"]
    if structured_run:
        return structured_run
    # Unstructured fallback
    return [l for l in laps if (l.get("avg_hr") or 0) >= 166]


def _segment_from_laps(seg_laps: list[dict]) -> tuple[float, float, Optional[float]]:
    """
    Compute (D1_km, T1_sec, segment_avg_hr) from a list of lap dicts.
    segment_avg_hr = duration-weighted mean of lap avg_hr; None if all missing.
    """
    d1 = sum(l.get("distance_km") or 0.0 for l in seg_laps)
    t1 = sum(l.get("duration_sec") or 0 for l in seg_laps)
    # Duration-weighted HR
    hr_num = 0.0
    hr_den = 0.0
    for lap in seg_laps:
        hr = lap.get("avg_hr")
        dur = lap.get("duration_sec") or 0
        if hr is not None and dur > 0:
            hr_num += hr * dur
            hr_den += dur
    seg_hr = (hr_num / hr_den) if hr_den > 0 else None
    return d1, float(t1), seg_hr


def project_activity(
    activity: dict,
    laps: list[dict],
    target_km: float,
    lthr: int = LTHR,
) -> Optional[dict]:
    """
    Compute a single projection point for an activity.
    Returns a dict or None if the activity doesn't qualify.

    Keys returned:
        date, activity_id, projected_sec, from_distance_km, from_type
    """
    # Gate: must be quality (type ∈ {interval, tempo, race})
    atype = activity.get("activity_type", "easy")
    if activity.get("is_quality", 0) != 1:
        return None

    dist = activity.get("distance_km") or 0.0
    dur = activity.get("duration_sec") or 0

    # Gate: distance and duration minimums
    if dist < 3.0 or dur < 600:
        return None

    # Step 1: race → use whole activity directly
    if atype == "race":
        proj = riegel(float(dur), dist, target_km)
        return {
            "date": activity.get("start_date_local"),
            "activity_id": activity.get("id"),
            "projected_sec": proj,
            "from_distance_km": round(dist, 2),
            "from_type": "race",
        }

    # Step 2: build effort segment
    seg_laps: list[dict] = []
    if laps:
        if atype == "tempo":
            seg_laps = _work_laps_for_tempo(laps)
        elif atype == "interval":
            seg_laps = _work_laps_for_interval(laps)

    if seg_laps:
        d1, t1, seg_hr = _segment_from_laps(seg_laps)
    else:
        d1, t1 = dist, float(dur)
        # Activity-level HR
        seg_hr = float(activity["avg_hr"]) if activity.get("avg_hr") is not None else None

    # Fall back to whole activity if segment too short
    if d1 < 2.0:
        d1, t1 = dist, float(dur)
        seg_hr = float(activity["avg_hr"]) if activity.get("avg_hr") is not None else None

    # Step 4: segment duration gate
    if t1 < 600:
        return None

    # Step 5: HR-ratio scaling
    ratio, _null_hr = _hr_ratio(seg_hr, lthr)
    t1_adj = t1 * ratio

    # Step 6: project
    if d1 <= 0:
        return None
    proj = riegel(t1_adj, d1, target_km)

    return {
        "date": activity.get("start_date_local"),
        "activity_id": activity.get("id"),
        "projected_sec": proj,
        "from_distance_km": round(d1, 2),
        "from_type": atype,
    }


def moving_average(points: list[dict]) -> list[dict]:
    """
    3-point trailing simple moving average over points[].projected_sec.
    Point 0 = itself; point 1 = mean(0,1); point i (i≥2) = mean(i-2, i-1, i).
    """
    trend = []
    for i, pt in enumerate(points):
        window = [points[j]["projected_sec"] for j in range(max(0, i - 2), i + 1)]
        avg = round(sum(window) / len(window))
        trend.append({"date": pt["date"], "projected_sec": avg})
    return trend


def format_hms(total_sec: int) -> str:
    """Format seconds to H:MM:SS string."""
    h = total_sec // 3600
    m = (total_sec % 3600) // 60
    s = total_sec % 60
    return f"{h}:{m:02d}:{s:02d}"


def format_hm(total_sec: int) -> str:
    """Format seconds to H:MM string (rounds to nearest minute)."""
    h = total_sec // 3600
    m = round((total_sec % 3600) / 60)
    if m == 60:
        h += 1
        m = 0
    return f"{h}:{m:02d}"

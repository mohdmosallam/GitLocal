"""
Session auto-classification. Pure functions operating on dicts/sqlite rows.

Inputs are plain dicts (activity fields) + list of lap dicts.
Output: activity_type str, is_quality int.
"""
from __future__ import annotations

import re
from typing import Optional

# Race keyword list (case-insensitive whole-word, per spec §5 errata)
_RACE_KEYWORDS = [
    "race", "marathon", "half marathon", "half-marathon", "halfmarathon",
    "5k", "10k", "parkrun", "ooredoo", "championship", "grand prix",
    "competition", "time trial", "tt",
]

# Build regex: each keyword as whole-word pattern
_RACE_PATTERNS = [
    re.compile(r'\b' + re.escape(kw) + r'\b', re.IGNORECASE)
    for kw in _RACE_KEYWORDS
]


def _title_is_race(title: Optional[str]) -> bool:
    if not title:
        return False
    for pat in _RACE_PATTERNS:
        if pat.search(title):
            return True
    return False


def _near_max_sustained(activity: dict, laps: list[dict]) -> bool:
    """≥60% of duration_sec spent in laps with avg_hr ≥ 178."""
    if not laps:
        return False
    total_dur = activity.get("duration_sec") or 0
    if total_dur <= 0:
        return False
    hi_dur = sum(
        (lap.get("duration_sec") or 0)
        for lap in laps
        if (lap.get("avg_hr") or 0) >= 178
    )
    return hi_dur / total_dur >= 0.60


def _has_structured_interval(laps: list[dict]) -> bool:
    """Structured: any lap has non-null step_type AND ≥1 Run + ≥1 Rest lap."""
    has_run = any(lap.get("step_type") == "Run" for lap in laps)
    has_rest = any(lap.get("step_type") in ("Rest",) for lap in laps)
    return has_run and has_rest


def _unstructured_interval(laps: list[dict]) -> bool:
    """Unstructured fallback: ≥3 laps with avg_hr ≥ 166 separated by laps with avg_hr < 150."""
    high_count = 0
    had_low = True  # start as if we had a low before
    for lap in laps:
        hr = lap.get("avg_hr")
        if hr is None:
            continue
        if hr >= 166:
            if had_low:
                high_count += 1
                had_low = False
        elif hr < 150:
            had_low = True
    return high_count >= 3


def _pace_alternating_interval(laps: list[dict]) -> bool:
    """Pace-based fallback for synced Garmin data: splits carry no step types,
    and HR-based recovery detection fails in heat (HR rarely drops below 150
    during short recoveries). Detects ≥3 work laps each adjacent to a recovery
    lap at least 60 s/km slower."""
    paced = [
        l for l in laps
        if (l.get("pace_sec_per_km") or 0) > 0 and (l.get("duration_sec") or 0) >= 30
    ]
    if len(paced) < 5:  # at least 3 work + 2 recovery laps
        return False
    paces = [l["pace_sec_per_km"] for l in paced]
    work = 0
    for i, p in enumerate(paces):
        neighbors = [paces[j] for j in (i - 1, i + 1) if 0 <= j < len(paces)]
        if neighbors and any(n - p >= 60 for n in neighbors):
            work += 1
    return work >= 3


def _sustained_tempo_segment(activity: dict, laps: list[dict]) -> bool:
    """
    True if there is a contiguous block of laps where avg_hr ∈ [166,178]
    lasting ≥ 900 s (15 min). Also classifies if > 1800 s (sustained).
    If no laps: fall back to activity-level check.
    """
    if laps:
        max_seg = 0
        current_seg = 0
        for lap in laps:
            hr = lap.get("avg_hr")
            if hr is not None and 166 <= hr <= 178:
                current_seg += lap.get("duration_sec") or 0
            else:
                if current_seg > max_seg:
                    max_seg = current_seg
                current_seg = 0
        if current_seg > max_seg:
            max_seg = current_seg
        return max_seg >= 900  # ≥15 min; >30 min still qualifies
    else:
        # Activity-level fallback
        avg_hr = activity.get("avg_hr")
        dur = activity.get("duration_sec") or 0
        if avg_hr is None:
            return False
        return 166 <= avg_hr <= 178 and 900 <= dur <= 2400


def classify(activity: dict, laps: list[dict]) -> tuple[str, int]:
    """
    Classify an activity.
    Returns (activity_type, is_quality).
    Skips classification if type_overridden=1; returns existing values.
    """
    if activity.get("type_overridden", 0):
        atype = activity.get("activity_type", "easy")
        is_quality = 1 if atype in ("interval", "tempo", "race") else 0
        return atype, is_quality

    dist = activity.get("distance_km", 0) or 0
    title = activity.get("title")

    # Step 1: race
    if _title_is_race(title) or (
        _near_max_sustained(activity, laps) and dist >= 5
    ):
        return "race", 1

    # Step 2: interval
    if laps:
        if _has_structured_interval(laps):
            return "interval", 1
        if _unstructured_interval(laps):
            return "interval", 1
        # Pace alternation only below long-run distance, so a 20 km+ run
        # with a few surges stays a long run.
        if dist < 20.0 and _pace_alternating_interval(laps):
            return "interval", 1

    # Step 3: long — distance wins over an embedded tempo segment: a 20 km+
    # run with 15–30 min in the tempo HR band is still a long run (HR drift
    # in heat makes such segments common in genuinely easy-paced long runs).
    if dist >= 20.0:
        return "long", 0

    # Step 4: tempo
    if _sustained_tempo_segment(activity, laps):
        return "tempo", 1

    # Step 5: easy
    return "easy", 0

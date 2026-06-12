"""
Heat-rules engine. Pure function, no external dependencies.
Input: activity dict (after classification). Output: heat_violation str | None.
"""
from __future__ import annotations

from typing import Optional


def check_heat(activity: dict) -> Optional[str]:
    """
    Apply heat rules in priority order. First match wins.
    Returns a violation message string, or None.

    Rules:
    1. is_quality=1 AND avg_temp_c >= 34
    2. activity_type='long' AND avg_temp_c >= 38
    3. avg_temp_c >= 38 AND distance_km > 6
    """
    temp = activity.get("avg_temp_c")
    if temp is None:
        return None

    is_quality = activity.get("is_quality", 0)
    activity_type = activity.get("activity_type", "easy")
    distance_km = activity.get("distance_km") or 0.0

    # Rule 1: quality session at ≥34°C
    if is_quality and temp >= 34:
        return f"Heat: quality session at {temp:.1f}°C (≥34°C limit)."

    # Rule 2: long run at ≥38°C
    if activity_type == "long" and temp >= 38:
        return f"Heat: long run at {temp:.1f}°C (≥38°C limit)."

    # Rule 3: any run >6 km at ≥38°C
    if temp >= 38 and distance_km > 6:
        return f"Heat: {distance_km:.1f} km run at {temp:.1f}°C (>6 km above 38°C)."

    return None

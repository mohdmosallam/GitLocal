"""
Dataclasses / TypedDicts for activity, lap, etc.
Used as typed intermediate representations when passing data between layers.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Lap:
    lap_index: int
    step_type: Optional[str] = None
    distance_km: Optional[float] = None
    duration_sec: Optional[int] = None
    pace_sec_per_km: Optional[float] = None
    avg_hr: Optional[int] = None
    max_hr: Optional[int] = None
    avg_cadence_spm: Optional[int] = None
    avg_power_w: Optional[int] = None
    avg_temp_c: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "lap_index": self.lap_index,
            "step_type": self.step_type,
            "distance_km": self.distance_km,
            "duration_sec": self.duration_sec,
            "pace_sec_per_km": self.pace_sec_per_km,
            "avg_hr": self.avg_hr,
            "max_hr": self.max_hr,
            "avg_cadence_spm": self.avg_cadence_spm,
            "avg_power_w": self.avg_power_w,
            "avg_temp_c": self.avg_temp_c,
        }


@dataclass
class Activity:
    source: str  # 'garmin' | 'upload'
    start_time_utc: str
    start_date_local: str
    distance_km: float
    duration_sec: int

    garmin_activity_id: Optional[int] = None
    title: Optional[str] = None
    avg_pace_sec_per_km: Optional[float] = None
    avg_hr: Optional[int] = None
    max_hr: Optional[int] = None
    avg_cadence_spm: Optional[int] = None
    avg_power_w: Optional[int] = None
    avg_temp_c: Optional[float] = None
    activity_type: str = "easy"
    type_overridden: int = 0
    is_quality: int = 0
    heat_violation: Optional[str] = None
    raw_json: Optional[str] = None

    laps: list[Lap] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "garmin_activity_id": self.garmin_activity_id,
            "source": self.source,
            "title": self.title,
            "start_time_utc": self.start_time_utc,
            "start_date_local": self.start_date_local,
            "distance_km": round(self.distance_km, 2),
            "duration_sec": self.duration_sec,
            "avg_pace_sec_per_km": self.avg_pace_sec_per_km,
            "avg_hr": self.avg_hr,
            "max_hr": self.max_hr,
            "avg_cadence_spm": self.avg_cadence_spm,
            "avg_power_w": self.avg_power_w,
            "avg_temp_c": self.avg_temp_c,
            "activity_type": self.activity_type,
            "type_overridden": self.type_overridden,
            "is_quality": self.is_quality,
            "heat_violation": self.heat_violation,
        }

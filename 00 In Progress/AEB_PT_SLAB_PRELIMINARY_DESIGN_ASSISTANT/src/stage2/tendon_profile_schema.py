"""Stage 2A tendon profile data structures and geometry checks.

Stage 2A preparation only. No PT design acceptance has been performed.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Any

from stage2.tendon_zone_schema import TendonZone


@dataclass(frozen=True)
class SpanProfile:
    profile_id: str
    zone_id: str
    span_id: str
    span_length_l_m: float
    high_point_e_mm: float
    low_point_e_mm: float
    drape_a_mm: float
    inflection_ratio_left: float
    inflection_ratio_right: float
    minimum_radius_m: float
    cover_check_status: str
    notes: str
    calculated_span_length_m: float
    calculated_drape_m: float
    estimated_profile_radius_m: float
    radius_check_status: str
    high_low_consistency_status: str

    @classmethod
    def from_row(cls, row: dict[str, Any], zones_by_id: dict[str, TendonZone]) -> "SpanProfile":
        zone_id = str(row.get("Zone_ID", "")).strip()
        zone = zones_by_id.get(zone_id)
        input_l = _num(row.get("Span_Length_L_m"), 0.0)
        calculated_l = input_l if input_l > 0 else _zone_length(zone)
        high_e = _num(row.get("High_Point_e_mm", row.get("High_Point_Left_e_mm")), 0.0)
        low_e = _num(row.get("Low_Point_e_mm", row.get("Low_Point_Mid_e_mm")), 0.0)
        input_drape_mm = _num(row.get("Drape_a_mm"), 0.0)
        drape_mm = input_drape_mm if input_drape_mm > 0 else abs(low_e - high_e)
        drape_m = drape_mm / 1000.0
        estimated_radius = _estimated_radius(calculated_l, drape_m)
        min_radius = _num(row.get("Minimum_Radius_m"), 0.0)
        return cls(
            profile_id=str(row.get("Profile_ID", "")).strip(),
            zone_id=zone_id,
            span_id=str(row.get("Span_ID", "")).strip(),
            span_length_l_m=input_l,
            high_point_e_mm=high_e,
            low_point_e_mm=low_e,
            drape_a_mm=input_drape_mm,
            inflection_ratio_left=_num(row.get("Inflection_Ratio_Left"), 0.0),
            inflection_ratio_right=_num(row.get("Inflection_Ratio_Right"), 0.0),
            minimum_radius_m=min_radius,
            cover_check_status=str(row.get("Cover_Check_Status", "")).strip(),
            notes=str(row.get("Notes", "") or "").strip(),
            calculated_span_length_m=calculated_l,
            calculated_drape_m=drape_m,
            estimated_profile_radius_m=estimated_radius,
            radius_check_status="PASS" if min_radius >= 1.5 and estimated_radius >= min_radius else "WARN",
            high_low_consistency_status="PASS" if low_e > high_e and drape_mm > 0 else "WARN",
        )

    def validate(self) -> list[str]:
        warnings: list[str] = []
        if not self.profile_id:
            warnings.append("Profile_ID is required.")
        if self.calculated_span_length_m <= 0:
            warnings.append(f"{self.profile_id}: span length L must be positive.")
        if self.calculated_drape_m <= 0:
            warnings.append(f"{self.profile_id}: drape a must be positive.")
        if self.minimum_radius_m < 1.5:
            warnings.append(f"{self.profile_id}: Minimum_Radius_m must be at least 1.5 m.")
        if self.cover_check_status.upper() == "FAIL":
            warnings.append(f"{self.profile_id}: cover check status is FAIL.")
        return warnings


@dataclass(frozen=True)
class TendonProfile:
    zone_id: str
    spans: list[SpanProfile]

    @property
    def total_length_m(self) -> float:
        return sum(span.calculated_span_length_m for span in self.spans)


def build_span_profiles(
    rows: list[dict[str, Any]],
    zones: list[TendonZone],
) -> list[SpanProfile]:
    zones_by_id = {zone.zone_id: zone for zone in zones}
    return [SpanProfile.from_row(row, zones_by_id) for row in rows]


def build_profiles_by_zone(spans: list[SpanProfile]) -> list[TendonProfile]:
    by_zone: dict[str, list[SpanProfile]] = {}
    for span in spans:
        by_zone.setdefault(span.zone_id, []).append(span)
    return [TendonProfile(zone_id=zone_id, spans=zone_spans) for zone_id, zone_spans in by_zone.items()]


def _zone_length(zone: TendonZone | None) -> float:
    if zone is None:
        return 0.0
    return sqrt((zone.end_x_m - zone.start_x_m) ** 2 + (zone.end_y_m - zone.start_y_m) ** 2)


def _estimated_radius(length_m: float, drape_m: float) -> float:
    if length_m <= 0 or drape_m <= 0:
        return 0.0
    return (length_m**2) / (8.0 * drape_m) + drape_m / 2.0


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default

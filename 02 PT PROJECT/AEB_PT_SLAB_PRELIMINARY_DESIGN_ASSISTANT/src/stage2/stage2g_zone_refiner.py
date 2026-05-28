"""Stage 2G refined tendon-zone builder.

Stage 2G review package only. No SAFE write and no PT design acceptance has
been performed.
"""

from __future__ import annotations

from math import sqrt
from typing import Any


STAGE2G_NOTE = (
    "Stage 2G review package only. No PT design acceptance has been performed."
)
STAGE2G_LONG_NOTE = (
    "Stage 2G refined tendon zoning/profile/equivalent-load review package only. "
    "No SAFE write and no PT design acceptance performed."
)
ALLOWED_SYSTEMS = {"XF10-12.7mm Bonded", "XF20-12.7mm Bonded"}
EXPECTED_STRANDS_PER_DUCT = {"XF10-12.7mm Bonded": 3, "XF20-12.7mm Bonded": 5}
KNOWN_CORE_LABELS = {"X_002", "Y_005", "Y_006", "Y_007", "Y_008", "Y_009"}


def refine_tendon_zones(
    stage2f_zones: list[dict[str, Any]],
    stage2e_spans: list[dict[str, Any]],
    stage2e_zones: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Create refined engineer-review zone rows from accepted Stage 2F zones."""

    span_by_zone = _span_by_zone(stage2e_spans, stage2e_zones)
    rows: list[dict[str, Any]] = []
    for idx, zone in enumerate(stage2f_zones, start=1):
        zone_id = str(zone.get("Zone_ID") or "").strip()
        if _is_known_core(zone_id):
            continue
        direction = str(zone.get("Direction") or "").strip()
        zone_type = _zone_type(zone)
        tendon_system = _default_system(zone_type, direction, zone.get("Tendon_System"))
        strands_per_duct = EXPECTED_STRANDS_PER_DUCT.get(tendon_system)
        band_count = _int_or_default(zone.get("Band_Count"), 1)
        ducts_per_band = _int_or_default(zone.get("Ducts_Per_Band"), 1)
        strands_total = strands_per_duct * band_count * ducts_per_band if strands_per_duct else None
        span_row = span_by_zone.get(zone_id, {})
        length = _num_or_none(span_row.get("Span_Length_m")) or _zone_length(zone)
        rows.append(
            {
                "Stage2G_Zone_ID": f"S2G-{idx:03d}",
                "Source_Stage2F_Zone_ID": zone_id,
                "Floor_ID": zone.get("Floor_ID") or "Typical Floors 2 to 10",
                "Zone_Name": f"Refined {zone.get('Zone_Name') or zone_id}",
                "Direction": direction,
                "Zone_Type": zone_type,
                "Tendon_System": tendon_system,
                "Engineer_Override_Tendon_System": "",
                "Duct_Type": zone.get("Duct_Type") or "CCL bonded oval duct",
                "Strands_Per_Duct": strands_per_duct,
                "Band_Count": band_count,
                "Ducts_Per_Band": ducts_per_band,
                "Strands_Total": strands_total,
                "Zone_Width_m": _round_or_none(_num_or_none(zone.get("Zone_Width_m"))),
                "Tributary_Width_m": _round_or_none(_num_or_none(zone.get("Tributary_Width_m"))),
                "Start_X_m": _round_or_none(_num_or_none(zone.get("Start_X_m"))),
                "Start_Y_m": _round_or_none(_num_or_none(zone.get("Start_Y_m"))),
                "End_X_m": _round_or_none(_num_or_none(zone.get("End_X_m"))),
                "End_Y_m": _round_or_none(_num_or_none(zone.get("End_Y_m"))),
                "Span_Length_L_m": _round_or_none(length),
                "Span_Count": _int_or_default(zone.get("Span_Count"), 1),
                "Source_Span_ID": span_row.get("Span_ID"),
                "Confidence": zone.get("Confidence") or span_row.get("Confidence") or "MEDIUM",
                "Engineer_Confirmed": "NO",
                "Review_Status": "Engineer review required",
                "Source": "STAGE2F_ACCEPTED_FINAL_TENDON_ZONES",
                "Notes": (
                    "Stage 2G refined review row from accepted Stage 2F retained bay. "
                    "No SAFE write and no PT design acceptance has been performed."
                ),
            }
        )
    return rows


def _span_by_zone(stage2e_spans: list[dict[str, Any]], stage2e_zones: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    mapping: dict[str, dict[str, Any]] = {}
    for idx, zone in enumerate(stage2e_zones):
        zone_id = str(zone.get("Zone_ID") or "").strip()
        if not zone_id:
            continue
        span = stage2e_spans[idx] if idx < len(stage2e_spans) else {}
        mapping[zone_id] = span
    return mapping


def _zone_type(zone: dict[str, Any]) -> str:
    zone_type = str(zone.get("Zone_Type") or "").strip()
    if zone_type:
        return zone_type
    return "Banded" if str(zone.get("Direction") or "").upper() == "Y" else "Distributed"


def _default_system(zone_type: str, direction: str, current: Any) -> str:
    current_text = str(current or "").strip()
    if current_text in ALLOWED_SYSTEMS:
        return current_text
    if zone_type == "Banded" or direction.upper() == "Y":
        return "XF20-12.7mm Bonded"
    return "XF10-12.7mm Bonded"


def _zone_length(zone: dict[str, Any]) -> float | None:
    sx = _num_or_none(zone.get("Start_X_m"))
    sy = _num_or_none(zone.get("Start_Y_m"))
    ex = _num_or_none(zone.get("End_X_m"))
    ey = _num_or_none(zone.get("End_Y_m"))
    if None in (sx, sy, ex, ey):
        return None
    return sqrt((ex - sx) ** 2 + (ey - sy) ** 2)


def _is_known_core(zone_id: str) -> bool:
    return any(zone_id.endswith(label) for label in KNOWN_CORE_LABELS)


def _int_or_default(value: Any, default: int) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _num_or_none(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _round_or_none(value: float | None) -> float | None:
    return None if value is None else round(value, 4)

"""Stage 2G refined tendon-profile builder."""

from __future__ import annotations

from typing import Any


def refine_tendon_profiles(
    refined_zones: list[dict[str, Any]],
    stage2e_profiles: list[dict[str, Any]],
    stage2e_load_targets: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    profiles_by_zone = {str(row.get("Zone_ID") or ""): row for row in stage2e_profiles}
    targets_by_zone = {str(row.get("Zone_ID") or ""): row for row in stage2e_load_targets}
    rows: list[dict[str, Any]] = []
    for zone in refined_zones:
        source_zone_id = str(zone.get("Source_Stage2F_Zone_ID") or "")
        source_profile = profiles_by_zone.get(source_zone_id, {})
        target = targets_by_zone.get(source_zone_id, {})
        thickness_mm = _num_or_none(target.get("Slab_Thickness_mm"))
        cover_top = _num_or_default(source_profile.get("Cover_Top_mm"), 30.0)
        cover_bottom = _num_or_default(source_profile.get("Cover_Bottom_mm"), 30.0)
        duct_height = 20.0
        drape = _num_or_none(source_profile.get("Drape_a_mm"))
        status, notes = _profile_status(thickness_mm, cover_top, cover_bottom, duct_height, drape)
        high_left = _num_or_none(source_profile.get("High_Point_Left_e_mm"))
        low_mid = _num_or_none(source_profile.get("Low_Point_Mid_e_mm"))
        high_right = _num_or_none(source_profile.get("High_Point_Right_e_mm"))
        e_end = _num_or_none(source_profile.get("End_Eccentricity_e_end_mm"))
        rows.append(
            {
                "Profile_ID": f"{zone['Stage2G_Zone_ID']}_PR01",
                "Stage2G_Zone_ID": zone["Stage2G_Zone_ID"],
                "Source_Stage2F_Zone_ID": source_zone_id,
                "Source_Profile_ID": source_profile.get("Profile_ID"),
                "Span_ID": source_profile.get("Span_ID") or zone.get("Source_Span_ID"),
                "Span_Length_L_m": zone.get("Span_Length_L_m"),
                "High_Point_Left_e_mm": _round_or_none(high_left),
                "Low_Point_Mid_e_mm": _round_or_none(low_mid),
                "High_Point_Right_e_mm": _round_or_none(high_right),
                "Drape_a_mm": _round_or_none(drape),
                "End_Eccentricity_e_end_mm": _round_or_none(e_end),
                "Inflection_Ratio_Left": _num_or_default(source_profile.get("Inflection_Ratio_Left"), 0.10),
                "Inflection_Ratio_Right": _num_or_default(source_profile.get("Inflection_Ratio_Right"), 0.10),
                "Minimum_Radius_m": _num_or_default(source_profile.get("Minimum_Radius_m"), 1.5),
                "Cover_Top_mm": cover_top,
                "Cover_Bottom_mm": cover_bottom,
                "Duct_Height_mm": duct_height,
                "Slab_Thickness_mm": _round_or_none(thickness_mm),
                "Profile_Source": "STAGE2G_REFINED_FROM_STAGE2E_PROFILE",
                "Engineer_Confirmed": "NO",
                "Profile_Status": status,
                "Review_Status": "Engineer review required",
                "Notes": notes,
            }
        )
    return rows


def _profile_status(
    thickness_mm: float | None,
    cover_top: float,
    cover_bottom: float,
    duct_height: float,
    drape: float | None,
) -> tuple[str, str]:
    if thickness_mm is None or not (100.0 <= thickness_mm <= 1000.0):
        return "FAIL", "Slab thickness is unavailable or outside 100-1000 mm."
    if drape is None or drape <= 0:
        return "FAIL", "Drape is not positive."
    max_allowed = thickness_mm - cover_top - cover_bottom - duct_height
    if drape > max_allowed:
        return "FAIL", f"Drape exceeds slab thickness less covers and duct height. Max allowed: {max_allowed:.1f} mm."
    if drape > 300.0:
        return "WARN", "Drape exceeds preferred 300 mm limit and needs explicit engineer confirmation."
    return "OK", "Stage 2G refined preliminary profile only. No PT design acceptance has been performed."


def _num_or_default(value: Any, default: float) -> float:
    number = _num_or_none(value)
    return default if number is None else number


def _num_or_none(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _round_or_none(value: float | None) -> float | None:
    return None if value is None else round(value, 4)

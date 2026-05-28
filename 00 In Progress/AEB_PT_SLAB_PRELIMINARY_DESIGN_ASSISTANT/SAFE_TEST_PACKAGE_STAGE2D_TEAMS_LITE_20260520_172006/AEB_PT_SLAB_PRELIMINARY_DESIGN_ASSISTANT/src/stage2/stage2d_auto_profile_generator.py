"""Automatic tendon-profile generation for Stage 2D."""

from __future__ import annotations

from math import sqrt
from typing import Any


def generate_auto_tendon_profiles(
    zones: list[dict[str, Any]],
    geometry: dict[str, Any],
    settings: dict[str, Any],
) -> list[dict[str, Any]]:
    thickness_mm = _num_or_none(geometry.get("slab_thickness_mm"))
    cover_top = float(settings.get("default_slab_top_cover_mm") or 30.0)
    cover_bottom = float(settings.get("default_slab_bottom_cover_mm") or 30.0)
    duct_height = float(settings.get("nominal_duct_height_mm") or 20.0)
    max_preferred_drape = float(settings.get("max_preferred_drape_mm") or 300.0)
    profile_values = _profile_values(thickness_mm, cover_top, cover_bottom, duct_height, max_preferred_drape)
    rows: list[dict[str, Any]] = []
    for idx, zone in enumerate(zones, start=1):
        span_length = _zone_length(zone)
        confidence = "LOW" if profile_values["status"] == "FAIL" else zone.get("Confidence", "LOW")
        rows.append(
            {
                "Profile_ID": f"{zone['Zone_ID']}_PR01",
                "Zone_ID": zone["Zone_ID"],
                "Span_ID": zone.get("Source_Span_ID") or f"AUTO-SPAN-{idx:03d}",
                "Span_Length_L_m": round(span_length, 4),
                "High_Point_Left_e_mm": profile_values["high_e_mm"],
                "Low_Point_Mid_e_mm": profile_values["low_e_mm"],
                "High_Point_Right_e_mm": profile_values["high_e_mm"],
                "Drape_a_mm": profile_values["drape_a_mm"],
                "End_Eccentricity_e_end_mm": profile_values["high_e_mm"],
                "Inflection_Ratio_Left": settings.get("default_inflection_ratio_left", 0.10),
                "Inflection_Ratio_Right": settings.get("default_inflection_ratio_right", 0.10),
                "Minimum_Radius_m": settings.get("default_minimum_radius_m", 1.5),
                "Cover_Top_mm": cover_top,
                "Cover_Bottom_mm": cover_bottom,
                "Profile_Source": "AUTO_FROM_SAFE_GEOMETRY",
                "Engineer_Confirmed": "NO",
                "Notes": "Auto-generated preliminary profile. Not a final tendon profile. " + profile_values["notes"],
                "Auto_Generation_Method": "slab thickness and cover based preliminary drape",
                "Confidence": confidence,
                "Review_Status": "Engineer review required",
                "Profile_Status": profile_values["status"],
                "Thickness_Source": geometry.get("slab_thickness_source", "Invalid"),
            }
        )
    return rows


def _zone_length(zone: dict[str, Any]) -> float:
    sx = float(zone.get("Start_X_m") or 0.0)
    sy = float(zone.get("Start_Y_m") or 0.0)
    ex = float(zone.get("End_X_m") or 0.0)
    ey = float(zone.get("End_Y_m") or 0.0)
    return sqrt((ex - sx) ** 2 + (ey - sy) ** 2)


def _profile_values(
    thickness_mm: float | None,
    cover_top_mm: float,
    cover_bottom_mm: float,
    duct_height_mm: float,
    max_preferred_drape_mm: float,
) -> dict[str, Any]:
    if thickness_mm is None or not (100.0 <= thickness_mm <= 1000.0):
        return {
            "high_e_mm": None,
            "low_e_mm": None,
            "drape_a_mm": None,
            "status": "FAIL",
            "notes": "Invalid slab thickness; drape was not generated.",
        }
    max_allowed_drape = thickness_mm - cover_top_mm - cover_bottom_mm - duct_height_mm
    if max_allowed_drape <= 0:
        return {
            "high_e_mm": None,
            "low_e_mm": None,
            "drape_a_mm": None,
            "status": "FAIL",
            "notes": "Cover and duct depth exceed slab thickness; drape was not generated.",
        }
    drape = min(100.0, max_allowed_drape, max_preferred_drape_mm)
    if drape <= 0 or drape > max_allowed_drape or drape > max_preferred_drape_mm:
        return {
            "high_e_mm": None,
            "low_e_mm": None,
            "drape_a_mm": None,
            "status": "FAIL",
            "notes": "Computed drape is outside realistic limits.",
        }
    high_e = cover_top_mm
    low_e = high_e + drape
    return {
        "high_e_mm": round(high_e, 3),
        "low_e_mm": round(low_e, 3),
        "drape_a_mm": round(drape, 3),
        "status": "OK",
        "notes": f"Drape limited by slab thickness {thickness_mm:.1f} mm, cover, duct height, and preferred max {max_preferred_drape_mm:.1f} mm.",
    }


def _num_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

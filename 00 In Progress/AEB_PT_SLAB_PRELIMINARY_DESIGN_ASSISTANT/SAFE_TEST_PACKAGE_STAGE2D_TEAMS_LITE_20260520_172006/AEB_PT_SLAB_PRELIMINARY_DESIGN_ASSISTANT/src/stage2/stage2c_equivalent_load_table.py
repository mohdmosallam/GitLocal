"""Calculate Stage 2C real tendon zoning review tables.

Stage 2C real tendon zoning input preparation only. No SAFE write and no PT
design acceptance has been performed.
"""

from __future__ import annotations

from typing import Any

from stage2.stage2c_input_reader import STAGE2C_NOTE
from stage2.stage2c_zone_builder import Stage2CLoadTarget, Stage2CProfile, Stage2CTendonSystem, Stage2CZone


def build_zone_summary(
    zones: list[Stage2CZone],
    profiles: list[Stage2CProfile],
    systems: dict[str, Stage2CTendonSystem],
) -> list[dict[str, Any]]:
    profiles_by_zone = _profiles_by_zone(profiles)
    rows: list[dict[str, Any]] = []
    for zone in zones:
        system = systems.get(zone.tendon_system)
        row_status, row_notes = _zone_status(zone)
        rows.append(
            {
                "Stage_Note": STAGE2C_NOTE,
                "Zone_ID": zone.zone_id,
                "Floor_ID": zone.floor_id,
                "Zone_Name": zone.zone_name,
                "Direction": zone.direction,
                "Zone_Type": zone.zone_type,
                "Tendon_System": zone.tendon_system,
                "Duct_Type": zone.duct_type,
                "Strands_Per_Duct": zone.strands_per_duct,
                "Band_Count": zone.band_count,
                "Ducts_Per_Band": zone.ducts_per_band,
                "Strands_Total_Input": zone.strands_total,
                "Strands_Total_Calculated": zone.calculated_strands_total,
                "Span_Count_Input": zone.span_count,
                "Profile_Row_Count": len(profiles_by_zone.get(zone.zone_id, [])),
                "Zone_Length_m": round(zone.calculated_length_m, 3),
                "Zone_Width_m": zone.zone_width_m,
                "Tributary_Width_m": zone.tributary_width_m,
                "Sustained_Load_kPa": zone.sustained_load_kpa,
                "Balance_Target_Selected_Percent": zone.balance_target_selected_percent,
                "System_fpu_MPa": system.fpu_mpa if system else None,
                "System_fse_MPa": system.fse_mpa if system else None,
                "System_Aps_mm2": system.aps_mm2 if system else None,
                "Engineer_Confirmed": zone.engineer_confirmed,
                "Row_Status": row_status,
                "Status_Notes": row_notes,
                "Source": zone.source,
                "Notes": zone.notes,
            }
        )
    return rows


def build_balance_targets(
    zones: list[Stage2CZone],
    load_targets: dict[str, Stage2CLoadTarget],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for zone in zones:
        target = load_targets.get(zone.zone_id)
        if target is None:
            rows.append(
                {
                    "Stage_Note": STAGE2C_NOTE,
                    "Zone_ID": zone.zone_id,
                    "Status": "WARN",
                    "Warning": "No REAL_ZONE_LOAD_TARGETS row found for this real zone.",
                }
            )
            continue
        status, warning = _target_status(target)
        rows.append(
            {
                "Stage_Note": STAGE2C_NOTE,
                "Zone_ID": zone.zone_id,
                "Self_Weight_kPa": target.self_weight_kpa,
                "SDL_kPa": target.sdl_kpa,
                "Sustained_Load_kPa": target.sustained_load_kpa,
                "Balance_Target_Min_Percent": target.balance_target_min_percent,
                "Balance_Target_Max_Percent": target.balance_target_max_percent,
                "Balance_Target_Selected_Percent": target.balance_target_selected_percent,
                "Target_Balance_Load_kPa": _round_or_none(target.target_balance_load_kpa),
                "Engineer_Confirmed": target.engineer_confirmed,
                "Status": status,
                "Warning": warning,
                "Source": target.source,
                "Notes": target.notes,
            }
        )
    return rows


def build_equivalent_load_rows(
    zones: list[Stage2CZone],
    profiles: list[Stage2CProfile],
    systems: dict[str, Stage2CTendonSystem],
    load_targets: dict[str, Stage2CLoadTarget],
) -> list[dict[str, Any]]:
    zones_by_id = {zone.zone_id: zone for zone in zones}
    rows: list[dict[str, Any]] = []
    for profile in profiles:
        zone = zones_by_id.get(profile.zone_id)
        if zone is None:
            continue
        system = systems.get(zone.tendon_system)
        if system is None:
            continue

        target = load_targets.get(zone.zone_id)
        strands_total = zone.calculated_strands_total
        pe_per_strand_kn = system.fse_mpa * system.aps_mm2 / 1000.0
        pe_total_kn = pe_per_strand_kn * strands_total if strands_total is not None else None
        drape_m = profile.drape_a_m
        length_m = profile.span_length_l_m
        e_end_m = profile.e_end_m
        wp_kn_per_m = None
        anchor_moment = None
        if pe_total_kn is not None and drape_m is not None and length_m and length_m > 0:
            wp_kn_per_m = 8.0 * pe_total_kn * drape_m / (length_m**2)
        if pe_total_kn is not None and e_end_m is not None:
            anchor_moment = pe_total_kn * e_end_m

        sustained = _target_sustained_load(zone, target)
        selected_percent = _target_selected_percent(zone, target)
        target_balance_load = None
        if sustained is not None and selected_percent is not None:
            target_balance_load = sustained * selected_percent / 100.0

        wp_kpa_equiv = None
        actual_ratio = None
        if wp_kn_per_m is not None and zone.tributary_width_m and zone.tributary_width_m > 0:
            wp_kpa_equiv = wp_kn_per_m / zone.tributary_width_m
            if sustained and sustained > 0:
                actual_ratio = wp_kpa_equiv / sustained

        all_confirmed = zone.is_engineer_confirmed and profile.is_engineer_confirmed and bool(target and target.is_engineer_confirmed)
        balance_status, balance_note = _balance_status(zone, profile, target, sustained, wp_kpa_equiv, actual_ratio)

        rows.append(
            {
                "Stage_Note": STAGE2C_NOTE,
                "Zone_ID": zone.zone_id,
                "Profile_ID": profile.profile_id,
                "Span_ID": profile.span_id,
                "Direction": zone.direction,
                "Zone_Type": zone.zone_type,
                "Tendon_System": zone.tendon_system,
                "Band_Count": zone.band_count,
                "Ducts_Per_Band": zone.ducts_per_band,
                "Strands_Per_Duct": zone.strands_per_duct,
                "Strands_Total": strands_total,
                "Pe_per_strand_kN": round(pe_per_strand_kn, 3),
                "Pe_total_kN": _round_or_none(pe_total_kn),
                "Drape_a_m": _round_or_none(drape_m),
                "Span_Length_L_m": length_m,
                "wp_kN_per_m": _round_or_none(wp_kn_per_m),
                "Anchor_P_kN": _round_or_none(pe_total_kn),
                "End_Eccentricity_e_end_m": _round_or_none(e_end_m),
                "Anchor_M_kNm": _round_or_none(anchor_moment),
                "Tributary_Width_m": zone.tributary_width_m,
                "wp_kPa_equiv": _round_or_none(wp_kpa_equiv),
                "Sustained_Load_kPa": sustained,
                "Balance_Target_Selected_Percent": selected_percent,
                "Target_Balance_Load_kPa": _round_or_none(target_balance_load),
                "Balance_Ratio_Actual": round(actual_ratio, 4) if actual_ratio is not None else None,
                "Balance_Ratio_Check": balance_status,
                "Balance_Ratio_Note": balance_note,
                "Engineer_Confirmed_All": all_confirmed,
                "Calculation_Status": "FOR_REVIEW_CONFIRMED" if all_confirmed else "FOR_REVIEW_UNCONFIRMED",
                "Sign_Convention_Note": "Positive wp is uplift magnitude for review. No SAFE load is applied in Stage 2C.",
                "SAFE_Write_Status": "NOT_APPLIED_STAGE2C",
            }
        )
    return rows


def _profiles_by_zone(profiles: list[Stage2CProfile]) -> dict[str, list[Stage2CProfile]]:
    grouped: dict[str, list[Stage2CProfile]] = {}
    for profile in profiles:
        grouped.setdefault(profile.zone_id, []).append(profile)
    return grouped


def _zone_status(zone: Stage2CZone) -> tuple[str, str]:
    warnings = []
    if not zone.is_engineer_confirmed:
        warnings.append("Engineer confirmation is not YES.")
    if zone.zone_type == "Manual_Review":
        warnings.append("Zone type requires manual review.")
    if zone.tributary_width_m is None or zone.tributary_width_m <= 0:
        warnings.append("Tributary width is missing or zero.")
    if zone.sustained_load_kpa is None or zone.sustained_load_kpa <= 0:
        warnings.append("Sustained load is missing or zero.")
    if zone.band_count is None or zone.ducts_per_band is None:
        warnings.append("Band_Count or Ducts_Per_Band is missing.")
    return ("WARN", " ".join(warnings)) if warnings else ("READY", "Real zone row has required review inputs.")


def _target_status(target: Stage2CLoadTarget) -> tuple[str, str]:
    warnings = []
    if not target.is_engineer_confirmed:
        warnings.append("Engineer confirmation is not YES.")
    if target.sustained_load_kpa is None or target.sustained_load_kpa <= 0:
        warnings.append("Sustained load is missing or zero.")
    if warnings:
        return "WARN", " ".join(warnings)
    return "READY", "Load target row has required review inputs."


def _target_sustained_load(zone: Stage2CZone, target: Stage2CLoadTarget | None) -> float | None:
    if target and target.sustained_load_kpa is not None:
        return target.sustained_load_kpa
    return zone.sustained_load_kpa


def _target_selected_percent(zone: Stage2CZone, target: Stage2CLoadTarget | None) -> float | None:
    if target:
        return target.balance_target_selected_percent
    return zone.balance_target_selected_percent


def _balance_status(
    zone: Stage2CZone,
    profile: Stage2CProfile,
    target: Stage2CLoadTarget | None,
    sustained: float | None,
    wp_kpa_equiv: float | None,
    actual_ratio: float | None,
) -> tuple[str, str]:
    if zone.tributary_width_m is None or zone.tributary_width_m <= 0:
        return "WARN", "Tributary width is required before balance-ratio judgment."
    if sustained is None or sustained <= 0:
        return "WARN", "Sustained load is required before balance-ratio judgment."
    if not zone.is_engineer_confirmed or not profile.is_engineer_confirmed or not (target and target.is_engineer_confirmed):
        return "WARN", "Engineer confirmation is required before balance-ratio judgment."
    if wp_kpa_equiv is None or actual_ratio is None:
        return "WARN", "Balance ratio could not be calculated from available inputs."
    return "FOR_REVIEW", "Actual ratio is a preparation value only, not an acceptance check."


def _round_or_none(value: float | None) -> float | None:
    if value is None:
        return None
    return round(value, 4)

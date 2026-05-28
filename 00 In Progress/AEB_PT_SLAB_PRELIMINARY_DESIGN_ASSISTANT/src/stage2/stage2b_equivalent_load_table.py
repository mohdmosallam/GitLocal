"""Calculate Stage 2B equivalent load preparation tables.

Stage 2B real tendon zoning preparation only. No PT design acceptance has been performed.
"""

from __future__ import annotations

from typing import Any

from stage2.stage2b_input_reader import STAGE2B_NOTE
from stage2.stage2b_zone_builder import Stage2BLoadTarget, Stage2BProfile, Stage2BTendonSystem, Stage2BZone


def build_zone_summary(
    zones: list[Stage2BZone],
    profiles: list[Stage2BProfile],
    systems: dict[str, Stage2BTendonSystem],
) -> list[dict[str, Any]]:
    profiles_by_zone = _profiles_by_zone(profiles)
    rows: list[dict[str, Any]] = []
    for zone in zones:
        system = systems.get(zone.tendon_system)
        rows.append(
            {
                "Stage_Note": STAGE2B_NOTE,
                "Zone_ID": zone.zone_id,
                "Floor_ID": zone.floor_id,
                "Zone_Name": zone.zone_name,
                "Direction": zone.direction,
                "Zone_Type": zone.zone_type,
                "Tendon_System": zone.tendon_system,
                "Strands_Per_Duct": zone.strands_per_duct,
                "Band_Count": zone.band_count,
                "Ducts_Per_Band": zone.ducts_per_band,
                "Strands_Total": zone.strands_total,
                "Span_Count_Input": zone.span_count,
                "Profile_Row_Count": len(profiles_by_zone.get(zone.zone_id, [])),
                "Zone_Length_m": round(zone.calculated_length_m, 3),
                "Tributary_Width_m": zone.tributary_width_m,
                "System_fpu_MPa": system.fpu_mpa if system else None,
                "System_fse_MPa": system.fse_mpa if system else None,
                "System_Aps_mm2": system.aps_mm2 if system else None,
                "Design_Status": zone.design_status,
                "Notes": zone.notes,
            }
        )
    return rows


def build_balance_targets(
    zones: list[Stage2BZone],
    load_targets: dict[str, Stage2BLoadTarget],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for zone in zones:
        target = load_targets.get(zone.zone_id)
        if target is None:
            rows.append(
                {
                    "Stage_Note": STAGE2B_NOTE,
                    "Zone_ID": zone.zone_id,
                    "Status": "WARN",
                    "Warning": "No ZONE_LOAD_TARGETS row found for this zone.",
                }
            )
            continue
        rows.append(
            {
                "Stage_Note": STAGE2B_NOTE,
                "Zone_ID": zone.zone_id,
                "Target_Load_Source": target.target_load_source,
                "Self_Weight_kPa": target.self_weight_kpa,
                "SDL_kPa": target.sdl_kpa,
                "Sustained_Load_kPa": target.sustained_load_kpa,
                "Balance_Target_Min_Percent": target.balance_target_min_percent,
                "Balance_Target_Max_Percent": target.balance_target_max_percent,
                "Balance_Target_Selected_Percent": target.balance_target_selected_percent,
                "Target_Balance_Load_kPa": _round_or_none(target.target_balance_load_kpa),
                "Status": "READY" if target.sustained_load_kpa and target.sustained_load_kpa > 0 else "WARN",
                "Notes": target.notes or "Sustained load required before balance ratio acceptance.",
            }
        )
    return rows


def build_equivalent_load_rows(
    zones: list[Stage2BZone],
    profiles: list[Stage2BProfile],
    systems: dict[str, Stage2BTendonSystem],
    load_targets: dict[str, Stage2BLoadTarget],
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
        pe_per_strand_kn = system.fse_mpa * system.aps_mm2 / 1000.0
        strands_total = zone.strands_per_duct * zone.ducts_per_band * zone.band_count
        pe_total_kn = pe_per_strand_kn * strands_total
        drape_m = profile.drape_a_m
        length_m = profile.span_length_l_m
        wp_kn_per_m = 8.0 * pe_total_kn * drape_m / (length_m**2) if length_m > 0 else None
        anchor_moment = pe_total_kn * profile.e_end_m
        wp_kpa_equiv = None
        actual_ratio = None
        balance_status = "WARN"
        balance_note = "Tributary width and sustained load are required for kPa balance-ratio comparison."
        if wp_kn_per_m is not None and zone.tributary_width_m > 0:
            wp_kpa_equiv = wp_kn_per_m / zone.tributary_width_m
            if target and target.sustained_load_kpa and target.sustained_load_kpa > 0:
                actual_ratio = wp_kpa_equiv / target.sustained_load_kpa
                balance_status = "FOR_REVIEW"
                balance_note = "Actual ratio is a preparation value only, not an acceptance check."
        rows.append(
            {
                "Stage_Note": STAGE2B_NOTE,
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
                "Pe_total_kN": round(pe_total_kn, 3),
                "Drape_a_m": round(drape_m, 4),
                "Span_Length_L_m": length_m,
                "wp_kN_per_m": _round_or_none(wp_kn_per_m),
                "Anchor_P_kN": round(pe_total_kn, 3),
                "End_Eccentricity_e_end_m": round(profile.e_end_m, 4),
                "Anchor_M_kNm": round(anchor_moment, 4),
                "Tributary_Width_m": zone.tributary_width_m,
                "wp_kPa_equiv": _round_or_none(wp_kpa_equiv),
                "Sustained_Load_kPa": target.sustained_load_kpa if target else None,
                "Balance_Target_Selected_Percent": target.balance_target_selected_percent if target else None,
                "Target_Balance_Load_kPa": _round_or_none(target.target_balance_load_kpa) if target else None,
                "Balance_Ratio_Actual": round(actual_ratio, 4) if actual_ratio is not None else None,
                "Balance_Ratio_Check": balance_status,
                "Balance_Ratio_Note": balance_note,
                "Sign_Convention_Note": "Positive wp is uplift magnitude for review. No SAFE load is applied in Stage 2B.",
                "SAFE_Write_Status": "NOT_APPLIED_STAGE2B",
            }
        )
    return rows


def _profiles_by_zone(profiles: list[Stage2BProfile]) -> dict[str, list[Stage2BProfile]]:
    grouped: dict[str, list[Stage2BProfile]] = {}
    for profile in profiles:
        grouped.setdefault(profile.zone_id, []).append(profile)
    return grouped


def _round_or_none(value: float | None) -> float | None:
    if value is None:
        return None
    return round(value, 4)


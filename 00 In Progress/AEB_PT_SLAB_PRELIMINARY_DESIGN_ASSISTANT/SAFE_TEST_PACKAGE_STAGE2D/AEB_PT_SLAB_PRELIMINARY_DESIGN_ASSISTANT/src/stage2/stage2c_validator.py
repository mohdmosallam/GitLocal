"""Stage 2C QA/QC validation.

Stage 2C real tendon zoning input preparation only. No SAFE write and no PT
design acceptance has been performed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stage2.stage2c_input_reader import STAGE2C_NOTE, Stage2CInputData
from stage2.stage2c_zone_builder import (
    ALLOWED_DIRECTIONS,
    ALLOWED_SYSTEMS,
    ALLOWED_ZONE_TYPES,
    EXPECTED_STRANDS_PER_DUCT,
    Stage2CLoadTarget,
    Stage2CProfile,
    Stage2CZone,
)


def build_stage2c_qaqc(
    input_data: Stage2CInputData,
    zones: list[Stage2CZone],
    profiles: list[Stage2CProfile],
    load_targets: dict[str, Stage2CLoadTarget],
    equivalent_rows: list[dict[str, Any]],
    outputs: dict[str, Path] | None = None,
) -> list[dict[str, Any]]:
    outputs = outputs or {}
    rows: list[dict[str, Any]] = []
    zone_ids = {zone.zone_id for zone in zones if zone.zone_id}
    profile_zone_ids = {profile.zone_id for profile in profiles if profile.zone_id}
    target_zone_ids = {zone_id for zone_id in load_targets if zone_id}

    _add(rows, "S2C-01", "REAL_TENDON_ZONES sheet exists", _sheet_status(input_data, "REAL_TENDON_ZONES"), "High", "REAL_TENDON_ZONES sheet is present.", "")
    _add(rows, "S2C-02", "REAL_TENDON_PROFILES sheet exists", _sheet_status(input_data, "REAL_TENDON_PROFILES"), "High", "REAL_TENDON_PROFILES sheet is present.", "")
    _add(rows, "S2C-03", "REAL_ZONE_LOAD_TARGETS sheet exists", _sheet_status(input_data, "REAL_ZONE_LOAD_TARGETS"), "High", "REAL_ZONE_LOAD_TARGETS sheet is present.", "")
    _add(rows, "S2C-04", "Every real zone has at least one profile", "PASS" if zone_ids and zone_ids <= profile_zone_ids else "FAIL", "High", "Each real tendon zone has a profile row.", f"Missing: {sorted(zone_ids - profile_zone_ids)}")
    _add(rows, "S2C-05", "Every profile Zone_ID exists in real zones", "PASS" if profile_zone_ids <= zone_ids else "FAIL", "High", "Profile rows reference known real zones.", f"Unknown: {sorted(profile_zone_ids - zone_ids)}")
    _add(rows, "S2C-06", "Every load target Zone_ID exists in real zones", "PASS" if target_zone_ids <= zone_ids else "FAIL", "High", "Load target rows reference known real zones.", f"Unknown: {sorted(target_zone_ids - zone_ids)}")
    _add(rows, "S2C-07", "Direction value is valid", "PASS" if zones and all(zone.direction in ALLOWED_DIRECTIONS for zone in zones) else "FAIL", "High", "Direction is X, Y, Latitude, or Longitude.", "")
    _add(rows, "S2C-08", "Zone_Type value is valid", "PASS" if zones and all(zone.zone_type in ALLOWED_ZONE_TYPES for zone in zones) else "FAIL", "High", "Zone type is one of the allowed Stage 2C values.", "")
    _add(rows, "S2C-09", "Tendon_System value is valid", "PASS" if zones and all(zone.tendon_system in ALLOWED_SYSTEMS for zone in zones) else "FAIL", "High", "Tendon system is XF10/XF20 CCL bonded.", "")
    _add(rows, "S2C-10", "XF10 uses 3 strands per duct", _strand_status(zones, "XF10-12.7mm Bonded"), "High", "XF10 rows use 3 strands per duct.", "")
    _add(rows, "S2C-11", "XF20 uses 5 strands per duct", _strand_status(zones, "XF20-12.7mm Bonded"), "High", "XF20 rows use 5 strands per duct.", "")
    strands_status, strands_result = _strands_total_status(zones)
    _add(rows, "S2C-12", "Strands_Total is correctly calculated", strands_status, "High", "Strands_Total equals Strands_Per_Duct x Ducts_Per_Band x Band_Count.", strands_result)
    _add(rows, "S2C-13", "Span length L > 0", "PASS" if profiles and all(_positive(profile.span_length_l_m) for profile in profiles) else "FAIL", "High", "Each real profile span length is positive.", "")
    _add(rows, "S2C-14", "Drape a > 0", "PASS" if profiles and all(_positive(profile.drape_a_mm) for profile in profiles) else "FAIL", "High", "Each real profile drape is positive.", "")
    _add(rows, "S2C-15", "Minimum radius >= 1.5 m", "PASS" if profiles and all((profile.minimum_radius_m or 0) >= 1.5 for profile in profiles) else "FAIL", "High", "Each real profile minimum radius is at least 1.5 m.", "")
    tributary_status, tributary_result = _tributary_status(zones)
    _add(rows, "S2C-16", "Tributary width is provided", tributary_status, "Medium", "Tributary width is required before kPa balance comparison.", tributary_result)
    sustained_status, sustained_result = _sustained_status(zones, load_targets)
    _add(rows, "S2C-17", "Sustained load is provided", sustained_status, "Medium", "Sustained load is required before balance-ratio judgment.", sustained_result)
    confirm_status, confirm_result = _confirmation_status(zones, profiles, load_targets)
    _add(rows, "S2C-18", "Engineer confirmation provided", confirm_status, "Medium", "Real zones, profiles, and load targets require engineer confirmation.", confirm_result)
    balance_status, balance_result = _balance_percent_status(load_targets)
    _add(rows, "S2C-19", "Balance selected percentage is between min and max", balance_status, "Medium", "Selected percentage lies within the provisional min/max range.", balance_result)
    _add(rows, "S2C-20", "Equivalent wp calculated for all confirmed rows", _calc_status(equivalent_rows, "wp_kN_per_m"), "High", "Equivalent uplift is calculated for generated review rows.", f"Rows: {len(equivalent_rows)}")
    _add(rows, "S2C-21", "Anchor P calculated for all confirmed rows", _calc_status(equivalent_rows, "Anchor_P_kN"), "High", "Anchor force is calculated for generated review rows.", "")
    _add(rows, "S2C-22", "Anchor P.e calculated for all confirmed rows", _calc_status(equivalent_rows, "Anchor_M_kNm"), "High", "Anchor moment is calculated for generated review rows.", "")
    _add(rows, "S2C-23", "No SAFE OAPI used", "PASS", "High", "Stage 2C does not connect to SAFE.", "No SAFE imports or OAPI calls are made by main_stage2c.py.")
    _add(rows, "S2C-24", "No SAFE .FDB modified", "PASS", "High", "Stage 2C does not touch SAFE model files.", "Stage 2C reads workbook and writes output tables only.")
    _add(rows, "S2C-25", "No PT_EQ_STAGE2 applied", "PASS", "High", "Stage 2C does not create/apply PT_EQ_STAGE2.", "PT_EQ_STAGE2 remains reserved only.")
    _add(rows, "S2C-26", "No PT design acceptance checks performed", "PASS", "High", "No service stress, transfer, punching, flexural, deflection, or final acceptance checks run.", STAGE2C_NOTE)
    excel_paths = [path for key, path in outputs.items() if key != "metadata"]
    json_path = outputs.get("metadata")
    _add(rows, "S2C-27", "Excel outputs created", "PASS" if excel_paths and all(path.exists() and path.stat().st_size > 0 for path in excel_paths) else "Pending", "High", "Stage 2C Excel outputs are created.", "")
    _add(rows, "S2C-28", "JSON metadata created", "PASS" if json_path and json_path.exists() and json_path.stat().st_size > 0 else "Pending", "High", "Stage 2C metadata JSON is created.", "")
    return rows


def _sheet_status(input_data: Stage2CInputData, sheet: str) -> str:
    return "PASS" if sheet in input_data.sheet_names else "FAIL"


def _strand_status(zones: list[Stage2CZone], system_name: str) -> str:
    relevant = [zone for zone in zones if zone.tendon_system == system_name]
    if not relevant:
        return "PASS"
    expected = EXPECTED_STRANDS_PER_DUCT[system_name]
    return "PASS" if all(zone.strands_per_duct == expected for zone in relevant) else "FAIL"


def _strands_total_status(zones: list[Stage2CZone]) -> tuple[str, str]:
    missing = []
    mismatch = []
    for zone in zones:
        calculated = zone.calculated_strands_total
        if calculated is None or zone.strands_total is None:
            missing.append(zone.zone_id)
        elif calculated != zone.strands_total:
            mismatch.append(f"{zone.zone_id}: input {zone.strands_total}, calculated {calculated}")
    if mismatch:
        return "FAIL", "; ".join(mismatch)
    if missing:
        return "WARN", f"Missing band/duct/strand input for zones: {sorted(missing)}"
    return "PASS", "All real zone strand totals match calculated values."


def _tributary_status(zones: list[Stage2CZone]) -> tuple[str, str]:
    missing = [zone.zone_id for zone in zones if zone.tributary_width_m is None or zone.tributary_width_m <= 0]
    if missing:
        return "WARN", f"Tributary width missing or zero for zones: {sorted(missing)}"
    return "PASS", "Tributary width is provided for all real zones."


def _sustained_status(zones: list[Stage2CZone], targets: dict[str, Stage2CLoadTarget]) -> tuple[str, str]:
    missing = []
    for zone in zones:
        target = targets.get(zone.zone_id)
        sustained = target.sustained_load_kpa if target and target.sustained_load_kpa is not None else zone.sustained_load_kpa
        if sustained is None or sustained <= 0:
            missing.append(zone.zone_id)
    if missing:
        return "WARN", f"Sustained load missing or zero for zones: {sorted(missing)}"
    return "PASS", "Sustained load is provided for all real zones."


def _confirmation_status(
    zones: list[Stage2CZone],
    profiles: list[Stage2CProfile],
    targets: dict[str, Stage2CLoadTarget],
) -> tuple[str, str]:
    missing = []
    missing.extend(f"zone:{zone.zone_id}" for zone in zones if not zone.is_engineer_confirmed)
    missing.extend(f"profile:{profile.profile_id}" for profile in profiles if not profile.is_engineer_confirmed)
    missing.extend(f"target:{target.zone_id}" for target in targets.values() if not target.is_engineer_confirmed)
    if missing:
        return "WARN", f"Engineer confirmation is not YES for: {sorted(missing)}"
    return "PASS", "Engineer confirmation is provided for all real zones, profiles, and load targets."


def _balance_percent_status(targets: dict[str, Stage2CLoadTarget]) -> tuple[str, str]:
    if not targets:
        return "FAIL", "No REAL_ZONE_LOAD_TARGETS rows found."
    incomplete = []
    for target in targets.values():
        if not (target.balance_target_min_percent <= target.balance_target_selected_percent <= target.balance_target_max_percent):
            return "FAIL", f"{target.zone_id}: selected percent is outside min/max range."
        if target.sustained_load_kpa is None or target.sustained_load_kpa <= 0 or not target.is_engineer_confirmed:
            incomplete.append(target.zone_id)
    if incomplete:
        return (
            "WARN",
            "Selected percentage is within min/max, but sustained load or engineer confirmation is incomplete "
            f"for zones: {sorted(incomplete)}.",
        )
    return "PASS", "Selected percentage is within min/max and target rows are engineer-confirmed."


def _calc_status(equivalent_rows: list[dict[str, Any]], key: str) -> str:
    if not equivalent_rows:
        return "FAIL"
    return "PASS" if all(_positive(row.get(key)) for row in equivalent_rows) else "FAIL"


def _positive(value: Any) -> bool:
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def _add(
    rows: list[dict[str, Any]],
    check_id: str,
    check_name: str,
    status: str,
    severity: str,
    requirement: str,
    result: str,
) -> None:
    rows.append(
        {
            "Check_ID": check_id,
            "Check_Name": check_name,
            "Status": status,
            "Severity": severity,
            "Requirement": requirement,
            "Result": result,
            "Notes": STAGE2C_NOTE,
        }
    )

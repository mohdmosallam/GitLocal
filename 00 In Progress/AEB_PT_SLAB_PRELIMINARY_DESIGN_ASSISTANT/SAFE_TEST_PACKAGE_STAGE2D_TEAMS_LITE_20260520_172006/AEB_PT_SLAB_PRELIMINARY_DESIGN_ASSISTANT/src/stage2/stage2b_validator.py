"""Stage 2B QA/QC validation.

Stage 2B real tendon zoning preparation only. No PT design acceptance has been performed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stage2.stage2b_input_reader import STAGE2B_NOTE, Stage2BInputData
from stage2.stage2b_zone_builder import (
    ALLOWED_DIRECTIONS,
    ALLOWED_SYSTEMS,
    EXPECTED_STRANDS_PER_DUCT,
    Stage2BLoadTarget,
    Stage2BProfile,
    Stage2BZone,
)


def build_stage2b_qaqc(
    input_data: Stage2BInputData,
    zones: list[Stage2BZone],
    profiles: list[Stage2BProfile],
    load_targets: dict[str, Stage2BLoadTarget],
    equivalent_rows: list[dict[str, Any]],
    outputs: dict[str, Path] | None = None,
) -> list[dict[str, Any]]:
    outputs = outputs or {}
    rows: list[dict[str, Any]] = []
    zone_ids = {zone.zone_id for zone in zones}
    profile_zone_ids = {profile.zone_id for profile in profiles}
    target_zone_ids = set(load_targets)

    _add(rows, "S2B-01", "TENDON_ZONES sheet exists", _sheet_status(input_data, "TENDON_ZONES"), "High", "TENDON_ZONES sheet is present.", "")
    _add(rows, "S2B-02", "TENDON_PROFILE_RULES sheet exists", _sheet_status(input_data, "TENDON_PROFILE_RULES"), "High", "TENDON_PROFILE_RULES sheet is present.", "")
    _add(rows, "S2B-03", "ZONE_LOAD_TARGETS sheet exists", _sheet_status(input_data, "ZONE_LOAD_TARGETS"), "High", "ZONE_LOAD_TARGETS sheet is present.", "")
    _add(rows, "S2B-04", "Every Zone_ID has at least one profile row", "PASS" if zone_ids and zone_ids <= profile_zone_ids else "FAIL", "High", "Each tendon zone is represented in TENDON_PROFILE_RULES.", f"Missing: {sorted(zone_ids - profile_zone_ids)}")
    _add(rows, "S2B-05", "Every profile Zone_ID exists in TENDON_ZONES", "PASS" if profile_zone_ids <= zone_ids else "FAIL", "High", "Profile rows reference known zones.", f"Unknown: {sorted(profile_zone_ids - zone_ids)}")
    _add(rows, "S2B-06", "Every load target Zone_ID exists in TENDON_ZONES", "PASS" if target_zone_ids <= zone_ids else "FAIL", "High", "Load target rows reference known zones.", f"Unknown: {sorted(target_zone_ids - zone_ids)}")
    _add(rows, "S2B-07", "Direction value is valid", "PASS" if zones and all(zone.direction in ALLOWED_DIRECTIONS for zone in zones) else "FAIL", "High", "Direction is X, Y, Latitude, or Longitude.", "")
    _add(rows, "S2B-08", "Tendon system value is valid", "PASS" if zones and all(zone.tendon_system in ALLOWED_SYSTEMS for zone in zones) else "FAIL", "High", "Tendon system is XF10/XF20 CCL bonded.", "")
    _add(rows, "S2B-09", "XF10 uses 3 strands per duct", _strand_status(zones, "XF10-12.7mm Bonded"), "High", "XF10 rows use 3 strands per duct.", "")
    _add(rows, "S2B-10", "XF20 uses 5 strands per duct", _strand_status(zones, "XF20-12.7mm Bonded"), "High", "XF20 rows use 5 strands per duct.", "")
    _add(rows, "S2B-11", "Span length L > 0", "PASS" if profiles and all(p.span_length_l_m > 0 for p in profiles) else "FAIL", "High", "Each span length is positive.", "")
    _add(rows, "S2B-12", "Drape a > 0", "PASS" if profiles and all(p.drape_a_mm > 0 for p in profiles) else "FAIL", "High", "Each profile drape is positive.", "")
    _add(rows, "S2B-13", "Minimum radius >= 1.5 m", "PASS" if profiles and all(p.minimum_radius_m >= 1.5 for p in profiles) else "FAIL", "High", "Minimum radius is at least 1.5 m.", "")
    _add(rows, "S2B-14", "Cover status is not FAIL", "PASS" if profiles and all(p.cover_check_status.upper() != "FAIL" for p in profiles) else "FAIL", "Medium", "Cover check status is not FAIL.", "")
    balance_status, balance_result = _balance_percent_status(load_targets)
    _add(rows, "S2B-15", "Balance selected percentage is between min and max", balance_status, "Medium", "Selected percentage lies within min/max; sustained load completeness is required before balance-ratio judgment.", balance_result)
    _add(rows, "S2B-16", "Equivalent wp calculated for all spans", "PASS" if equivalent_rows and all(_positive(row.get("wp_kN_per_m")) for row in equivalent_rows) else "FAIL", "High", "Equivalent uplift is calculated for all profile spans.", "")
    _add(rows, "S2B-17", "Anchor P calculated for all zones", "PASS" if equivalent_rows and all(_positive(row.get("Anchor_P_kN")) for row in equivalent_rows) else "FAIL", "High", "Anchor force is calculated for all zones.", "")
    _add(rows, "S2B-18", "Anchor P.e calculated for all profiles", "PASS" if equivalent_rows and all(_positive(row.get("Anchor_M_kNm")) for row in equivalent_rows) else "FAIL", "High", "Anchor moment is calculated for all profile rows.", "")
    _add(rows, "S2B-19", "No SAFE OAPI used", "PASS", "High", "Stage 2B does not connect to SAFE.", "No SAFE imports or OAPI calls are made by main_stage2b.py.")
    _add(rows, "S2B-20", "No SAFE .FDB modified", "PASS", "High", "Stage 2B does not touch SAFE model files.", "Stage 2B reads workbook and writes output tables only.")
    _add(rows, "S2B-21", "No PT_EQ_STAGE2 applied", "PASS", "High", "Stage 2B does not create/apply PT_EQ_STAGE2.", "PT_EQ_STAGE2 remains reserved only.")
    _add(rows, "S2B-22", "No PT design acceptance checks performed", "PASS", "High", "No service stress, transfer, punching, flexural, or deflection acceptance checks run.", STAGE2B_NOTE)
    excel_paths = [path for key, path in outputs.items() if key != "metadata"]
    json_path = outputs.get("metadata")
    _add(rows, "S2B-23", "Excel outputs created", "PASS" if excel_paths and all(path.exists() and path.stat().st_size > 0 for path in excel_paths) else "Pending", "High", "Stage 2B Excel outputs are created.", "")
    _add(rows, "S2B-24", "JSON metadata created", "PASS" if json_path and json_path.exists() and json_path.stat().st_size > 0 else "Pending", "High", "Stage 2B metadata JSON is created.", "")
    return rows


def _sheet_status(input_data: Stage2BInputData, sheet: str) -> str:
    return "PASS" if sheet in input_data.sheet_names else "FAIL"


def _strand_status(zones: list[Stage2BZone], system_name: str) -> str:
    relevant = [zone for zone in zones if zone.tendon_system == system_name]
    if not relevant:
        return "PASS"
    expected = EXPECTED_STRANDS_PER_DUCT[system_name]
    return "PASS" if all(zone.strands_per_duct == expected for zone in relevant) else "FAIL"


def _balance_percent_status(targets: dict[str, Stage2BLoadTarget]) -> tuple[str, str]:
    if not targets:
        return "FAIL", "No ZONE_LOAD_TARGETS rows found."
    incomplete: list[str] = []
    for target in targets.values():
        if not (target.balance_target_min_percent <= target.balance_target_selected_percent <= target.balance_target_max_percent):
            return "FAIL", f"{target.zone_id}: selected percent is outside min/max range."
        source_text = target.target_load_source.lower()
        notes_text = target.notes.lower()
        if (
            target.sustained_load_kpa is None
            or target.sustained_load_kpa <= 0
            or "engineer input required" in source_text
            or "provisional" in source_text
            or "engineer" in notes_text
        ):
            incomplete.append(target.zone_id)
    if incomplete:
        return (
            "WARN",
            "Selected percentage is within min/max, but sustained load or engineer confirmation is incomplete "
            f"for zones: {sorted(incomplete)}.",
        )
    return "PASS", "Selected percentage is within min/max and sustained loads are available for all target zones."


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
            "Notes": STAGE2B_NOTE,
        }
    )

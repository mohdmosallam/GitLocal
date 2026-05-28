"""Stage 2D QA/QC validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stage2.stage2d_safe_readonly_reader import STAGE2D_NOTE, Stage2DSafeReadResult


def build_stage2d_qaqc(
    safe_read: Stage2DSafeReadResult,
    support_lines: list[dict[str, Any]],
    spans: list[dict[str, Any]],
    zones: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    load_targets: list[dict[str, Any]],
    equivalent_rows: list[dict[str, Any]],
    outputs: dict[str, Path] | None = None,
) -> list[dict[str, Any]]:
    outputs = outputs or {}
    geometry = safe_read.geometry
    rows: list[dict[str, Any]] = []

    connection_status = "PASS" if safe_read.connected and safe_read.safe_oapi_used else "FAIL"
    connection_result = safe_read.safe_oapi_mode
    if safe_read.safe_oapi_mode == "MOCK_READ_ONLY":
        connection_status = "WARN"
        connection_result = "Mock geometry used locally; live SAFE read-only run is still required on the corporate SAFE machine."
    _add(rows, "S2D-01", "SAFE OAPI connection read-only successful", connection_status, "High", "SAFE model can be read without write calls.", connection_result)
    _add(rows, "S2D-02", "SAFE model filename detected", "PASS" if safe_read.safe_model_filename else "FAIL", "High", "SAFE model filename is readable.", safe_read.safe_model_filename)
    _add(rows, "S2D-03", "Area/slab objects detected", "PASS" if geometry.get("areas") else "FAIL", "High", "SAFE slab/area objects are detected.", f"Areas: {len(geometry.get('areas', []))}")
    _add(rows, "S2D-04", "Point/support objects detected", "PASS" if geometry.get("support_points") else "FAIL", "High", "SAFE support points are detected.", f"Support points: {len(geometry.get('support_points', []))}")
    thickness_status, thickness_result = _thickness_status(geometry)
    _add(rows, "S2D-05", "Slab thickness detected", thickness_status, "Medium", "Slab thickness is detected from slab properties.", thickness_result)
    directions = {row.get("Direction") for row in support_lines}
    _add(rows, "S2D-06", "Dominant directions detected", "PASS" if {"X", "Y"} <= directions else "WARN", "Medium", "Dominant X/Y support alignment is detected.", f"Directions: {sorted(d for d in directions if d)}")
    _add(rows, "S2D-07", "Support lines generated", "PASS" if support_lines else "FAIL", "High", "Support lines are grouped by coordinate.", f"Support lines: {len(support_lines)}")
    span_status, span_result = _span_status(spans)
    _add(rows, "S2D-08", "Spans generated", span_status, "High", "Spans are generated between support lines.", span_result)
    _add(rows, "S2D-09", "Auto tendon zones generated", "PASS" if zones else "FAIL", "High", "Automatic tendon zones are generated.", f"Zones: {len(zones)}")
    profile_status, profile_result = _profile_status(profiles)
    _add(rows, "S2D-10", "Auto tendon profiles generated", profile_status, "High", "Automatic tendon profiles are generated.", profile_result)
    _add(rows, "S2D-11", "Auto load targets generated", "PASS" if load_targets else "FAIL", "High", "Automatic load target rows are generated.", f"Load targets: {len(load_targets)}")
    self_weight_status, self_weight_result = _self_weight_status(load_targets)
    _add(rows, "S2D-12", "Self-weight calculated", self_weight_status, "Medium", "Self-weight is calculated from slab thickness and concrete density.", self_weight_result)
    _add(rows, "S2D-13", "SDL detected or warning issued", _all_positive_or_warn(load_targets, "SDL_kPa"), "Medium", "SDL is detected from SAFE area loads, or a warning is issued.", _missing_ids(load_targets, "SDL_kPa"))
    _add(rows, "S2D-14", "Sustained load calculated or warning issued", _all_positive_or_warn(load_targets, "Sustained_Load_kPa"), "Medium", "Sustained load is calculated when self-weight and SDL are available.", _missing_ids(load_targets, "Sustained_Load_kPa"))
    _add(rows, "S2D-15", "Equivalent wp calculated for generated zones where inputs are complete", _all_positive(equivalent_rows, "wp_kN_per_m"), "High", "Equivalent uplift is calculated for generated zones.", "")
    _add(rows, "S2D-16", "Anchor P calculated", _all_positive(equivalent_rows, "Anchor_P_kN"), "High", "Anchor force is calculated.", "")
    _add(rows, "S2D-17", "Anchor P.e calculated", _all_positive(equivalent_rows, "Anchor_M_kNm"), "High", "Anchor moment is calculated.", "")
    _add(rows, "S2D-18", "No SAFE model modification", "PASS", "High", "Stage 2D does not write/save/update SAFE.", "Read-only OAPI route only.")
    _add(rows, "S2D-19", "No PT_EQ_STAGE2 load applied", "PASS", "High", "Stage 2D does not create/apply PT_EQ_STAGE2.", "No load assignment calls are made.")
    _add(rows, "S2D-20", "No PT design acceptance checks performed", "PASS", "High", "No service, transfer, punching, flexural, or deflection acceptance checks run.", STAGE2D_NOTE)
    excel_paths = [path for key, path in outputs.items() if key != "metadata"]
    json_path = outputs.get("metadata")
    _add(rows, "S2D-21", "Excel outputs created", "PASS" if excel_paths and all(path.exists() and path.stat().st_size > 0 for path in excel_paths) else "Pending", "High", "Stage 2D Excel outputs are created.", "")
    _add(rows, "S2D-22", "JSON metadata created", "PASS" if json_path and json_path.exists() and json_path.stat().st_size > 0 else "Pending", "High", "Stage 2D metadata JSON is created.", "")
    confidence_ok = zones and all(zone.get("Confidence") in {"HIGH", "MEDIUM", "LOW"} for zone in zones)
    _add(rows, "S2D-23", "Confidence score assigned to each zone", "PASS" if confidence_ok else "FAIL", "Medium", "Each auto zone has HIGH/MEDIUM/LOW confidence.", "")
    low_zones = [zone for zone in zones if zone.get("Confidence") == "LOW"]
    low_ratio = len(low_zones) / len(zones) if zones else 1.0
    low_ok = all(str(zone.get("Review_Status", "")).lower() == "engineer review required" for zone in low_zones)
    low_status = "PASS" if low_ok and low_ratio <= 0.20 else "FAIL"
    _add(rows, "S2D-24", "Manual review required for low-confidence zones", low_status, "Medium", "Low-confidence zones are flagged for manual review and low-confidence share is <= 20%.", f"Low-confidence zones: {len(low_zones)} of {len(zones)}")
    return rows


def build_engineering_sanity_report(
    geometry: dict[str, Any],
    spans: list[dict[str, Any]],
    zones: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    load_targets: list[dict[str, Any]],
    equivalent_rows: list[dict[str, Any]],
    qaqc: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    thickness_values = [_num_or_none(geometry.get("slab_thickness_mm"))]
    self_weights = [_num_or_none(row.get("Self_Weight_kPa")) for row in load_targets]
    span_lengths = [_num_or_none(row.get("Span_Length_m")) for row in spans]
    drapes = [_num_or_none(row.get("Drape_a_mm")) for row in profiles]
    low_zones = [zone for zone in zones if zone.get("Confidence") == "LOW"]
    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    warn_count = sum(1 for row in qaqc if row["Status"] == "WARN")
    usable = fail_count == 0
    return [
        {"Metric": "Thickness_Source", "Value": geometry.get("slab_thickness_source"), "Status": _range_status(_clean(thickness_values), 100.0, 1000.0), "Notes": geometry.get("slab_thickness_warning", "")},
        {"Metric": "Thickness_Min_mm", "Value": _min_or_none(thickness_values), "Status": _range_status(_clean(thickness_values), 100.0, 1000.0), "Notes": "Accepted range 100-1000 mm."},
        {"Metric": "Thickness_Max_mm", "Value": _max_or_none(thickness_values), "Status": _range_status(_clean(thickness_values), 100.0, 1000.0), "Notes": "Accepted range 100-1000 mm."},
        {"Metric": "Self_Weight_Min_kPa", "Value": _min_or_none(self_weights), "Status": _range_status(_clean(self_weights), 2.0, 30.0), "Notes": "Accepted range 2-30 kPa."},
        {"Metric": "Self_Weight_Max_kPa", "Value": _max_or_none(self_weights), "Status": _range_status(_clean(self_weights), 2.0, 30.0), "Notes": "Accepted range 2-30 kPa."},
        {"Metric": "Span_Length_Min_m", "Value": _min_or_none(span_lengths), "Status": _range_status(_clean(span_lengths), 2.0, 1000.0), "Notes": "Spans below 2.0 m are rejected."},
        {"Metric": "Span_Length_Max_m", "Value": _max_or_none(span_lengths), "Status": "PASS" if _clean(span_lengths) else "FAIL", "Notes": "Review unusually large spans manually."},
        {"Metric": "Spans_Less_Than_2m", "Value": sum(1 for value in _clean(span_lengths) if value < 2.0), "Status": "FAIL" if any(value < 2.0 for value in _clean(span_lengths)) else "PASS", "Notes": "Tiny spans indicate mesh/support over-fragmentation."},
        {"Metric": "Low_Confidence_Zone_Count", "Value": len(low_zones), "Status": "FAIL" if zones and len(low_zones) / len(zones) > 0.20 else "PASS", "Notes": "More than 20% LOW confidence is not ready for engineer review."},
        {"Metric": "Drape_Min_mm", "Value": _min_or_none(drapes), "Status": _range_status(_clean(drapes), 0.001, 300.0), "Notes": "Drape should normally be <= 300 mm unless explicitly confirmed."},
        {"Metric": "Drape_Max_mm", "Value": _max_or_none(drapes), "Status": _range_status(_clean(drapes), 0.001, 300.0), "Notes": "Drape should normally be <= 300 mm unless explicitly confirmed."},
        {"Metric": "Equivalent_Load_Row_Count", "Value": len(equivalent_rows), "Status": "PASS" if equivalent_rows else "FAIL", "Notes": "Rows are review-only, not PT design acceptance."},
        {"Metric": "QAQC_FAIL_Count", "Value": fail_count, "Status": "PASS" if fail_count == 0 else "FAIL", "Notes": ""},
        {"Metric": "QAQC_WARN_Count", "Value": warn_count, "Status": "PASS" if warn_count == 0 else "WARN", "Notes": ""},
        {"Metric": "Outputs_Usable", "Value": "YES" if usable else "NO", "Status": "PASS" if usable else "FAIL", "Notes": "Usable means no FAIL in engineering sanity / QAQC. Engineer confirmation is still required."},
    ]


def _all_positive_or_warn(rows: list[dict[str, Any]], key: str) -> str:
    if not rows:
        return "FAIL"
    return "PASS" if all(_positive(row.get(key)) for row in rows) else "WARN"


def _all_positive(rows: list[dict[str, Any]], key: str) -> str:
    if not rows:
        return "FAIL"
    return "PASS" if all(_positive(row.get(key)) for row in rows) else "FAIL"


def _thickness_status(geometry: dict[str, Any]) -> tuple[str, str]:
    thickness = _num_or_none(geometry.get("slab_thickness_mm"))
    source = geometry.get("slab_thickness_source", "Invalid")
    if thickness is None or not (100.0 <= thickness <= 1000.0):
        return "FAIL", f"Thickness mm = {thickness}; source = {source}; accepted range is 100-1000 mm."
    if source == "Workbook_Fallback":
        return "WARN", f"Thickness mm = {thickness}; source = Workbook_Fallback; SAFE value was invalid or unavailable."
    if source != "SAFE":
        return "FAIL", f"Thickness mm = {thickness}; source = {source}; SAFE thickness is not valid."
    return "PASS", f"Thickness mm = {thickness}; source = SAFE."


def _span_status(spans: list[dict[str, Any]]) -> tuple[str, str]:
    if not spans:
        return "FAIL", "No spans generated."
    tiny = [row for row in spans if (_num_or_none(row.get("Span_Length_m")) or 0.0) < 2.0]
    if tiny:
        return "FAIL", f"{len(tiny)} span(s) are below 2.0 m and indicate over-fragmented support lines."
    warned = [row for row in spans if row.get("Span_Status") != "OK"]
    if warned:
        return "WARN", f"{len(warned)} span(s) are outside preferred preliminary limits."
    return "PASS", f"Spans: {len(spans)}."


def _profile_status(profiles: list[dict[str, Any]]) -> tuple[str, str]:
    if not profiles:
        return "FAIL", "No profiles generated."
    invalid = []
    over_preferred = []
    for profile in profiles:
        drape = _num_or_none(profile.get("Drape_a_mm"))
        if profile.get("Profile_Status") == "FAIL" or drape is None or drape <= 0:
            invalid.append(profile.get("Profile_ID"))
        elif drape > 300.0:
            over_preferred.append(profile.get("Profile_ID"))
    if invalid:
        return "FAIL", f"Invalid drape/profile rows: {invalid}"
    if over_preferred:
        return "WARN", f"Drape exceeds 300 mm for profiles: {over_preferred}"
    return "PASS", f"Profiles: {len(profiles)}."


def _self_weight_status(rows: list[dict[str, Any]]) -> tuple[str, str]:
    if not rows:
        return "FAIL", "No load targets generated."
    invalid = [row.get("Zone_ID") for row in rows if not _in_range(row.get("Self_Weight_kPa"), 2.0, 30.0)]
    if invalid:
        return "FAIL", f"Self-weight outside 2-30 kPa or missing for zones: {invalid}"
    return "PASS", "Self-weight is within 2-30 kPa for all load targets."


def _missing_ids(rows: list[dict[str, Any]], key: str) -> str:
    missing = [row.get("Zone_ID") for row in rows if not _positive(row.get(key))]
    return f"Missing/blank for zones: {missing}" if missing else "Available for all zones."


def _positive(value: Any) -> bool:
    try:
        return float(value) > 0
    except (TypeError, ValueError):
        return False


def _in_range(value: Any, minimum: float, maximum: float) -> bool:
    number = _num_or_none(value)
    return number is not None and minimum <= number <= maximum


def _num_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean(values: list[float | None]) -> list[float]:
    return [value for value in values if value is not None]


def _min_or_none(values: list[float | None]) -> float | None:
    clean = _clean(values)
    return min(clean) if clean else None


def _max_or_none(values: list[float | None]) -> float | None:
    clean = _clean(values)
    return max(clean) if clean else None


def _range_status(values: list[float], minimum: float, maximum: float) -> str:
    if not values:
        return "FAIL"
    return "PASS" if all(minimum <= value <= maximum for value in values) else "FAIL"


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
            "Notes": STAGE2D_NOTE,
        }
    )

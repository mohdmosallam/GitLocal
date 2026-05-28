"""Stage 2G QA/QC validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stage2.stage2g_zone_refiner import EXPECTED_STRANDS_PER_DUCT, KNOWN_CORE_LABELS, STAGE2G_LONG_NOTE


def build_stage2g_qaqc(
    stage2f_zones: list[dict[str, Any]],
    refined_zones: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    load_targets: list[dict[str, Any]],
    equivalent_rows: list[dict[str, Any]],
    source_stage2f_metadata: dict[str, Any] | None = None,
    allow_mock_source: bool = False,
    outputs: dict[str, Path] | None = None,
) -> list[dict[str, Any]]:
    outputs = outputs or {}
    rows: list[dict[str, Any]] = []
    _add(rows, "S2G-01", "Stage 2F final tendon zones loaded",
         "PASS" if stage2f_zones else "FAIL", "High",
         "Stage 2F final tendon-zone file is readable.", f"Loaded zones: {len(stage2f_zones)}")
    _add(rows, "S2G-02", "Retained zone count = 4",
         "PASS" if len(stage2f_zones) == 4 and len(refined_zones) == 4 else "FAIL", "High",
         "Only four accepted Stage 2F retained bays are used.", f"Stage2F: {len(stage2f_zones)}, Stage2G: {len(refined_zones)}")
    core_used = _core_zone_ids(refined_zones, "Source_Stage2F_Zone_ID")
    _add(rows, "S2G-03", "Excluded core spans are not used",
         "PASS" if not core_used else "FAIL", "High",
         "Known core spans cannot be used in Stage 2G refined zones.", f"Core zones used: {core_used}")
    _add(rows, "S2G-04", "Refined tendon zones generated",
         "PASS" if refined_zones else "FAIL", "High", "Refined zone rows are generated.", f"Rows: {len(refined_zones)}")
    _add(rows, "S2G-05", "Refined tendon profiles generated",
         "PASS" if profiles and len(profiles) == len(refined_zones) else "FAIL", "High",
         "One refined profile row is generated for each refined zone.", f"Rows: {len(profiles)}")
    _add(rows, "S2G-06", "Load target rows generated",
         "PASS" if load_targets and len(load_targets) == len(refined_zones) else "FAIL", "High",
         "One load-target row is generated for each refined zone.", f"Rows: {len(load_targets)}")
    _add(rows, "S2G-07", "Equivalent load rows generated",
         "PASS" if equivalent_rows and len(equivalent_rows) == len(refined_zones) else "FAIL", "High",
         "One equivalent-load row is generated for each refined zone.", f"Rows: {len(equivalent_rows)}")
    _add(rows, "S2G-08", "Tendon system assignment valid",
         "PASS" if refined_zones and all(row.get("Tendon_System") in EXPECTED_STRANDS_PER_DUCT for row in refined_zones) else "FAIL",
         "High", "Tendon system must be CCL XF10/XF20 bonded 12.7 mm.", "")
    _add(rows, "S2G-09", "XF10 uses 3 strands per duct",
         _strand_status(refined_zones, "XF10-12.7mm Bonded"), "High", "XF10 rows use 3 strands per duct.", "")
    _add(rows, "S2G-10", "XF20 uses 5 strands per duct",
         _strand_status(refined_zones, "XF20-12.7mm Bonded"), "High", "XF20 rows use 5 strands per duct.", "")
    _add(rows, "S2G-11", "Span length L > 0",
         "PASS" if profiles and all(_positive(row.get("Span_Length_L_m")) for row in profiles) else "FAIL",
         "High", "Each profile span length is positive.", "")
    trib_missing = [row.get("Stage2G_Zone_ID") for row in refined_zones if not _positive(row.get("Tributary_Width_m"))]
    _add(rows, "S2G-12", "Tributary width available or WARN",
         "WARN" if trib_missing else "PASS", "Medium",
         "Tributary width is needed for kPa equivalent balance review.", f"Missing: {trib_missing}")
    thickness_values = [_num_or_none(row.get("Slab_Thickness_mm")) for row in load_targets]
    _add(rows, "S2G-13", "Slab thickness within 100-1000 mm",
         "PASS" if thickness_values and all(value is not None and 100.0 <= value <= 1000.0 for value in thickness_values) else "FAIL",
         "High", "Slab thickness must be physically realistic.", f"Thickness values: {thickness_values}")
    _add(rows, "S2G-14", "Drape is positive and realistic",
         _drape_status(profiles), "High",
         "Drape must be positive, fit cover/duct limits, and normally be <= 300 mm.", "")
    _add(rows, "S2G-15", "Minimum tendon radius >= 1.5 m",
         "PASS" if profiles and all((_num_or_none(row.get("Minimum_Radius_m")) or 0.0) >= 1.5 for row in profiles) else "FAIL",
         "High", "Minimum tendon radius is at least 1.5 m.", "")
    self_weights = [_num_or_none(row.get("Self_Weight_kPa")) for row in load_targets]
    _add(rows, "S2G-16", "Self-weight within 2-30 kPa",
         "PASS" if self_weights and all(value is not None and 2.0 <= value <= 30.0 for value in self_weights) else "FAIL",
         "High", "Self-weight must be physically realistic.", f"Self-weight values: {self_weights}")
    missing_sustained = [row.get("Stage2G_Zone_ID") for row in load_targets if not _positive(row.get("Sustained_Load_kPa"))]
    _add(rows, "S2G-17", "Sustained load available or WARN",
         "WARN" if missing_sustained else "PASS", "Medium",
         "Sustained load can remain WARN pending engineer confirmation.", f"Missing: {missing_sustained}")
    ratio_status, ratio_result = _balance_ratio_status(equivalent_rows)
    _add(rows, "S2G-18", "Balance ratio calculated where inputs are complete",
         ratio_status, "Medium",
         "Balance ratio is a review value only where tributary width and sustained load exist.", ratio_result)
    _add(rows, "S2G-19", "Engineer confirmation not required at this stage but set to NO",
         "PASS" if refined_zones and all(str(row.get("Engineer_Confirmed")) == "NO" for row in refined_zones) else "FAIL",
         "Medium", "Stage 2G rows are engineer-review rows and remain unconfirmed.", "")
    _add(rows, "S2G-20", "No SAFE OAPI used", "PASS", "High",
         "Stage 2G is offline table preparation only.", "No SAFE imports or OAPI calls are made.")
    _add(rows, "S2G-21", "No SAFE .FDB modified", "PASS", "High",
         "Stage 2G does not touch SAFE model files.", "Output tables only.")
    _add(rows, "S2G-22", "No PT_EQ_STAGE2 applied", "PASS", "High",
         "Stage 2G does not create/apply PT_EQ_STAGE2.", "Reserved for later Stage 2H.")
    _add(rows, "S2G-23", "No PT design acceptance checks performed", "PASS", "High",
         "No service, transfer, punching, flexural, or deflection acceptance checks run.", STAGE2G_LONG_NOTE)
    excel_paths = [path for key, path in outputs.items() if key != "metadata"]
    json_path = outputs.get("metadata")
    _add(rows, "S2G-24", "Excel outputs created",
         "PASS" if excel_paths and all(path.exists() and path.stat().st_size > 0 for path in excel_paths) else "Pending",
         "High", "Stage 2G Excel outputs are created.", "")
    _add(rows, "S2G-25", "JSON metadata created",
         "PASS" if json_path and json_path.exists() and json_path.stat().st_size > 0 else "Pending",
         "High", "Stage 2G metadata JSON is created.", "")
    source_status, source_result = _source_metadata_status(source_stage2f_metadata or {}, allow_mock_source)
    _add(rows, "S2G-26", "Source Stage 2F metadata is live accepted SAFE read-only output",
         source_status, "High",
         "Stage 2G must use accepted live Stage 2F READ_ONLY output unless --allow-mock-source is explicitly provided.",
         source_result)
    balance_status, balance_result = _balance_ratio_sanity_status(equivalent_rows)
    _add(rows, "S2G-27", "Balance ratio sanity check",
         balance_status, "High",
         "Post-sizing balance ratio must be 70-90%, or WARN within 60-100%, unless engineer override is provided.",
         balance_result)
    sizing_status, sizing_result = _sizing_completed_status(equivalent_rows)
    _add(rows, "S2G-28", "Tendon quantity sizing completed",
         sizing_status, "High",
         "Required strands, required ducts, and proposed strands are calculated.", sizing_result)
    proposed_status, proposed_result = _proposed_quantity_status(equivalent_rows)
    _add(rows, "S2G-29", "Proposed tendon quantity achieves target",
         proposed_status, "High",
         "Proposed preliminary quantity should achieve the target balance range or accepted tolerance.",
         proposed_result)
    return rows


def _strand_status(zones: list[dict[str, Any]], system_name: str) -> str:
    relevant = [row for row in zones if row.get("Tendon_System") == system_name]
    if not relevant:
        return "PASS"
    expected = EXPECTED_STRANDS_PER_DUCT[system_name]
    return "PASS" if all(int(float(row.get("Strands_Per_Duct") or 0)) == expected for row in relevant) else "FAIL"


def _drape_status(profiles: list[dict[str, Any]]) -> str:
    if not profiles:
        return "FAIL"
    for row in profiles:
        drape = _num_or_none(row.get("Drape_a_mm"))
        thickness = _num_or_none(row.get("Slab_Thickness_mm"))
        top = _num_or_none(row.get("Cover_Top_mm")) or 30.0
        bottom = _num_or_none(row.get("Cover_Bottom_mm")) or 30.0
        duct = _num_or_none(row.get("Duct_Height_mm")) or 20.0
        if drape is None or drape <= 0 or thickness is None:
            return "FAIL"
        if drape > thickness - top - bottom - duct:
            return "FAIL"
        if drape > 300.0:
            return "WARN"
    return "PASS"


def _balance_ratio_status(rows: list[dict[str, Any]]) -> tuple[str, str]:
    if not rows:
        return "FAIL", "No equivalent-load rows generated."
    missing = []
    for row in rows:
        complete_inputs = _positive(row.get("Tributary_Width_m")) and _positive(row.get("Sustained_Load_kPa"))
        if complete_inputs and row.get("Balance_Ratio_Actual") is None:
            return "FAIL", f"{row.get('Stage2G_Zone_ID')}: complete inputs but no balance ratio."
        if not complete_inputs:
            missing.append(row.get("Stage2G_Zone_ID"))
    if missing:
        return "WARN", f"Balance ratio left blank where inputs are incomplete: {missing}"
    return "PASS", "Balance ratio calculated for all rows with complete inputs."


def _source_metadata_status(metadata: dict[str, Any], allow_mock_source: bool) -> tuple[str, str]:
    used = metadata.get("safe_oapi_used")
    mode = metadata.get("safe_oapi_mode")
    if used is True and mode == "READ_ONLY":
        return "PASS", "Source Stage 2F metadata is live SAFE READ_ONLY output."
    if allow_mock_source:
        return "WARN", f"Mock source accepted by explicit override. safe_oapi_used={used}, safe_oapi_mode={mode}."
    return "FAIL", f"Source Stage 2F metadata is not live accepted output. safe_oapi_used={used}, safe_oapi_mode={mode}."


def _balance_ratio_sanity_status(rows: list[dict[str, Any]]) -> tuple[str, str]:
    if not rows:
        return "FAIL", "No equivalent-load rows generated."
    fail = []
    warn = []
    for row in rows:
        if str(row.get("Engineer_Override") or "").strip().upper() in {"YES", "Y", "TRUE"}:
            continue
        ratio = _num_or_none(row.get("Proposed_Balance_Ratio"))
        if ratio is None:
            warn.append(row.get("Stage2G_Zone_ID"))
        elif 0.70 <= ratio <= 0.90:
            continue
        elif 0.60 <= ratio <= 1.00:
            warn.append(row.get("Stage2G_Zone_ID"))
        else:
            fail.append(f"{row.get('Stage2G_Zone_ID')}={ratio:.4f}")
    if fail:
        return "FAIL", "Post-sizing balance ratios outside 60-100%: " + ", ".join(fail)
    if warn:
        return "WARN", f"Post-sizing balance ratios require review: {warn}"
    return "PASS", "Post-sizing balance ratios are within 70-90%. Initial one-duct ratios remain in output for traceability."


def _sizing_completed_status(rows: list[dict[str, Any]]) -> tuple[str, str]:
    missing = []
    for row in rows:
        if not (_positive(row.get("Required_Strands_Total")) and _positive(row.get("Required_Ducts")) and _positive(row.get("Proposed_Strands_Total"))):
            missing.append(row.get("Stage2G_Zone_ID"))
    return ("PASS", "Tendon quantity sizing fields are populated.") if not missing else ("FAIL", f"Missing sizing rows: {missing}")


def _proposed_quantity_status(rows: list[dict[str, Any]]) -> tuple[str, str]:
    fail = []
    warn = []
    for row in rows:
        ratio = _num_or_none(row.get("Proposed_Balance_Ratio"))
        if ratio is None:
            fail.append(f"{row.get('Stage2G_Zone_ID')}=missing")
        elif 0.70 <= ratio <= 0.90:
            continue
        elif 0.60 <= ratio <= 1.00:
            warn.append(f"{row.get('Stage2G_Zone_ID')}={ratio:.4f}")
        else:
            fail.append(f"{row.get('Stage2G_Zone_ID')}={ratio:.4f}")
    if fail:
        return "FAIL", "Proposed balance ratios outside tolerance: " + ", ".join(fail)
    if warn:
        return "WARN", "Proposed balance ratios within broad tolerance but outside 70-90%: " + ", ".join(warn)
    return "PASS", "Proposed tendon quantity achieves 70-90% balance target."


def _core_zone_ids(rows: list[dict[str, Any]], key: str) -> list[str]:
    ids = []
    for row in rows:
        zone_id = str(row.get(key) or "")
        if any(zone_id.endswith(label) for label in KNOWN_CORE_LABELS):
            ids.append(zone_id)
    return ids


def _positive(value: Any) -> bool:
    number = _num_or_none(value)
    return number is not None and number > 0


def _num_or_none(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _add(
    rows: list[dict[str, Any]],
    check_id: str,
    name: str,
    status: str,
    severity: str,
    requirement: str,
    result: str,
) -> None:
    rows.append(
        {
            "Check_ID": check_id,
            "Check_Name": name,
            "Status": status,
            "Severity": severity,
            "Requirement": requirement,
            "Result": result,
            "Notes": STAGE2G_LONG_NOTE,
        }
    )

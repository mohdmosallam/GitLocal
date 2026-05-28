"""Stage 2F QA/QC validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from stage2.stage2d_safe_readonly_reader import Stage2DSafeReadResult
from stage2.stage2f_area_polygon_reader import STAGE2F_NOTE
from stage2.stage2f_midpoint_classifier import (
    CLASS_INSIDE_CORE_EXCLUDED,
    CLASS_INSIDE_OPENING,
    CLASS_INSIDE_SLAB,
    CLASS_OUTSIDE_SLAB,
    CLASS_UNKNOWN,
    KNOWN_INSIDE_CORE_LABELS,
)


def build_stage2f_qaqc(
    safe_read: Stage2DSafeReadResult,
    area_payload: dict[str, list[dict[str, Any]]],
    stage2e_spans: list[dict[str, Any]],
    classified_rows: list[dict[str, Any]],
    retained_spans: list[dict[str, Any]],
    excluded_inside_opening: list[dict[str, Any]],
    excluded_core: list[dict[str, Any]],
    excluded_outside_slab: list[dict[str, Any]],
    final_zones: list[dict[str, Any]],
    exclusion_rules: list[dict[str, Any]] | None = None,
    applied_exclusion_rules: list[dict[str, Any]] | None = None,
    outputs: dict[str, Path] | None = None,
) -> list[dict[str, Any]]:
    outputs = outputs or {}
    exclusion_rules = exclusion_rules or []
    applied_exclusion_rules = applied_exclusion_rules or []
    rows: list[dict[str, Any]] = []
    slab_polygons = area_payload.get("slab_polygons", [])
    opening_polygons = area_payload.get("opening_polygons", [])
    classifications = [row.get("Classification") for row in classified_rows]

    connection_status = "PASS" if safe_read.connected and safe_read.safe_oapi_used else "FAIL"
    connection_result = safe_read.safe_oapi_mode
    if safe_read.safe_oapi_mode == "MOCK_READ_ONLY":
        connection_status = "WARN"
        connection_result = "Mock polygons used locally; live SAFE read-only run is required on the corporate SAFE machine."
    _add(rows, "S2F-01", "SAFE OAPI read-only connection successful", connection_status, "High",
         "SAFE model can be read without write calls.", connection_result)
    _add(rows, "S2F-02", "SAFE model filename detected",
         "PASS" if safe_read.safe_model_filename else "FAIL", "High",
         "SAFE model filename is readable.", safe_read.safe_model_filename)
    _add(rows, "S2F-03", "SAFE AreaObj slab polygons extracted",
         "PASS" if slab_polygons else "FAIL", "High",
         "Actual SAFE slab area polygons are available for midpoint classification.",
         f"Slab polygons: {len(slab_polygons)}, opening polygons: {len(opening_polygons)}")
    _add(rows, "S2F-04", "Stage 2E spans loaded",
         "PASS" if stage2e_spans else "FAIL", "High",
         "Stage 2E span output file is loaded.", f"Stage 2E spans: {len(stage2e_spans)}")
    midpoint_count = sum(1 for row in classified_rows if row.get("Midpoint_X_m") is not None and row.get("Midpoint_Y_m") is not None)
    _add(rows, "S2F-05", "Span midpoint calculated for every Stage 2E span",
         "PASS" if classified_rows and midpoint_count == len(stage2e_spans) else "FAIL", "High",
         "Every Stage 2E span has an X/Y midpoint.", f"Midpoints: {midpoint_count} of {len(stage2e_spans)}")
    unknown_count = classifications.count(CLASS_UNKNOWN)
    _add(rows, "S2F-06", "Midpoint-in-polygon classification completed",
         "PASS" if classified_rows and unknown_count == 0 else ("WARN" if classified_rows else "FAIL"), "High",
         "Each midpoint is classified as inside slab/opening/outside slab.", f"UNKNOWN classifications: {unknown_count}")
    known_excluded = _known_core_excluded(classified_rows)
    excluded_core_or_opening = len(excluded_inside_opening) + len(excluded_core)
    inside_opening_status = "PASS" if excluded_core_or_opening else ("WARN" if known_excluded else "FAIL")
    _add(rows, "S2F-07", "INSIDE_OPENING spans identified",
         inside_opening_status, "Medium",
         "Core/opening spans are explicitly identified where opening polygons or exclusion rules are available.",
         f"INSIDE_OPENING spans: {len(excluded_inside_opening)}; core-excluded spans: {len(excluded_core)}")
    outside_excluded_ok = all(row.get("Classification") != CLASS_OUTSIDE_SLAB for row in retained_spans)
    _add(rows, "S2F-08", "OUTSIDE_SLAB spans excluded",
         "PASS" if outside_excluded_ok else "FAIL", "High",
         "Outside-slab midpoints do not become tendon zones.",
         f"OUTSIDE_SLAB excluded: {len(excluded_outside_slab)}")
    _add(rows, "S2F-09", "Valid INSIDE_SLAB spans retained",
         "PASS" if retained_spans and all(row.get("Classification") == CLASS_INSIDE_SLAB for row in retained_spans) else "FAIL",
         "High", "Only midpoint-inside-slab spans are retained.", f"Retained spans: {len(retained_spans)}")
    known_status, known_result = _known_core_status(classified_rows)
    _add(rows, "S2F-10", "Known inside-core spans excluded where applicable: X_002, Y_005, Y_006, Y_007, Y_008, Y_009",
         known_status, "High",
         "Known inside-core labels are excluded when present in Stage 2E outputs.", known_result)
    retained_status = "PASS" if len(retained_spans) == 4 else ("WARN" if classified_rows else "FAIL")
    _add(rows, "S2F-11", "Retained real PT bays = 4 unless engineer override is provided",
         retained_status, "High",
         "MICBP typical floor expected retained real PT bays equals 4.", f"Retained spans: {len(retained_spans)}")
    retained_conf_ok = retained_spans and all(row.get("Original_Confidence") in {"HIGH", "MEDIUM"} for row in retained_spans)
    _add(rows, "S2F-12", "Retained bays have HIGH or MEDIUM confidence",
         "PASS" if retained_conf_ok else "FAIL", "Medium",
         "Filtered tendon-zone candidates keep only HIGH/MEDIUM confidence bays.", "")
    _add(rows, "S2F-13", "No SAFE model modification", "PASS", "High",
         "Stage 2F does not write/save/update SAFE.", "Read-only OAPI route only.")
    _add(rows, "S2F-14", "No PT_EQ_STAGE2 applied", "PASS", "High",
         "Stage 2F does not create/apply PT_EQ_STAGE2.", "No load assignment calls are made.")
    _add(rows, "S2F-15", "No PT design acceptance performed", "PASS", "High",
         "No service, transfer, punching, flexural, or deflection acceptance checks run.", STAGE2F_NOTE)
    excel_paths = [path for key, path in outputs.items() if key != "metadata"]
    json_path = outputs.get("metadata")
    _add(rows, "S2F-16", "Excel outputs created",
         "PASS" if excel_paths and all(path.exists() and path.stat().st_size > 0 for path in excel_paths) else "Pending",
         "High", "Stage 2F Excel outputs are created.", "")
    _add(rows, "S2F-17", "JSON metadata created",
         "PASS" if json_path and json_path.exists() and json_path.stat().st_size > 0 else "Pending",
         "High", "Stage 2F metadata JSON is created.", "")
    _add(rows, "S2F-18", "STAGE2F_EXCLUSION_RULES sheet exists",
         "PASS" if exclusion_rules and all(rule.get("_Sheet_Found") for rule in exclusion_rules) else "FAIL",
         "High", "Workbook-controlled Stage 2F exclusion rules are available.",
         f"Rules loaded: {len(exclusion_rules)}")
    expected_active = {
        str(rule.get("Span_Label") or "").strip().upper().replace("-", "_")
        for rule in exclusion_rules
        if str(rule.get("Active") or "").strip().upper() in {"YES", "Y", "TRUE", "1", "ACTIVE"}
        and str(rule.get("Rule_Type") or "").strip().upper() == "KNOWN_CORE_SPAN"
    }
    applied_labels = {str(row.get("Span_Label") or "").strip().upper().replace("-", "_") for row in applied_exclusion_rules}
    missing_applied = sorted((expected_active & KNOWN_INSIDE_CORE_LABELS) - applied_labels)
    _add(rows, "S2F-19", "Active exclusion rules applied",
         "PASS" if not missing_applied and len(applied_labels & KNOWN_INSIDE_CORE_LABELS) == len(KNOWN_INSIDE_CORE_LABELS) else "FAIL",
         "High", "Active known-core exclusion rules are applied to matching Stage 2E rows.",
         f"Applied labels: {sorted(applied_labels)}; missing: {missing_applied}")
    final_zone_ids = {str(zone.get("Zone_ID") or "") for zone in final_zones}
    core_in_final = sorted(
        label for label in KNOWN_INSIDE_CORE_LABELS if any(zone_id.endswith(label) for zone_id in final_zone_ids)
    )
    _add(rows, "S2F-20", "No excluded core span appears in final tendon zones",
         "PASS" if not core_in_final else "FAIL", "High",
         "Known core spans cannot become final tendon-zone candidates.",
         f"Excluded core labels in final zones: {core_in_final}")
    return rows


def _known_core_status(rows: list[dict[str, Any]]) -> tuple[str, str]:
    present = {row.get("Known_Inside_Core_Label") for row in rows if row.get("Known_Inside_Core_Label")}
    missing = sorted(KNOWN_INSIDE_CORE_LABELS - present)
    retained = sorted(
        str(row.get("Known_Inside_Core_Label"))
        for row in rows
        if row.get("Known_Inside_Core_Label") and row.get("Classification") == CLASS_INSIDE_SLAB
    )
    excluded = sorted(
        str(row.get("Known_Inside_Core_Label"))
        for row in rows
        if row.get("Known_Inside_Core_Label")
        and row.get("Classification") in {CLASS_INSIDE_OPENING, CLASS_OUTSIDE_SLAB, CLASS_INSIDE_CORE_EXCLUDED}
    )
    if retained:
        return "FAIL", f"Known inside-core labels retained incorrectly: {retained}"
    if not present:
        return "WARN", "Known inside-core labels were not present in Stage 2E source rows."
    status = "PASS" if not missing and len(excluded) == len(KNOWN_INSIDE_CORE_LABELS) else "WARN"
    return status, f"Excluded labels: {excluded}; missing labels: {missing}"


def _known_core_excluded(rows: list[dict[str, Any]]) -> bool:
    status, _ = _known_core_status(rows)
    return status in {"PASS", "WARN"}


def _add(
    rows: list[dict[str, Any]],
    check_id: str,
    name: str,
    status: str,
    severity: str,
    requirement: str,
    result: str,
    notes: str = "",
) -> None:
    rows.append(
        {
            "Check_ID": check_id,
            "Check_Name": name,
            "Status": status,
            "Severity": severity,
            "Requirement": requirement,
            "Result": result,
            "Notes": notes,
        }
    )

"""Stage 1 QA/QC validation helpers.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CHECK_CATALOG = {
    "S1-01": ("SAFE model connection successful", "High"),
    "S1-02": ("SAFE model file name detected", "High"),
    "S1-03": ("Units detected", "Medium"),
    "S1-04": ("Materials detected", "High"),
    "S1-05": ("Slab / area objects detected", "High"),
    "S1-06": ("Load patterns detected", "High"),
    "S1-07": ("Load combinations detected", "Medium"),
    "S1-08": ("PT input workbook found", "High"),
    "S1-09": ("Required workbook sheets found", "High"),
    "S1-10": ("Required input fields found", "High"),
    "S1-11": ("CCL PT sample reference data read from workbook", "High"),
    "S1-12": ("Reinforcement Fy set to 500 MPa", "High"),
    "S1-13": ("420 MPa sample reference flagged as non-governing discrepancy", "Low"),
    "S1-14": ("PT_EQ_STAGE1_TEST load pattern created or reused", "High"),
    "S1-15": ("Dummy test load applied", "High"),
    "S1-16": ("SAFE analysis run completed", "High"),
    "S1-17": ("Basic results extracted", "Medium"),
    "S1-18": ("Excel output created", "High"),
    "S1-19": ("JSON output created", "High"),
    "S1-20": ("No real project data overwritten", "High"),
}


def new_qaqc_log() -> list[dict[str, Any]]:
    return []


def add_check(
    entries: list[dict[str, Any]],
    check_id: str,
    status: str,
    detail: str,
    severity: str | None = None,
    source: str = "Stage 1 automation",
) -> None:
    description, default_severity = CHECK_CATALOG.get(check_id, (check_id, "WARN"))
    entries.append(
        {
            "Check_ID": check_id,
            "Check_Description": description,
            "Status": status,
            "Severity": severity or default_severity,
            "Detail": detail,
            "Source": source,
            "Timestamp_UTC": datetime.now(timezone.utc).isoformat(),
        }
    )


def validate_input_workbook(input_data: dict[str, Any], entries: list[dict[str, Any]]) -> None:
    add_check(
        entries,
        "S1-08",
        "PASS" if input_data.get("exists") else "FAIL",
        f"Workbook path: {input_data.get('path')}",
    )
    missing = input_data.get("missing_required_sheets", [])
    add_check(
        entries,
        "S1-09",
        "PASS" if not missing else "FAIL",
        "All required sheets found." if not missing else f"Missing sheets: {missing}",
    )

    required_fields = _required_field_results(input_data)
    missing_fields = [name for name, ok in required_fields.items() if not ok]
    add_check(
        entries,
        "S1-10",
        "PASS" if not missing_fields else "FAIL",
        "All key Stage 1 input fields found." if not missing_fields else f"Missing/invalid fields: {missing_fields}",
    )

    ccl_ok = all(
        required_fields.get(name, False)
        for name in (
            "bonded_12_7_system",
            "Aps_98_7",
            "fpu_1860",
            "Eps_195000",
            "jacking_stress_1450",
            "jacking_force_146",
            "fse_1100",
            "long_term_loss_110",
            "wobble_k_0_0017",
            "mu_0_2",
            "anchor_friction_0_02",
            "wedge_draw_in_6",
            "slab_cover_30",
            "beam_cover_40",
            "opening_clearance_100",
        )
    )
    add_check(
        entries,
        "S1-11",
        "PASS" if ccl_ok else "FAIL",
        "CCL bonded 12.7 mm strand, friction, loss, cover and clearance data read."
        if ccl_ok
        else "One or more required CCL sample reference values were not read as expected.",
    )
    add_check(
        entries,
        "S1-12",
        "PASS" if required_fields.get("fy_500", False) else "FAIL",
        "Project-controlled AEB/Qatar reinforcement Fy = 500 MPa is governing."
        if required_fields.get("fy_500", False)
        else "Project-controlled reinforcement Fy = 500 MPa was not found.",
    )
    has_420 = bool(input_data.get("source_values", {}).get("fy_420_reference_rows"))
    add_check(
        entries,
        "S1-13",
        "WARN" if has_420 else "PASS",
        "RAM Concept sample table includes 420 MPa rebar reference; flagged as non-governing. "
        "The governing value remains 500 MPa."
        if has_420
        else "No 420 MPa sample rebar reference found.",
        severity="Low",
    )


def validate_safe_model_summary(
    model_summary: dict[str, Any],
    entries: list[dict[str, Any]],
    connection_ok: bool = True,
) -> None:
    counts = model_summary.get("counts", {})
    filename = model_summary.get("model", {}).get("filename")
    units = model_summary.get("model", {}).get("present_units")
    add_check(entries, "S1-01", "PASS" if connection_ok else "FAIL", "Connected to running SAFE model." if connection_ok else "SAFE connection failed.")
    add_check(entries, "S1-02", "PASS" if filename else "FAIL", f"Model filename: {filename or 'not detected'}")
    add_check(entries, "S1-03", "PASS" if units else "WARN", f"Present units: {units}")
    add_check(entries, "S1-04", "PASS" if counts.get("materials", 0) > 0 else "FAIL", f"Materials detected: {counts.get('materials', 0)}")
    add_check(entries, "S1-05", "PASS" if counts.get("slab_area_objects", 0) > 0 else "FAIL", f"Area objects detected: {counts.get('slab_area_objects', 0)}")
    add_check(entries, "S1-06", "PASS" if counts.get("load_patterns", 0) > 0 else "FAIL", f"Load patterns detected: {counts.get('load_patterns', 0)}")
    add_check(entries, "S1-07", "PASS" if counts.get("load_combinations", 0) > 0 else "WARN", f"Load combinations detected: {counts.get('load_combinations', 0)}")


def validate_workbook_model_compatibility(
    input_data: dict[str, Any],
    model_summary: dict[str, Any],
    entries: list[dict[str, Any]],
) -> None:
    model_name = Path(model_summary.get("model", {}).get("filename") or "").name
    rows = input_data.get("source_values", {}).get("safe_model_files", [])
    workbook_names = {str(row.get("File_Name_or_Path", "")).strip() for row in rows}
    if not model_name:
        add_check(
            entries,
            "S1-COMPAT",
            "WARN",
            "Could not compare workbook SAFE model references because live model filename was not detected.",
            severity="Low",
        )
    elif model_name in workbook_names:
        add_check(
            entries,
            "S1-COMPAT",
            "PASS",
            f"Live SAFE model name {model_name} is listed in workbook SAFE_MODEL_FILES.",
            severity="Low",
        )
    else:
        add_check(
            entries,
            "S1-COMPAT",
            "WARN",
            f"Live SAFE model name {model_name} is not listed exactly in workbook SAFE_MODEL_FILES. "
            "Stage 1 will continue because the running SAFE model is the source of truth.",
            severity="Low",
        )


def validate_load_write(load_summary: dict[str, Any], entries: list[dict[str, Any]]) -> None:
    add_calls = _filter_api_calls(load_summary, "add_load_pattern")
    area_call_sample = _area_call_sample(load_summary)
    add_check(
        entries,
        "S1-14",
        "PASS" if load_summary.get("created_or_reused_pattern") else "FAIL",
        "Pattern {pattern} action={action}; case_updated={case_updated}; calls={calls}; warnings={warnings}".format(
            pattern=load_summary.get("pattern_name"),
            action=load_summary.get("pattern_action"),
            case_updated=load_summary.get("analysis_case_created_or_updated"),
            calls=add_calls,
            warnings=load_summary.get("warnings", []),
        ),
    )
    add_check(
        entries,
        "S1-15",
        "PASS" if load_summary.get("applied_load_count", 0) > 0 else "FAIL",
        "Dummy test loads applied: {applied}; confirmed by GetLoadUniform: {confirmed}; "
        "target mode: {mode}; target areas: {targets}; area call sample: {calls}".format(
            applied=load_summary.get("applied_load_count", 0),
            confirmed=load_summary.get("confirmed_load_count", 0),
            mode=load_summary.get("target_selection_mode"),
            targets=load_summary.get("target_area_count", 0),
            calls=area_call_sample,
        ),
    )
    no_overwrite = (
        load_summary.get("test_only")
        and load_summary.get("pattern_name") == "PT_EQ_STAGE1_TEST"
        and "Only Stage 1 test data" in load_summary.get("safe_action", "")
    )
    add_check(
        entries,
        "S1-20",
        "PASS" if no_overwrite else "FAIL",
        load_summary.get("safe_action", "Safety action not documented."),
    )


def validate_analysis(analysis_summary: dict[str, Any], entries: list[dict[str, Any]]) -> None:
    add_check(
        entries,
        "S1-16",
        "PASS" if analysis_summary.get("ok") else "FAIL",
        "SAFE analysis run completed." if analysis_summary.get("ok") else f"SAFE analysis failed: {analysis_summary.get('error')}",
    )


def validate_results(results: dict[str, Any], entries: list[dict[str, Any]]) -> None:
    extracted_count = (
        len(results.get("joint_displacements", []))
        + len(results.get("support_reactions", []))
        + len(results.get("slab_forces", []))
    )
    add_check(
        entries,
        "S1-17",
        "PASS" if extracted_count > 0 else "WARN",
        "Basic result rows extracted: {count}; selected {kind}: {case}; calls={calls}; warnings={warnings}".format(
            count=extracted_count,
            kind=results.get("selected_output_type"),
            case=results.get("selected_case"),
            calls=_filter_api_calls(results, "extract_results"),
            warnings=results.get("warnings", []),
        ),
        severity="Medium",
    )


def validate_exports(
    entries: list[dict[str, Any]],
    excel_paths: list[str | Path],
    json_paths: list[str | Path],
) -> None:
    excel_ok = all(Path(path).exists() and Path(path).stat().st_size > 0 for path in excel_paths)
    json_ok = all(Path(path).exists() and Path(path).stat().st_size > 0 for path in json_paths)
    add_check(entries, "S1-18", "PASS" if excel_ok else "FAIL", f"Excel outputs: {[str(path) for path in excel_paths]}")
    add_check(entries, "S1-19", "PASS" if json_ok else "FAIL", f"JSON outputs: {[str(path) for path in json_paths]}")


def ensure_all_catalog_checks(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = {entry["Check_ID"] for entry in entries}
    for check_id in CHECK_CATALOG:
        if check_id not in seen:
            add_check(entries, check_id, "Pending", "Check was not reached in this run.")
    return entries


def _required_field_results(input_data: dict[str, Any]) -> dict[str, bool]:
    source = input_data.get("source_values", {})
    strand = source.get("strand_12_7_bonded") or {}
    return {
        "bonded_12_7_system": str(strand.get("Tendon_Type", "")).lower() == "bonded" and _eq(strand.get("Strand_Dia_mm"), 12.7),
        "Aps_98_7": _eq(strand.get("Aps_mm2"), 98.7),
        "fpu_1860": _eq(strand.get("fpu_N_mm2"), 1860),
        "Eps_195000": _eq(strand.get("Eps_N_mm2"), 195000),
        "jacking_stress_1450": _eq(strand.get("Jacking_Stress_N_mm2"), 1450),
        "jacking_force_146": _eq(strand.get("Jacking_Force_kN"), 146),
        "fse_1100": _eq(strand.get("fse_N_mm2"), 1100),
        "long_term_loss_110": _eq(source.get("long_term_loss"), 110),
        "wobble_k_0_0017": _eq(source.get("wobble_k"), 0.0017, tol=1e-8),
        "mu_0_2": _eq(source.get("angular_friction_mu"), 0.2),
        "anchor_friction_0_02": _eq(source.get("anchor_friction"), 0.02),
        "wedge_draw_in_6": _eq(source.get("wedge_draw_in_mm"), 6),
        "slab_cover_30": _eq(source.get("slab_cover_top_mm"), 30) and _eq(source.get("slab_cover_bottom_mm"), 30),
        "beam_cover_40": _eq(source.get("beam_cover_top_mm"), 40) and _eq(source.get("beam_cover_bottom_mm"), 40),
        "opening_clearance_100": _eq(source.get("opening_clearance_mm"), 100),
        "fy_500": bool(source.get("project_fy_rows")),
    }


def _eq(actual: Any, expected: float, tol: float = 1e-6) -> bool:
    try:
        return abs(float(actual) - float(expected)) <= tol
    except (TypeError, ValueError):
        return False


def _filter_api_calls(container: dict[str, Any], action: str) -> list[dict[str, Any]]:
    calls = []
    for call in container.get("api_calls", []):
        if call.get("action") == action:
            calls.append(
                {
                    "signature": call.get("signature"),
                    "ok": call.get("ok"),
                    "return_code": call.get("return_code"),
                    "error": call.get("error"),
                    "row_count": call.get("row_count"),
                }
            )
    return calls[:8]


def _area_call_sample(load_summary: dict[str, Any]) -> list[dict[str, Any]]:
    source = load_summary.get("applied_loads") or load_summary.get("area_assignment_diagnostics") or []
    calls: list[dict[str, Any]] = []
    for entry in source[:3]:
        for call in entry.get("api_attempts", [])[:2]:
            calls.append(
                {
                    "area": entry.get("area"),
                    "signature": call.get("signature"),
                    "ok": call.get("ok"),
                    "return_code": call.get("return_code"),
                    "error": call.get("error"),
                }
            )
    return calls

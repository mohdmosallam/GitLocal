"""Stage 2A preparation command.

Stage 2A preparation only. No PT design acceptance has been performed.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SRC_ROOT = Path(__file__).resolve().parents[1]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from stage2.equivalent_load_calculator import calculate_equivalent_loads, build_zone_summary
from stage2.stage2_exporter import STAGE2A_NOTE, export_stage2a_outputs
from stage2.stage2_input_reader import REQUIRED_SHEETS, read_stage2_workbook, table
from stage2.tendon_profile_schema import build_profiles_by_zone, build_span_profiles
from stage2.tendon_zone_schema import ALLOWED_SYSTEMS, EXPECTED_STRANDS, build_systems, build_zones


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx"
DEFAULT_OUTPUT = PROJECT_ROOT / "output"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2A equivalent load preparation tables.")
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Path to PT input workbook.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT), help="Output folder.")
    args = parser.parse_args(argv)

    input_data = read_stage2_workbook(args.input)
    systems = build_systems(table(input_data, "STRAND_PROPERTIES"), table(input_data, "DUCT_SYSTEMS"))
    zones = build_zones(table(input_data, "TENDON_ZONES"))
    spans = build_span_profiles(table(input_data, "TENDON_PROFILE_RULES"), zones)
    build_profiles_by_zone(spans)
    zone_summary = build_zone_summary(zones, spans, systems)
    equivalent_loads = calculate_equivalent_loads(zones, spans, systems)

    qaqc = build_qaqc_log(input_data, systems, zones, spans, equivalent_loads, exports_created=False, metadata_created=False)
    metadata = build_metadata(input_data, zone_summary, equivalent_loads, qaqc)
    paths = export_stage2a_outputs(args.output_dir, zone_summary, equivalent_loads, qaqc, metadata)

    qaqc = build_qaqc_log(input_data, systems, zones, spans, equivalent_loads, exports_created=True, metadata_created=True)
    metadata = build_metadata(input_data, zone_summary, equivalent_loads, qaqc)
    paths = export_stage2a_outputs(args.output_dir, zone_summary, equivalent_loads, qaqc, metadata)

    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    warn_count = sum(1 for row in qaqc if row["Status"] == "WARN")
    print(STAGE2A_NOTE)
    print(f"Stage 2A outputs written to: {Path(args.output_dir).resolve()}")
    print(f"QA/QC status: {fail_count} FAIL, {warn_count} WARN")
    for label, path in paths.items():
        print(f"{label}: {path}")
    return 1 if fail_count else 0


def build_qaqc_log(
    input_data: Any,
    systems: dict[str, Any],
    zones: list[Any],
    spans: list[Any],
    equivalent_loads: list[dict[str, Any]],
    exports_created: bool,
    metadata_created: bool,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    _add(rows, "S2A-01", "PT input workbook readable", "PASS" if input_data.workbook_path.exists() else "FAIL", "High", "Workbook opens and required sheets can be read.", str(input_data.workbook_path), STAGE2A_NOTE)
    for check_id, sheet in (("S2A-02", "TENDON_ZONES"), ("S2A-03", "TENDON_PROFILE_RULES"), ("S2A-04", "EQUIVALENT_LOAD_ASSUMPTIONS")):
        _add(rows, check_id, f"{sheet} sheet exists", "PASS" if sheet in input_data.sheet_names else "FAIL", "High", f"{sheet} sheet is present.", f"Missing sheets: {input_data.missing_sheets}", "")

    zone_systems_ok = all(zone.tendon_system in ALLOWED_SYSTEMS for zone in zones) and bool(zones)
    _add(rows, "S2A-05", "Tendon system names match CCL XF10/XF20", "PASS" if zone_systems_ok else "FAIL", "High", "Only accepted CCL system names are used.", f"Zone count: {len(zones)}", _collect_warnings([zone.validate() for zone in zones]))

    strands_ok = all(zone.strands_per_duct == EXPECTED_STRANDS.get(zone.tendon_system) for zone in zones) and bool(zones)
    _add(rows, "S2A-06", "Strand count per duct valid: XF10 = 3, XF20 = 5", "PASS" if strands_ok else "FAIL", "High", "XF10 = 3 and XF20 = 5.", "", "")

    system_warnings = []
    for system in systems.values():
        system_warnings.extend(system.validate())
    values_ok = not system_warnings and all(name in systems for name in ALLOWED_SYSTEMS)
    _add(rows, "S2A-07", "fse, fpu, Aps, jacking force are available", "PASS" if values_ok else "FAIL", "High", "Required strand values are readable.", f"Systems: {sorted(systems)}", "; ".join(system_warnings))

    span_ok = all(span.calculated_span_length_m > 0 for span in spans) and bool(spans)
    _add(rows, "S2A-08", "Span length L > 0", "PASS" if span_ok else "FAIL", "High", "Each profile has positive L.", f"Span count: {len(spans)}", "")

    drape_ok = all(span.calculated_drape_m > 0 for span in spans) and bool(spans)
    _add(rows, "S2A-09", "Drape a > 0", "PASS" if drape_ok else "FAIL", "High", "Each profile has positive drape.", "", "")

    radius_ok = all(span.minimum_radius_m >= 1.5 for span in spans) and bool(spans)
    _add(rows, "S2A-10", "Minimum radius ≥ 1.5 m", "PASS" if radius_ok else "FAIL", "High", "Each profile minimum radius is at least 1.5 m.", "", "")

    cover_ok = all(span.cover_check_status.upper() != "FAIL" for span in spans) and bool(spans)
    _add(rows, "S2A-11", "Cover check status is not FAIL", "PASS" if cover_ok else "FAIL", "Medium", "Profile cover status is not FAIL.", "", "")

    wp_ok = any(row.get("wp_kN_per_m", 0) > 0 for row in equivalent_loads)
    p_ok = any(row.get("Anchor_P_kN", 0) > 0 for row in equivalent_loads)
    m_ok = any(row.get("Anchor_M_kNm", 0) > 0 for row in equivalent_loads)
    _add(rows, "S2A-12", "Equivalent uplift wp calculated", "PASS" if wp_ok else "FAIL", "High", "Equivalent uplift table contains calculated wp.", f"Rows: {len(equivalent_loads)}", "")
    _add(rows, "S2A-13", "Anchor force P calculated", "PASS" if p_ok else "FAIL", "High", "Equivalent load table contains Pe/anchor P.", "", "")
    _add(rows, "S2A-14", "Anchor moment P·e calculated", "PASS" if m_ok else "FAIL", "High", "Equivalent load table contains anchor moment.", "", "")
    _add(rows, "S2A-15", "No PT_EQ_STAGE2 load applied to SAFE", "PASS", "High", "Stage 2A does not connect to SAFE or write PT_EQ_STAGE2.", "No SAFE OAPI calls are made by main_stage2a.py.", "")
    _add(rows, "S2A-16", "No SAFE .FDB file modified", "PASS", "High", "No SAFE model file is touched by Stage 2A.", "Stage 2A reads workbook only and writes output tables.", "")
    _add(rows, "S2A-17", "No PT design acceptance checks executed", "PASS", "High", "No stress, punching, flexural, or final acceptance checks run.", STAGE2A_NOTE, "")
    _add(rows, "S2A-18", "Excel outputs created", "PASS" if exports_created else "Pending", "High", "Stage 2A Excel outputs are created.", "", "")
    _add(rows, "S2A-19", "JSON metadata created", "PASS" if metadata_created else "Pending", "High", "Stage 2A metadata JSON is created.", "", "")
    return rows


def build_metadata(
    input_data: Any,
    zone_summary: list[dict[str, Any]],
    equivalent_loads: list[dict[str, Any]],
    qaqc: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "stage_note": STAGE2A_NOTE,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_workbook": str(input_data.workbook_path),
        "required_sheets": REQUIRED_SHEETS,
        "missing_sheets": input_data.missing_sheets,
        "missing_columns": input_data.missing_columns,
        "zone_summary_rows": len(zone_summary),
        "equivalent_load_rows": len(equivalent_loads),
        "qaqc_status_counts": {
            "PASS": sum(1 for row in qaqc if row["Status"] == "PASS"),
            "WARN": sum(1 for row in qaqc if row["Status"] == "WARN"),
            "FAIL": sum(1 for row in qaqc if row["Status"] == "FAIL"),
            "Pending": sum(1 for row in qaqc if row["Status"] == "Pending"),
        },
        "safe_oapi_used": False,
        "pt_eq_stage2_applied": False,
        "safe_fdb_modified": False,
        "pt_design_acceptance_performed": False,
    }


def _add(
    rows: list[dict[str, Any]],
    check_id: str,
    check_name: str,
    status: str,
    severity: str,
    requirement: str,
    result: str,
    notes: str,
) -> None:
    rows.append(
        {
            "Check_ID": check_id,
            "Check_Name": check_name,
            "Status": status,
            "Severity": severity,
            "Requirement": requirement,
            "Result": result,
            "Notes": notes,
        }
    )


def _collect_warnings(groups: list[list[str]]) -> str:
    warnings = [warning for group in groups for warning in group]
    return "; ".join(warnings)


if __name__ == "__main__":
    raise SystemExit(main())


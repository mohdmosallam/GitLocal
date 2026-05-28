"""Stage 2D automatic tendon zoning proposal command.

Stage 2D automatic tendon zoning proposal only. SAFE read-only. No PT load
applied and no PT design acceptance performed.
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

from stage2.stage2c_input_reader import read_stage2c_workbook, table
from stage2.stage2c_zone_builder import build_systems
from stage2.stage2d_auto_load_target_generator import (
    build_auto_equivalent_load_rows,
    generate_auto_load_targets,
)
from stage2.stage2d_auto_profile_generator import generate_auto_tendon_profiles
from stage2.stage2d_auto_zone_generator import (
    apply_load_targets_to_zones,
    read_auto_zoning_settings,
    generate_auto_tendon_zones,
)
from stage2.stage2d_exporter import export_stage2d_outputs
from stage2.stage2d_safe_readonly_reader import (
    STAGE2D_NOTE,
    Stage2DSafeReadResult,
    apply_workbook_thickness_fallback,
    read_safe_model_readonly,
)
from stage2.stage2d_span_generator import generate_spans
from stage2.stage2d_support_line_detector import detect_support_lines
from stage2.stage2d_validator import build_engineering_sanity_report, build_stage2d_qaqc


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx"
DEFAULT_OUTPUT = PROJECT_ROOT / "output"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2D automatic tendon zoning proposal.")
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Path to PT input workbook.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT), help="Output folder.")
    parser.add_argument("--dry-run", action="store_true", help="Read SAFE only and generate proposal outputs.")
    parser.add_argument("--no-safe-write", action="store_true", help="Enforce no SAFE write. This is always true in Stage 2D.")
    args = parser.parse_args(argv)

    try:
        safe_read = read_safe_model_readonly()
    except Exception as exc:
        print(STAGE2D_NOTE)
        print("Could not perform live SAFE read-only run on this machine.")
        print(f"Reason: {exc}")
        print("Stage 2D live SAFE read-only run must be performed on the corporate SAFE machine.")
        return 2

    paths, qaqc = run_stage2d_pipeline(safe_read, Path(args.input), Path(args.output_dir))
    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    warn_count = sum(1 for row in qaqc if row["Status"] == "WARN")
    print(STAGE2D_NOTE)
    print(f"SAFE OAPI mode: {safe_read.safe_oapi_mode}")
    print(f"Stage 2D outputs written to: {Path(args.output_dir).resolve()}")
    print(f"QA/QC status: {fail_count} FAIL, {warn_count} WARN")
    for label, path in paths.items():
        print(f"{label}: {path}")
    return 1 if fail_count else 0


def run_stage2d_pipeline(
    safe_read: Stage2DSafeReadResult,
    input_workbook: Path,
    output_dir: Path,
) -> tuple[dict[str, Path], list[dict[str, Any]]]:
    input_data = read_stage2c_workbook(input_workbook)
    systems = build_systems(table(input_data, "STRAND_PROPERTIES"), table(input_data, "DUCT_SYSTEMS"))
    settings = read_auto_zoning_settings(input_workbook)
    safe_read.geometry = apply_workbook_thickness_fallback(safe_read.geometry, settings)
    support_lines = detect_support_lines(
        safe_read.geometry,
        float(settings["support_grouping_tolerance_m"]),
        min_support_count=int(float(settings["support_line_min_support_count"])),
        merge_tolerance_m=float(settings["support_line_merge_tolerance_m"]),
    )
    spans = generate_spans(
        support_lines,
        minimum_zone_width_m=float(settings["minimum_zone_width_m"]),
        maximum_zone_width_m=float(settings["maximum_zone_width_m"]),
        minimum_valid_span_m=float(settings["minimum_valid_span_m"]),
        preferred_min_span_m=float(settings["preferred_min_span_m"]),
        preferred_max_span_m=float(settings["preferred_max_span_m"]),
    )
    zones = generate_auto_tendon_zones(spans, safe_read.geometry, settings)
    load_targets = generate_auto_load_targets(zones, safe_read.geometry, settings)
    zones = apply_load_targets_to_zones(zones, load_targets)
    profiles = generate_auto_tendon_profiles(zones, safe_read.geometry, settings)
    equivalent_loads = build_auto_equivalent_load_rows(zones, profiles, load_targets, systems)
    qaqc = build_stage2d_qaqc(safe_read, support_lines, spans, zones, profiles, load_targets, equivalent_loads)
    engineering_sanity = build_engineering_sanity_report(safe_read.geometry, spans, zones, profiles, load_targets, equivalent_loads, qaqc)
    metadata = build_metadata(safe_read, input_workbook, support_lines, spans, zones, profiles, equivalent_loads, qaqc)
    paths = export_stage2d_outputs(output_dir, support_lines, spans, zones, profiles, load_targets, equivalent_loads, engineering_sanity, qaqc, metadata)

    qaqc = build_stage2d_qaqc(safe_read, support_lines, spans, zones, profiles, load_targets, equivalent_loads, outputs=paths)
    engineering_sanity = build_engineering_sanity_report(safe_read.geometry, spans, zones, profiles, load_targets, equivalent_loads, qaqc)
    metadata = build_metadata(safe_read, input_workbook, support_lines, spans, zones, profiles, equivalent_loads, qaqc)
    paths = export_stage2d_outputs(output_dir, support_lines, spans, zones, profiles, load_targets, equivalent_loads, engineering_sanity, qaqc, metadata)
    return paths, qaqc


def build_metadata(
    safe_read: Stage2DSafeReadResult,
    input_workbook: Path,
    support_lines: list[dict[str, Any]],
    spans: list[dict[str, Any]],
    zones: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    equivalent_loads: list[dict[str, Any]],
    qaqc: list[dict[str, Any]],
) -> dict[str, Any]:
    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    non_live_warn_count = sum(1 for row in qaqc if row["Status"] == "WARN" and row.get("Check_ID") != "S2D-01")
    return {
        "stage_note": STAGE2D_NOTE,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_workbook": str(input_workbook),
        "safe_model_filename": safe_read.safe_model_filename,
        "safe_oapi_used": safe_read.safe_oapi_used,
        "safe_oapi_mode": safe_read.safe_oapi_mode,
        "safe_fdb_modified": False,
        "pt_eq_stage2_applied": False,
        "pt_design_acceptance_performed": False,
        "support_line_count": len(support_lines),
        "span_count": len(spans),
        "auto_zone_count": len(zones),
        "auto_profile_count": len(profiles),
        "equivalent_load_row_count": len(equivalent_loads),
        "qaqc_status_counts": {
            "PASS": sum(1 for row in qaqc if row["Status"] == "PASS"),
            "WARN": sum(1 for row in qaqc if row["Status"] == "WARN"),
            "FAIL": fail_count,
            "Pending": sum(1 for row in qaqc if row["Status"] == "Pending"),
        },
        "ready_for_engineer_review": fail_count == 0 and non_live_warn_count == 0,
        "ready_for_safe_write": False,
    }


if __name__ == "__main__":
    raise SystemExit(main())

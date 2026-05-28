"""Stage 2C real tendon zoning preparation command.

Stage 2C real tendon zoning input preparation only. No SAFE write and no PT
design acceptance has been performed.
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

from stage2.stage2c_equivalent_load_table import (
    build_balance_targets,
    build_equivalent_load_rows,
    build_zone_summary,
)
from stage2.stage2c_exporter import export_stage2c_outputs
from stage2.stage2c_input_reader import REQUIRED_SHEETS, STAGE2C_NOTE, read_stage2c_workbook, table
from stage2.stage2c_validator import build_stage2c_qaqc
from stage2.stage2c_zone_builder import build_load_targets, build_profiles, build_systems, build_zones


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx"
DEFAULT_OUTPUT = PROJECT_ROOT / "output"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2C real tendon zoning preparation tables.")
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Path to PT input workbook.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT), help="Output folder.")
    args = parser.parse_args(argv)

    input_data = read_stage2c_workbook(args.input)
    systems = build_systems(table(input_data, "STRAND_PROPERTIES"), table(input_data, "DUCT_SYSTEMS"))
    zones = build_zones(table(input_data, "REAL_TENDON_ZONES"))
    profiles = build_profiles(table(input_data, "REAL_TENDON_PROFILES"))
    load_targets = build_load_targets(table(input_data, "REAL_ZONE_LOAD_TARGETS"))

    zone_summary = build_zone_summary(zones, profiles, systems)
    balance_targets = build_balance_targets(zones, load_targets)
    equivalent_loads = build_equivalent_load_rows(zones, profiles, systems, load_targets)
    qaqc = build_stage2c_qaqc(input_data, zones, profiles, load_targets, equivalent_loads)
    metadata = build_metadata(input_data, zones, profiles, equivalent_loads, qaqc)
    paths = export_stage2c_outputs(args.output_dir, zone_summary, equivalent_loads, balance_targets, qaqc, metadata)

    qaqc = build_stage2c_qaqc(input_data, zones, profiles, load_targets, equivalent_loads, outputs=paths)
    metadata = build_metadata(input_data, zones, profiles, equivalent_loads, qaqc)
    paths = export_stage2c_outputs(args.output_dir, zone_summary, equivalent_loads, balance_targets, qaqc, metadata)

    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    warn_count = sum(1 for row in qaqc if row["Status"] == "WARN")
    print(STAGE2C_NOTE)
    print(f"Stage 2C outputs written to: {Path(args.output_dir).resolve()}")
    print(f"QA/QC status: {fail_count} FAIL, {warn_count} WARN")
    for label, path in paths.items():
        print(f"{label}: {path}")
    return 1 if fail_count else 0


def build_metadata(
    input_data: Any,
    zones: list[Any],
    profiles: list[Any],
    equivalent_loads: list[dict[str, Any]],
    qaqc: list[dict[str, Any]],
) -> dict[str, Any]:
    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    warn_count = sum(1 for row in qaqc if row["Status"] == "WARN")
    all_confirmed = (
        bool(zones)
        and all(getattr(zone, "is_engineer_confirmed", False) for zone in zones)
        and all(getattr(profile, "is_engineer_confirmed", False) for profile in profiles)
    )
    return {
        "stage_note": STAGE2C_NOTE,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_workbook": str(input_data.workbook_path),
        "required_sheets": REQUIRED_SHEETS,
        "missing_sheets": input_data.missing_sheets,
        "missing_columns": input_data.missing_columns,
        "real_zone_count": len(zones),
        "real_profile_count": len(profiles),
        "equivalent_load_row_count": len(equivalent_loads),
        "qaqc_status_counts": {
            "PASS": sum(1 for row in qaqc if row["Status"] == "PASS"),
            "WARN": warn_count,
            "FAIL": fail_count,
            "Pending": sum(1 for row in qaqc if row["Status"] == "Pending"),
        },
        "safe_oapi_used": False,
        "pt_eq_stage2_applied": False,
        "safe_fdb_modified": False,
        "pt_design_acceptance_performed": False,
        "stage2c_ready_for_safe_write": all_confirmed and fail_count == 0 and warn_count == 0,
    }


if __name__ == "__main__":
    raise SystemExit(main())

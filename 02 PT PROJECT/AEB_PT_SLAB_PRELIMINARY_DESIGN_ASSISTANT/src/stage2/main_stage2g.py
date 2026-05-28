"""Stage 2G refined tendon-zone review package command."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

SRC_ROOT = Path(__file__).resolve().parents[1]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from stage2.stage2c_input_reader import read_stage2c_workbook, table
from stage2.stage2c_zone_builder import build_systems
from stage2.stage2g_equivalent_load_builder import build_engineer_review_summary, build_stage2g_equivalent_loads
from stage2.stage2g_exporter import export_stage2g_outputs
from stage2.stage2g_load_target_refiner import refine_load_targets
from stage2.stage2g_profile_refiner import refine_tendon_profiles
from stage2.stage2g_validator import build_stage2g_qaqc
from stage2.stage2g_zone_refiner import STAGE2G_LONG_NOTE, refine_tendon_zones


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx"
DEFAULT_OUTPUT = PROJECT_ROOT / "output"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2G refined tendon zoning review package.")
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Path to PT input workbook.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT), help="Output folder.")
    parser.add_argument(
        "--allow-mock-source",
        action="store_true",
        help="Allow mock Stage 2F metadata for local format testing. Default requires live READ_ONLY Stage 2F source.",
    )
    args = parser.parse_args(argv)

    paths, qaqc, metadata = run_stage2g_pipeline(Path(args.input), Path(args.output_dir), allow_mock_source=args.allow_mock_source)
    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    warn_count = sum(1 for row in qaqc if row["Status"] == "WARN")
    print(STAGE2G_LONG_NOTE)
    print(f"Stage 2G outputs written to: {Path(args.output_dir).resolve()}")
    print(f"Refined zones: {metadata['refined_zone_count']}")
    print(f"Equivalent load rows: {metadata['equivalent_load_row_count']}")
    print(f"QA/QC status: {fail_count} FAIL, {warn_count} WARN")
    for label, path in paths.items():
        print(f"{label}: {path}")
    return 1 if fail_count else 0


def run_stage2g_pipeline(
    input_workbook: Path,
    output_dir: Path,
    allow_mock_source: bool = False,
) -> tuple[dict[str, Path], list[dict[str, Any]], dict[str, Any]]:
    source = read_stage2g_sources(output_dir)
    input_data = read_stage2c_workbook(input_workbook)
    systems = build_systems(table(input_data, "STRAND_PROPERTIES"), table(input_data, "DUCT_SYSTEMS"))
    refined_zones = refine_tendon_zones(
        source["stage2f_final_tendon_zones"],
        source["stage2e_auto_spans"],
        source["stage2e_auto_tendon_zones"],
    )
    profiles = refine_tendon_profiles(refined_zones, source["stage2e_auto_tendon_profiles"], source["stage2e_auto_load_targets"])
    load_targets = refine_load_targets(refined_zones, source["stage2e_auto_load_targets"])
    equivalent_loads = build_stage2g_equivalent_loads(refined_zones, profiles, load_targets, systems)
    review_summary = build_engineer_review_summary(equivalent_loads)
    qaqc = build_stage2g_qaqc(
        source["stage2f_final_tendon_zones"],
        refined_zones,
        profiles,
        load_targets,
        equivalent_loads,
        source_stage2f_metadata=source["stage2f_metadata"],
        allow_mock_source=allow_mock_source,
    )
    metadata = build_metadata(input_workbook, source["stage2f_metadata"], refined_zones, profiles, equivalent_loads, qaqc, allow_mock_source)
    paths = export_stage2g_outputs(output_dir, refined_zones, profiles, load_targets, equivalent_loads, review_summary, qaqc, metadata)

    qaqc = build_stage2g_qaqc(
        source["stage2f_final_tendon_zones"],
        refined_zones,
        profiles,
        load_targets,
        equivalent_loads,
        source_stage2f_metadata=source["stage2f_metadata"],
        allow_mock_source=allow_mock_source,
        outputs=paths,
    )
    metadata = build_metadata(input_workbook, source["stage2f_metadata"], refined_zones, profiles, equivalent_loads, qaqc, allow_mock_source)
    paths = export_stage2g_outputs(output_dir, refined_zones, profiles, load_targets, equivalent_loads, review_summary, qaqc, metadata)
    return paths, qaqc, metadata


def read_stage2g_sources(output_dir: Path) -> dict[str, Any]:
    required_xlsx = {
        "stage2f_final_tendon_zones": output_dir / "stage2f_final_tendon_zones.xlsx",
        "stage2f_filtered_spans": output_dir / "stage2f_filtered_spans.xlsx",
        "stage2e_auto_support_lines": output_dir / "stage2e_auto_support_lines.xlsx",
        "stage2e_auto_spans": output_dir / "stage2e_auto_spans.xlsx",
        "stage2e_auto_tendon_zones": output_dir / "stage2e_auto_tendon_zones.xlsx",
        "stage2e_auto_tendon_profiles": output_dir / "stage2e_auto_tendon_profiles.xlsx",
        "stage2e_auto_load_targets": output_dir / "stage2e_auto_load_targets.xlsx",
        "stage2e_auto_equivalent_loads": output_dir / "stage2e_auto_equivalent_loads.xlsx",
    }
    source: dict[str, Any] = {}
    for key, path in required_xlsx.items():
        source[key] = _read_first_sheet(path)
    metadata_path = output_dir / "stage2f_metadata.json"
    if not metadata_path.exists():
        raise FileNotFoundError(f"Required Stage 2F metadata file not found: {metadata_path}")
    source["stage2f_metadata"] = json.loads(metadata_path.read_text(encoding="utf-8"))
    return source


def build_metadata(
    input_workbook: Path,
    stage2f_metadata: dict[str, Any],
    refined_zones: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    equivalent_loads: list[dict[str, Any]],
    qaqc: list[dict[str, Any]],
    allow_mock_source: bool = False,
) -> dict[str, Any]:
    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    return {
        "stage_id": "Stage 2G",
        "stage_note": STAGE2G_LONG_NOTE,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_workbook": str(input_workbook),
        "source_stage2f_metadata": stage2f_metadata,
        "allow_mock_source": allow_mock_source,
        "refined_zone_count": len(refined_zones),
        "refined_profile_count": len(profiles),
        "equivalent_load_row_count": len(equivalent_loads),
        "qaqc_status_counts": {
            "PASS": sum(1 for row in qaqc if row["Status"] == "PASS"),
            "WARN": sum(1 for row in qaqc if row["Status"] == "WARN"),
            "FAIL": fail_count,
            "Pending": sum(1 for row in qaqc if row["Status"] == "Pending"),
        },
        "safe_oapi_used": False,
        "safe_fdb_modified": False,
        "pt_eq_stage2_applied": False,
        "pt_design_acceptance_performed": False,
        "ready_for_engineer_review": fail_count == 0,
        "ready_for_safe_write": False,
    }


def _read_first_sheet(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Required Stage 2G source file not found: {path}")
    frame = pd.read_excel(path, sheet_name=0)
    return frame.where(pd.notna(frame), None).to_dict(orient="records")


if __name__ == "__main__":
    raise SystemExit(main())

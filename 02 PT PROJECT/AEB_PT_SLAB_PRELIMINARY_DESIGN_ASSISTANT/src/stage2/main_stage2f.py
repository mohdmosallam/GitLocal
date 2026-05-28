"""Stage 2F slab-area midpoint filter command.

Stage 2F reads SAFE geometry in read-only mode, classifies Stage 2E
span midpoints against SAFE area polygons, and filters out opening or
outside-slab candidates. It does not write to SAFE.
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

from stage2.stage2d_safe_readonly_reader import Stage2DSafeReadResult, read_safe_model_readonly
from stage2.stage2f_area_polygon_reader import STAGE2F_NOTE, build_area_polygon_payload
from stage2.stage2f_exporter import export_stage2f_outputs
from stage2.stage2f_midpoint_classifier import (
    CLASS_INSIDE_CORE_EXCLUDED,
    CLASS_INSIDE_OPENING,
    CLASS_OUTSIDE_SLAB,
    KNOWN_INSIDE_CORE_LABELS,
    classify_stage2e_spans,
)
from stage2.stage2f_span_filter import (
    apply_exclusion_rules,
    build_filtered_span_rows,
    build_final_tendon_zones,
    filter_classified_spans,
    load_stage2f_exclusion_rules,
    load_stage2e_spans,
    load_stage2e_zones,
)
from stage2.stage2f_validator import build_stage2f_qaqc


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx"
DEFAULT_OUTPUT = PROJECT_ROOT / "output"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2F SAFE slab-area midpoint filter.")
    parser.add_argument("--input", default=str(DEFAULT_INPUT), help="Path to PT input workbook.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT), help="Output folder.")
    parser.add_argument("--stage2e-output-dir", default=str(DEFAULT_OUTPUT), help="Folder containing Stage 2E output files.")
    parser.add_argument("--dry-run", action="store_true", help="Read SAFE only and generate Stage 2F outputs.")
    parser.add_argument("--no-safe-write", action="store_true", help="Enforce no SAFE write. Always true in Stage 2F.")
    args = parser.parse_args(argv)

    try:
        safe_read = read_safe_model_readonly()
    except Exception as exc:
        print(STAGE2F_NOTE)
        print("Could not perform live SAFE read-only run on this machine.")
        print(f"Reason: {exc}")
        print("Stage 2F live SAFE read-only run must be performed on the corporate SAFE machine.")
        return 2

    paths, qaqc, metadata = run_stage2f_pipeline(
        safe_read=safe_read,
        input_workbook=Path(args.input),
        output_dir=Path(args.output_dir),
        stage2e_output_dir=Path(args.stage2e_output_dir),
    )
    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    warn_count = sum(1 for row in qaqc if row["Status"] == "WARN")
    print(STAGE2F_NOTE)
    print(f"SAFE OAPI mode: {safe_read.safe_oapi_mode}")
    print(f"Stage 2F outputs written to: {Path(args.output_dir).resolve()}")
    print(f"Retained spans: {metadata['retained_span_count']}")
    print(f"Excluded core/inside-opening spans: {metadata['excluded_inside_opening_count']}")
    print(f"QA/QC status: {fail_count} FAIL, {warn_count} WARN")
    for label, path in paths.items():
        print(f"{label}: {path}")
    return 1 if fail_count else 0


def run_stage2f_pipeline(
    safe_read: Stage2DSafeReadResult,
    input_workbook: Path,
    output_dir: Path,
    stage2e_output_dir: Path | None = None,
    area_payload: dict[str, list[dict[str, Any]]] | None = None,
) -> tuple[dict[str, Path], list[dict[str, Any]], dict[str, Any]]:
    stage2e_output_dir = stage2e_output_dir or output_dir
    area_payload = area_payload or build_area_polygon_payload(safe_read.geometry)
    exclusion_rules = load_stage2f_exclusion_rules(input_workbook)
    stage2e_spans = load_stage2e_spans(stage2e_output_dir)
    stage2e_zones = load_stage2e_zones(stage2e_output_dir)
    classified_rows = classify_stage2e_spans(
        stage2e_spans,
        stage2e_zones,
        area_payload.get("slab_polygons", []),
        area_payload.get("opening_polygons", []),
    )
    classified_rows, applied_exclusion_rules = apply_exclusion_rules(classified_rows, exclusion_rules)
    filtered = filter_classified_spans(classified_rows)
    retained_spans = filtered["retained"]
    excluded_inside_opening = filtered["excluded_inside_opening"]
    excluded_core = filtered["excluded_core"]
    excluded_core_or_opening = excluded_inside_opening + excluded_core
    excluded_outside_slab = filtered["excluded_outside_slab"]
    final_zones = build_final_tendon_zones(retained_spans, stage2e_zones)
    filtered_rows = build_filtered_span_rows(classified_rows)

    qaqc = build_stage2f_qaqc(
        safe_read,
        area_payload,
        stage2e_spans,
        classified_rows,
        retained_spans,
        excluded_inside_opening,
        excluded_core,
        excluded_outside_slab,
        final_zones,
        exclusion_rules=exclusion_rules,
        applied_exclusion_rules=applied_exclusion_rules,
    )
    metadata = build_metadata(
        safe_read,
        input_workbook,
        stage2e_spans,
        retained_spans,
        excluded_core_or_opening,
        excluded_core,
        excluded_outside_slab,
        final_zones,
        classified_rows,
        applied_exclusion_rules,
        qaqc,
    )
    paths = export_stage2f_outputs(
        output_dir,
        area_payload.get("rows", []),
        classified_rows,
        filtered_rows,
        excluded_core_or_opening,
        applied_exclusion_rules,
        final_zones,
        qaqc,
        metadata,
    )

    qaqc = build_stage2f_qaqc(
        safe_read,
        area_payload,
        stage2e_spans,
        classified_rows,
        retained_spans,
        excluded_inside_opening,
        excluded_core,
        excluded_outside_slab,
        final_zones,
        exclusion_rules=exclusion_rules,
        applied_exclusion_rules=applied_exclusion_rules,
        outputs=paths,
    )
    metadata = build_metadata(
        safe_read,
        input_workbook,
        stage2e_spans,
        retained_spans,
        excluded_core_or_opening,
        excluded_core,
        excluded_outside_slab,
        final_zones,
        classified_rows,
        applied_exclusion_rules,
        qaqc,
    )
    paths = export_stage2f_outputs(
        output_dir,
        area_payload.get("rows", []),
        classified_rows,
        filtered_rows,
        excluded_core_or_opening,
        applied_exclusion_rules,
        final_zones,
        qaqc,
        metadata,
    )
    return paths, qaqc, metadata


def build_metadata(
    safe_read: Stage2DSafeReadResult,
    input_workbook: Path,
    stage2e_spans: list[dict[str, Any]],
    retained_spans: list[dict[str, Any]],
    excluded_inside_opening_or_core: list[dict[str, Any]],
    excluded_core: list[dict[str, Any]],
    excluded_outside_slab: list[dict[str, Any]],
    final_zones: list[dict[str, Any]],
    classified_rows: list[dict[str, Any]],
    applied_exclusion_rules: list[dict[str, Any]],
    qaqc: list[dict[str, Any]],
) -> dict[str, Any]:
    fail_count = sum(1 for row in qaqc if row["Status"] == "FAIL")
    known_excluded = [
        row
        for row in classified_rows
        if row.get("Known_Inside_Core_Label")
        and row.get("Classification") in {CLASS_INSIDE_OPENING, CLASS_OUTSIDE_SLAB, CLASS_INSIDE_CORE_EXCLUDED}
    ]
    return {
        "stage_id": "Stage 2F",
        "stage_note": STAGE2F_NOTE,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_workbook": str(input_workbook),
        "safe_model_filename": safe_read.safe_model_filename,
        "safe_oapi_used": safe_read.safe_oapi_used,
        "safe_oapi_mode": "READ_ONLY" if safe_read.safe_oapi_used else safe_read.safe_oapi_mode,
        "safe_fdb_modified": False,
        "pt_eq_stage2_applied": False,
        "pt_design_acceptance_performed": False,
        "stage2e_span_count": len(stage2e_spans),
        "retained_span_count": len(retained_spans),
        "excluded_inside_opening_count": len(excluded_inside_opening_or_core),
        "excluded_core_span_count": len(excluded_core),
        "excluded_outside_slab_count": len(excluded_outside_slab),
        "final_tendon_zone_count": len(final_zones),
        "exclusion_rule_applied_count": len(applied_exclusion_rules),
        "known_inside_core_excluded_count": len({row.get("Known_Inside_Core_Label") for row in known_excluded}),
        "known_inside_core_expected_count": len(KNOWN_INSIDE_CORE_LABELS),
        "qaqc_status_counts": {
            "PASS": sum(1 for row in qaqc if row["Status"] == "PASS"),
            "WARN": sum(1 for row in qaqc if row["Status"] == "WARN"),
            "FAIL": fail_count,
            "Pending": sum(1 for row in qaqc if row["Status"] == "Pending"),
        },
        "ready_for_engineer_review": fail_count == 0,
        "ready_for_safe_write": False,
    }


if __name__ == "__main__":
    raise SystemExit(main())

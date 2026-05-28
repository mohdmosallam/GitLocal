"""Stage 1 SAFE OAPI proof-of-concept entry point.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path
from typing import Any

from exporters.excel_exporter import (
    STAGE1_NOTE,
    export_model_summary,
    export_qaqc_log,
    export_test_results,
)
from exporters.json_exporter import export_json
from input_reader.pt_input_reader import read_pt_input_workbook
from safe_oapi.safe_analysis_runner import run_safe_analysis
from safe_oapi.safe_connector import SafeConnectionError, attach_to_running_safe
from safe_oapi.safe_load_writer import TEST_LOAD_PATTERN, create_or_replace_stage1_test_load
from safe_oapi.safe_model_reader import read_safe_model
from safe_oapi.safe_result_extractor import extract_basic_results
from validation.stage1_validator import (
    add_check,
    ensure_all_catalog_checks,
    new_qaqc_log,
    validate_analysis,
    validate_exports,
    validate_input_workbook,
    validate_load_write,
    validate_results,
    validate_safe_model_summary,
    validate_workbook_model_compatibility,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "input" / "PT_INPUT_STAGE1_CCL_UPDATED.xlsx"
DEFAULT_OUTPUT = PROJECT_ROOT / "output"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 1 SAFE OAPI proof-of-concept.")
    parser.add_argument("--input-workbook", default=str(DEFAULT_INPUT))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument(
        "--confirm-saved-copy",
        action="store_true",
        help="Required before modifying the SAFE model with PT_EQ_STAGE1_TEST.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Read SAFE and workbook data only; do not create loads or run analysis.",
    )
    args = parser.parse_args(argv)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    qaqc = new_qaqc_log()
    model_summary: dict[str, Any] = {
        "stage_note": STAGE1_NOTE,
        "run_mode": "LIVE_SAFE_OAPI_NOT_CONNECTED",
        "model": {},
        "counts": {},
    }
    load_summary: dict[str, Any] = {}
    analysis_summary: dict[str, Any] = {}
    results: dict[str, Any] = {
        "stage_note": STAGE1_NOTE,
        "run_mode": "LIVE_SAFE_OAPI_NOT_CONNECTED",
        "joint_displacements": [],
        "support_reactions": [],
        "slab_forces": [],
        "warnings": [],
    }
    exit_code = 0

    input_data = read_pt_input_workbook(args.input_workbook)
    validate_input_workbook(input_data, qaqc)

    if not args.dry_run and not args.confirm_saved_copy:
        add_check(
            qaqc,
            "S1-20",
            "FAIL",
            "Run stopped before model modification. Save a copy of the SAFE model, then rerun with --confirm-saved-copy.",
        )
        _export_outputs(output_dir, model_summary, input_data, load_summary, analysis_summary, results, qaqc)
        print("Safety stop: save a copy of the SAFE model, then rerun with --confirm-saved-copy.")
        print(STAGE1_NOTE)
        return 2

    try:
        connection = attach_to_running_safe()
        model_summary = read_safe_model(connection.sap_model)
        model_summary["run_mode"] = "LIVE_SAFE_OAPI_DRY_RUN" if args.dry_run else "LIVE_SAFE_OAPI"
        results["run_mode"] = model_summary["run_mode"]
        validate_safe_model_summary(model_summary, qaqc, connection_ok=True)
        validate_workbook_model_compatibility(input_data, model_summary, qaqc)

        if args.dry_run:
            add_check(qaqc, "S1-20", "PASS", "Dry run only. No SAFE model data was modified.")
        else:
            stage1_inputs = input_data.get("stage1_inputs", {})
            pattern_name = stage1_inputs.get("test_load_pattern_name") or TEST_LOAD_PATTERN
            dummy_load = float(stage1_inputs.get("dummy_uniform_load_kn_m2_upward") or 0.1)
            area_names = [row.get("name") for row in model_summary.get("slab_area_objects", []) if row.get("name")]
            load_summary = create_or_replace_stage1_test_load(
                connection.sap_model,
                area_names=area_names,
                pattern_name=pattern_name,
                dummy_upward_kn_m2=dummy_load,
            )
            validate_load_write(load_summary, qaqc)
            analysis_summary = run_safe_analysis(connection.sap_model, stage1_case_name=pattern_name)
            validate_analysis(analysis_summary, qaqc)
            results = extract_basic_results(connection.sap_model, preferred_case=pattern_name)
            results["run_mode"] = "LIVE_SAFE_OAPI"
            validate_results(results, qaqc)
    except SafeConnectionError as exc:
        exit_code = 1
        validate_safe_model_summary(model_summary, qaqc, connection_ok=False)
        add_check(qaqc, "S1-01", "FAIL", str(exc))
    except Exception as exc:
        exit_code = 1
        add_check(qaqc, "S1-RUNTIME", "FAIL", f"{exc}\n{traceback.format_exc()}", severity="FAIL")

    output_paths = _export_outputs(output_dir, model_summary, input_data, load_summary, analysis_summary, results, qaqc)
    validate_exports(qaqc, output_paths["excel"], output_paths["json"])
    ensure_all_catalog_checks(qaqc)
    export_qaqc_log(qaqc, output_dir / "stage1_qaqc_log.xlsx")

    print(STAGE1_NOTE)
    print(f"Outputs written to: {output_dir}")
    return exit_code


def _export_outputs(
    output_dir: Path,
    model_summary: dict[str, Any],
    input_data: dict[str, Any],
    load_summary: dict[str, Any],
    analysis_summary: dict[str, Any],
    results: dict[str, Any],
    qaqc: list[dict[str, Any]],
) -> dict[str, list[Path]]:
    model_xlsx = export_model_summary(model_summary, output_dir / "safe_model_summary.xlsx")
    json_path = export_json(
        {
            "stage_note": STAGE1_NOTE,
            "safe_model_summary": model_summary,
            "pt_input_workbook": input_data,
            "stage1_test_load": load_summary,
            "analysis": analysis_summary,
            "results_summary": {
                "selected_case": results.get("selected_case"),
                "selected_output_type": results.get("selected_output_type"),
                "joint_displacement_rows": len(results.get("joint_displacements", [])),
                "support_reaction_rows": len(results.get("support_reactions", [])),
                "slab_force_rows": len(results.get("slab_forces", [])),
                "api_calls": results.get("api_calls", []),
                "warnings": results.get("warnings", []),
            },
            "qaqc_log": qaqc,
        },
        output_dir / "safe_model_summary.json",
    )
    results_xlsx = export_test_results(results, output_dir / "stage1_test_results.xlsx")
    qaqc_xlsx = export_qaqc_log(qaqc, output_dir / "stage1_qaqc_log.xlsx")
    return {"excel": [model_xlsx, results_xlsx, qaqc_xlsx], "json": [json_path]}


if __name__ == "__main__":
    sys.exit(main())

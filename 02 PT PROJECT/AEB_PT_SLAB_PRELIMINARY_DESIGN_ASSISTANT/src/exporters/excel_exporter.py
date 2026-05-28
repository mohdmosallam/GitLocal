"""Excel output writers for Stage 1.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Font, PatternFill


STAGE1_NOTE = "Stage 1 proof-of-concept only. No PT design has been performed."


def export_model_summary(model_summary: dict[str, Any], output_path: str | Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    counts = model_summary.get("counts", {})
    model = model_summary.get("model", {})
    sheets = {
        "Overview": [
            {"Item": "Stage note", "Value": STAGE1_NOTE},
            {"Item": "Run mode", "Value": model_summary.get("run_mode", "LIVE_SAFE_OAPI")},
            {"Item": "Model filename", "Value": model.get("filename")},
            {"Item": "Model name", "Value": model.get("name")},
            {"Item": "Present units", "Value": _cell(model.get("present_units"))},
            {"Item": "Database units", "Value": _cell(model.get("database_units"))},
            *({"Item": key, "Value": value} for key, value in counts.items()),
        ],
        "Materials": model_summary.get("materials", []),
        "Area Objects": model_summary.get("slab_area_objects", []),
        "Point Objects": model_summary.get("point_objects", []),
        "Line Objects": model_summary.get("line_objects", []),
        "Slab Properties": model_summary.get("slab_properties", []),
        "Load Patterns": model_summary.get("load_patterns", []),
        "Load Cases": model_summary.get("load_cases", []),
        "Load Combinations": model_summary.get("load_combinations", []),
        "Area Loads": model_summary.get("area_loads", []),
        "Point Loads": model_summary.get("point_loads", []),
        "Support Points": model_summary.get("support_points", []),
        "Warnings": [{"Warning": warning} for warning in model_summary.get("warnings", [])],
    }
    _write_sheets(sheets, output_path)
    return output_path


def export_qaqc_log(entries: list[dict[str, Any]], output_path: str | Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    _write_sheets(
        {
            "QAQC Log": entries,
            "Stage Note": [{"Message": STAGE1_NOTE}],
        },
        output_path,
    )
    return output_path


def export_test_results(results: dict[str, Any], output_path: str | Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    overview = [
        {"Item": "Stage note", "Value": STAGE1_NOTE},
        {"Item": "Run mode", "Value": results.get("run_mode", "LIVE_SAFE_OAPI")},
        {"Item": "Selected result case", "Value": results.get("selected_case")},
        {"Item": "Joint displacement rows", "Value": len(results.get("joint_displacements", []))},
        {"Item": "Support reaction rows", "Value": len(results.get("support_reactions", []))},
        {"Item": "Slab force rows", "Value": len(results.get("slab_forces", []))},
    ]
    sheets = {
        "Overview": overview,
        "Joint Displacements": results.get("joint_displacements", []),
        "Support Reactions": results.get("support_reactions", []),
        "Slab Forces": results.get("slab_forces", []),
        "Result API Calls": results.get("api_calls", []),
        "Warnings": [{"Warning": warning} for warning in results.get("warnings", [])],
    }
    _write_sheets(sheets, output_path)
    return output_path


def _write_sheets(sheets: dict[str, list[dict[str, Any]]], output_path: Path) -> None:
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for sheet_name, rows in sheets.items():
            safe_sheet = _safe_sheet_name(sheet_name)
            normalized_rows = [_flatten(row) for row in rows] or [{"Status": "No data extracted"}]
            df = pd.DataFrame(normalized_rows)
            df.to_excel(writer, sheet_name=safe_sheet, index=False)
        workbook = writer.book
        for ws in workbook.worksheets:
            ws.freeze_panes = "A2"
            if ws.max_row and ws.max_column:
                ws.auto_filter.ref = ws.dimensions
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1F4E78")
            for column_cells in ws.columns:
                values = [str(cell.value) if cell.value is not None else "" for cell in column_cells]
                max_len = min(max((len(value) for value in values), default=10), 80)
                ws.column_dimensions[column_cells[0].column_letter].width = max(12, max_len + 2)


def _flatten(record: dict[str, Any]) -> dict[str, Any]:
    return {key: _cell(value) for key, value in record.items()}


def _cell(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return json.dumps(value, ensure_ascii=True)


def _safe_sheet_name(name: str) -> str:
    invalid = set("[]:*?/\\")
    cleaned = "".join("_" if char in invalid else char for char in name)
    return cleaned[:31]

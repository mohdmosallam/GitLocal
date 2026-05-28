"""Export Stage 2F midpoint-filter outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Font, PatternFill

from stage2.stage2f_area_polygon_reader import STAGE2F_NOTE


def export_stage2f_outputs(
    output_dir: str | Path,
    area_polygon_rows: list[dict[str, Any]],
    classifications: list[dict[str, Any]],
    filtered_rows: list[dict[str, Any]],
    excluded_inside_opening: list[dict[str, Any]],
    exclusion_rules_applied: list[dict[str, Any]],
    final_zones: list[dict[str, Any]],
    qaqc_log: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> dict[str, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = {
        "area_polygons": output / "stage2f_area_polygons.xlsx",
        "span_midpoint_classification": output / "stage2f_span_midpoint_classification.xlsx",
        "filtered_spans": output / "stage2f_filtered_spans.xlsx",
        "excluded_inside_opening_spans": output / "stage2f_excluded_inside_opening_spans.xlsx",
        "exclusion_rules_applied": output / "stage2f_exclusion_rules_applied.xlsx",
        "final_tendon_zones": output / "stage2f_final_tendon_zones.xlsx",
        "qaqc_log": output / "stage2f_qaqc_log.xlsx",
        "metadata": output / "stage2f_metadata.json",
    }
    _write_xlsx(paths["area_polygons"], {"Area Polygons": area_polygon_rows, "Stage Note": [{"Message": STAGE2F_NOTE}]})
    _write_xlsx(
        paths["span_midpoint_classification"],
        {"Midpoint Classification": classifications, "Stage Note": [{"Message": STAGE2F_NOTE}]},
    )
    _write_xlsx(paths["filtered_spans"], {"Filtered Spans": filtered_rows, "Stage Note": [{"Message": STAGE2F_NOTE}]})
    _write_xlsx(
        paths["excluded_inside_opening_spans"],
        {"Excluded Inside Opening": excluded_inside_opening, "Stage Note": [{"Message": STAGE2F_NOTE}]},
    )
    _write_xlsx(
        paths["exclusion_rules_applied"],
        {"Exclusion Rules Applied": exclusion_rules_applied, "Stage Note": [{"Message": STAGE2F_NOTE}]},
    )
    _write_xlsx(paths["final_tendon_zones"], {"Final Tendon Zones": final_zones, "Stage Note": [{"Message": STAGE2F_NOTE}]})
    _write_xlsx(paths["qaqc_log"], {"QAQC Log": qaqc_log, "Stage Note": [{"Message": STAGE2F_NOTE}]})
    paths["metadata"].write_text(json.dumps(_json_safe(metadata), indent=2, ensure_ascii=False), encoding="utf-8")
    return paths


def _write_xlsx(path: Path, sheets: dict[str, list[dict[str, Any]]]) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, rows in sheets.items():
            data = rows or [{"Stage_Note": STAGE2F_NOTE, "Status": "No rows generated"}]
            pd.DataFrame([_flatten(row) for row in data]).to_excel(writer, sheet_name=sheet_name[:31], index=False)
        wb = writer.book
        for ws in wb.worksheets:
            ws.freeze_panes = "A2"
            if ws.max_row and ws.max_column:
                ws.auto_filter.ref = ws.dimensions
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="1F4E78")
            for col in ws.columns:
                values = [str(cell.value) if cell.value is not None else "" for cell in col]
                ws.column_dimensions[col[0].column_letter].width = min(max(max(map(len, values), default=10) + 2, 12), 80)


def _flatten(row: dict[str, Any]) -> dict[str, Any]:
    return {key: _json_safe(value) for key, value in row.items()}


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    return str(value)

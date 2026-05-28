"""Export Stage 2E automatic zoning proposal outputs.

Same file layout as Stage 2D but written under stage2e_ filenames and
with the Stage 2E note. Support lines worksheet keeps the new
Merged_From column for traceability.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Font, PatternFill

from stage2.stage2e_support_line_detector import STAGE2E_NOTE


def export_stage2e_outputs(
    output_dir: str | Path,
    support_lines: list[dict[str, Any]],
    spans: list[dict[str, Any]],
    zones: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    load_targets: list[dict[str, Any]],
    equivalent_loads: list[dict[str, Any]],
    engineering_sanity: list[dict[str, Any]],
    qaqc_log: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> dict[str, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = {
        "support_lines": output / "stage2e_auto_support_lines.xlsx",
        "spans": output / "stage2e_auto_spans.xlsx",
        "tendon_zones": output / "stage2e_auto_tendon_zones.xlsx",
        "tendon_profiles": output / "stage2e_auto_tendon_profiles.xlsx",
        "load_targets": output / "stage2e_auto_load_targets.xlsx",
        "equivalent_loads": output / "stage2e_auto_equivalent_loads.xlsx",
        "engineering_sanity": output / "stage2e_engineering_sanity_check.xlsx",
        "qaqc_log": output / "stage2e_qaqc_log.xlsx",
        "metadata": output / "stage2e_metadata.json",
    }
    _write_xlsx(paths["support_lines"], {"Auto Support Lines": support_lines, "Stage Note": [{"Message": STAGE2E_NOTE}]})
    _write_xlsx(paths["spans"], {"Auto Spans": spans, "Stage Note": [{"Message": STAGE2E_NOTE}]})
    _write_xlsx(paths["tendon_zones"], {"Auto Tendon Zones": _public_zone_rows(zones), "Stage Note": [{"Message": STAGE2E_NOTE}]})
    _write_xlsx(paths["tendon_profiles"], {"Auto Profiles": profiles, "Stage Note": [{"Message": STAGE2E_NOTE}]})
    _write_xlsx(paths["load_targets"], {"Auto Load Targets": load_targets, "Stage Note": [{"Message": STAGE2E_NOTE}]})
    _write_xlsx(paths["equivalent_loads"], {"Auto Equivalent Loads": equivalent_loads, "Stage Note": [{"Message": STAGE2E_NOTE}]})
    _write_xlsx(paths["engineering_sanity"], {"Engineering Sanity": engineering_sanity, "Stage Note": [{"Message": STAGE2E_NOTE}]})
    _write_xlsx(paths["qaqc_log"], {"QAQC Log": qaqc_log, "Stage Note": [{"Message": STAGE2E_NOTE}]})
    paths["metadata"].write_text(json.dumps(_json_safe(metadata), indent=2, ensure_ascii=False), encoding="utf-8")
    return paths


def _write_xlsx(path: Path, sheets: dict[str, list[dict[str, Any]]]) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, rows in sheets.items():
            data = rows or [{"Stage_Note": STAGE2E_NOTE, "Status": "No rows generated"}]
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


def _public_zone_rows(zones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    hidden = {"Source_Span_ID", "Confidence_Notes"}
    return [{key: value for key, value in zone.items() if key not in hidden} for zone in zones]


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

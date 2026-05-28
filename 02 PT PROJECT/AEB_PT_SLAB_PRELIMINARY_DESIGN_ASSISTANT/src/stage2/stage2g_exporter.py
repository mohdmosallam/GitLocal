"""Export Stage 2G review package outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl.styles import Font, PatternFill

from stage2.stage2g_zone_refiner import STAGE2G_NOTE


def export_stage2g_outputs(
    output_dir: str | Path,
    zones: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    load_targets: list[dict[str, Any]],
    equivalent_loads: list[dict[str, Any]],
    review_summary: list[dict[str, Any]],
    qaqc_log: list[dict[str, Any]],
    metadata: dict[str, Any],
) -> dict[str, Path]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = {
        "refined_tendon_zones": output / "stage2g_refined_tendon_zones.xlsx",
        "refined_tendon_profiles": output / "stage2g_refined_tendon_profiles.xlsx",
        "load_targets": output / "stage2g_load_targets.xlsx",
        "equivalent_loads": output / "stage2g_equivalent_loads.xlsx",
        "engineer_review": output / "stage2g_engineer_review.xlsx",
        "qaqc_log": output / "stage2g_qaqc_log.xlsx",
        "metadata": output / "stage2g_metadata.json",
    }
    _write_xlsx(paths["refined_tendon_zones"], {"Refined Zones": zones, "Stage Note": [{"Message": STAGE2G_NOTE}]})
    _write_xlsx(paths["refined_tendon_profiles"], {"Refined Profiles": profiles, "Stage Note": [{"Message": STAGE2G_NOTE}]})
    _write_xlsx(paths["load_targets"], {"Load Targets": load_targets, "Stage Note": [{"Message": STAGE2G_NOTE}]})
    _write_xlsx(paths["equivalent_loads"], {"Equivalent Loads": equivalent_loads, "Stage Note": [{"Message": STAGE2G_NOTE}]})
    _write_xlsx(
        paths["engineer_review"],
        {
            "Balance Summary": review_summary,
            "Refined Zones": zones,
            "Refined Profiles": profiles,
            "Load Targets": load_targets,
            "Equivalent Loads": equivalent_loads,
            "QAQC Log": qaqc_log,
            "Stage Note": [{"Message": STAGE2G_NOTE}],
        },
    )
    _write_xlsx(paths["qaqc_log"], {"QAQC Log": qaqc_log, "Stage Note": [{"Message": STAGE2G_NOTE}]})
    paths["metadata"].write_text(json.dumps(_json_safe(metadata), indent=2, ensure_ascii=False), encoding="utf-8")
    return paths


def _write_xlsx(path: Path, sheets: dict[str, list[dict[str, Any]]]) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, rows in sheets.items():
            data = rows or [{"Stage_Note": STAGE2G_NOTE, "Status": "No rows generated"}]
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

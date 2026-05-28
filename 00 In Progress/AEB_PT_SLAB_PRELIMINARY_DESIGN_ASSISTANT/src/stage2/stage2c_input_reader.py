"""Read Stage 2C real tendon zoning preparation inputs.

Stage 2C real tendon zoning input preparation only. No SAFE write and no PT
design acceptance has been performed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


STAGE2C_NOTE = (
    "Stage 2C real tendon zoning input preparation only. "
    "No SAFE write and no PT design acceptance has been performed."
)

REQUIRED_SHEETS = [
    "PROJECT_INFO",
    "MATERIALS",
    "STRAND_PROPERTIES",
    "PT_CRITERIA",
    "ANCHOR_SYSTEMS",
    "DUCT_SYSTEMS",
    "REAL_TENDON_ZONES",
    "REAL_TENDON_PROFILES",
    "REAL_ZONE_LOAD_TARGETS",
    "STAGE2C_QAQC_CHECKS",
]

REQUIRED_COLUMNS = {
    "REAL_TENDON_ZONES": [
        "Zone_ID",
        "Floor_ID",
        "Zone_Name",
        "Direction",
        "Zone_Type",
        "Tendon_System",
        "Duct_Type",
        "Strands_Per_Duct",
        "Band_Count",
        "Ducts_Per_Band",
        "Strands_Total",
        "Zone_Width_m",
        "Tributary_Width_m",
        "Start_X_m",
        "Start_Y_m",
        "End_X_m",
        "End_Y_m",
        "Span_Count",
        "Sustained_Load_kPa",
        "Balance_Target_Selected_Percent",
        "Engineer_Confirmed",
        "Source",
        "Notes",
    ],
    "REAL_TENDON_PROFILES": [
        "Profile_ID",
        "Zone_ID",
        "Span_ID",
        "Span_Length_L_m",
        "High_Point_Left_e_mm",
        "Low_Point_Mid_e_mm",
        "High_Point_Right_e_mm",
        "Drape_a_mm",
        "End_Eccentricity_e_end_mm",
        "Inflection_Ratio_Left",
        "Inflection_Ratio_Right",
        "Minimum_Radius_m",
        "Cover_Top_mm",
        "Cover_Bottom_mm",
        "Profile_Source",
        "Engineer_Confirmed",
        "Notes",
    ],
    "REAL_ZONE_LOAD_TARGETS": [
        "Zone_ID",
        "Self_Weight_kPa",
        "SDL_kPa",
        "Sustained_Load_kPa",
        "Balance_Target_Min_Percent",
        "Balance_Target_Max_Percent",
        "Balance_Target_Selected_Percent",
        "Target_Balance_Load_kPa",
        "Engineer_Confirmed",
        "Source",
        "Notes",
    ],
}


@dataclass
class Stage2CInputData:
    workbook_path: Path
    sheet_names: list[str] = field(default_factory=list)
    tables: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    missing_sheets: list[str] = field(default_factory=list)
    missing_columns: dict[str, list[str]] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    @property
    def readable(self) -> bool:
        return self.workbook_path.exists() and not self.missing_sheets


def read_stage2c_workbook(path: str | Path) -> Stage2CInputData:
    workbook_path = Path(path)
    data = Stage2CInputData(workbook_path=workbook_path)
    if not workbook_path.exists():
        data.warnings.append(f"Workbook not found: {workbook_path}")
        data.missing_sheets = list(REQUIRED_SHEETS)
        return data

    wb = load_workbook(workbook_path, data_only=True, read_only=False)
    data.sheet_names = list(wb.sheetnames)
    data.missing_sheets = [sheet for sheet in REQUIRED_SHEETS if sheet not in data.sheet_names]
    for sheet in data.sheet_names:
        data.tables[sheet] = _sheet_to_records(wb[sheet])

    for sheet, columns in REQUIRED_COLUMNS.items():
        if sheet not in data.sheet_names:
            data.missing_columns[sheet] = list(columns)
            continue
        headers = _headers_from_sheet(wb[sheet])
        missing = [column for column in columns if column not in headers]
        if missing:
            data.missing_columns[sheet] = missing
    return data


def table(input_data: Stage2CInputData, sheet_name: str) -> list[dict[str, Any]]:
    return input_data.tables.get(sheet_name, [])


def _sheet_to_records(ws: Any) -> list[dict[str, Any]]:
    rows = list(ws.iter_rows(values_only=True))
    rows = [row for row in rows if any(cell is not None for cell in row)]
    if not rows:
        return []
    headers = [_clean_header(value, idx) for idx, value in enumerate(rows[0])]
    records: list[dict[str, Any]] = []
    for row in rows[1:]:
        record = {}
        for idx, header in enumerate(headers):
            value = row[idx] if idx < len(row) else None
            record[header] = _json_value(value)
        if any(value is not None and value != "" for value in record.values()):
            records.append(record)
    return records


def _headers_from_sheet(ws: Any) -> list[str]:
    return [_clean_header(cell.value, idx) for idx, cell in enumerate(ws[1])]


def _clean_header(value: Any, idx: int) -> str:
    if value is None or str(value).strip() == "":
        return f"Column_{idx + 1}"
    return str(value).strip()


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)

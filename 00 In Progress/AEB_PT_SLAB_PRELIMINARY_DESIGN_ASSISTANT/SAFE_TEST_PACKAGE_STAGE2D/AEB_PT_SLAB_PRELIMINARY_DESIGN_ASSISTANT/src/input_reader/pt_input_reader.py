"""Read the Stage 1 PT input workbook.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import load_workbook


REQUIRED_SHEETS = [
    "README",
    "PROJECT_INFO",
    "SAFE_MODEL_FILES",
    "UNITS",
    "MATERIALS",
    "STRAND_PROPERTIES",
    "DUCT_SYSTEMS",
    "ANCHOR_SYSTEMS",
    "PT_CRITERIA",
    "COVER_TOLERANCES",
    "LOAD_PATTERNS_SAMPLE",
    "LOAD_COMBINATIONS_SAMPLE",
    "LOAD_BALANCING_TARGETS",
    "TENDON_ZONES_SAMPLE",
    "OUTPUT_SETTINGS",
    "STAGE1_QAQC_CHECKS",
    "SOURCE_MAP",
    "CODEX_PROMPT_STAGE1",
    "LISTS",
]


def read_pt_input_workbook(path: str | Path) -> dict[str, Any]:
    """Read workbook sheets and parse the key Stage 1 fields."""

    workbook_path = Path(path)
    data: dict[str, Any] = {
        "path": str(workbook_path),
        "exists": workbook_path.exists(),
        "sheet_names": [],
        "missing_required_sheets": list(REQUIRED_SHEETS),
        "tables": {},
        "stage1_inputs": {},
        "source_values": {},
    }
    if not workbook_path.exists():
        return data

    wb = load_workbook(workbook_path, data_only=True, read_only=False)
    data["sheet_names"] = list(wb.sheetnames)
    data["missing_required_sheets"] = [
        sheet for sheet in REQUIRED_SHEETS if sheet not in data["sheet_names"]
    ]
    for sheet in wb.sheetnames:
        data["tables"][sheet] = _sheet_to_records(wb[sheet])

    data["stage1_inputs"] = _parse_stage1_inputs(data["tables"])
    data["source_values"] = _parse_source_values(data["tables"])
    return data


def _sheet_to_records(ws: Any) -> list[dict[str, Any]]:
    rows = list(ws.iter_rows(values_only=True))
    rows = [row for row in rows if any(cell is not None for cell in row)]
    if not rows:
        return []
    headers = [_clean_header(cell, idx) for idx, cell in enumerate(rows[0])]
    records: list[dict[str, Any]] = []
    for row in rows[1:]:
        record = {}
        for idx, header in enumerate(headers):
            value = row[idx] if idx < len(row) else None
            record[header] = _json_value(value)
        if any(value is not None and value != "" for value in record.values()):
            records.append(record)
    return records


def _parse_stage1_inputs(tables: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    load_targets = tables.get("LOAD_BALANCING_TARGETS", [])
    return {
        "test_load_pattern_name": _lookup(
            load_targets,
            "Parameter",
            "PT_EQ test load pattern name",
            "Default / Sample Value",
            default="PT_EQ_STAGE1_TEST",
        ),
        "dummy_uniform_load_kn_m2_upward": _lookup(
            load_targets,
            "Parameter",
            "Dummy uniform load magnitude",
            "Default / Sample Value",
            default=0.1,
        ),
        "dummy_load_target_slab_areas": _lookup(
            load_targets,
            "Parameter",
            "Dummy load target slab areas",
            "Default / Sample Value",
            default="ALL_SLAB_AREAS",
        ),
    }


def _parse_source_values(tables: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    strand_rows = tables.get("STRAND_PROPERTIES", [])
    duct_rows = tables.get("DUCT_SYSTEMS", [])
    anchor_rows = tables.get("ANCHOR_SYSTEMS", [])
    material_rows = tables.get("MATERIALS", [])
    criteria_rows = tables.get("PT_CRITERIA", [])
    cover_rows = tables.get("COVER_TOLERANCES", [])
    safe_file_rows = tables.get("SAFE_MODEL_FILES", [])

    strand_12_7 = _first_matching(strand_rows, {"Tendon_Type": "Bonded", "Strand_Dia_mm": 12.7})
    duct_bonded = _first_matching(duct_rows, {"Type": "bonded"})
    anchor = _first_matching(anchor_rows, {"Type": "Monostrand"})
    fy_project_rows = [
        row
        for row in material_rows
        if str(row.get("Material_Type", "")).lower() == "rebar"
        and _num(row.get("Value")) == 500
    ]
    fy_420_reference_rows = [
        row
        for row in material_rows
        if str(row.get("Material_Type", "")).lower() == "rebar"
        and _num(row.get("Value")) == 420
    ]

    return {
        "strand_12_7_bonded": strand_12_7,
        "duct_bonded": duct_bonded,
        "anchor": anchor,
        "long_term_loss": _lookup_any(
            criteria_rows,
            "Parameter",
            ("Long-term loss input - selected", "Long-term loss input — selected", "Long-term loss input"),
            "Value",
            default=(strand_12_7 or {}).get("Long_Term_Loss_N_mm2"),
        ),
        "wobble_k": (duct_bonded or {}).get("Wobble_K_1_per_m"),
        "angular_friction_mu": (duct_bonded or {}).get("Angular_Friction_mu"),
        "anchor_friction": (anchor or {}).get("Anchor_Friction"),
        "wedge_draw_in_mm": (anchor or {}).get("Wedge_Draw_In_mm"),
        "slab_cover_top_mm": _lookup(cover_rows, "Item", "PT strand cover - slab top", "Value"),
        "slab_cover_bottom_mm": _lookup(cover_rows, "Item", "PT strand cover - slab bottom", "Value"),
        "beam_cover_top_mm": _lookup(cover_rows, "Item", "PT strand cover - beam top", "Value"),
        "beam_cover_bottom_mm": _lookup(cover_rows, "Item", "PT strand cover - beam bottom", "Value"),
        "opening_clearance_mm": _lookup(
            cover_rows,
            "Item",
            "Minimum clearance between tendons and openings",
            "Value",
        ),
        "project_fy_rows": fy_project_rows,
        "fy_420_reference_rows": fy_420_reference_rows,
        "safe_model_files": safe_file_rows,
    }


def _lookup(
    rows: list[dict[str, Any]],
    key_column: str,
    key_value: str,
    value_column: str,
    default: Any = None,
) -> Any:
    for row in rows:
        if str(row.get(key_column, "")).strip().lower() == key_value.strip().lower():
            return row.get(value_column, default)
    return default


def _lookup_any(
    rows: list[dict[str, Any]],
    key_column: str,
    key_values: tuple[str, ...],
    value_column: str,
    default: Any = None,
) -> Any:
    for key_value in key_values:
        value = _lookup(rows, key_column, key_value, value_column, default=None)
        if value is not None:
            return value
    return default


def _first_matching(rows: list[dict[str, Any]], criteria: dict[str, Any]) -> dict[str, Any] | None:
    for row in rows:
        matched = True
        for key, expected in criteria.items():
            actual = row.get(key)
            if isinstance(expected, (int, float)):
                matched = _num(actual) == float(expected)
            else:
                matched = str(actual).strip().lower() == str(expected).strip().lower()
            if not matched:
                break
        if matched:
            return row
    return rows[0] if rows else None


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean_header(value: Any, idx: int) -> str:
    if value is None or str(value).strip() == "":
        return f"Column_{idx + 1}"
    return str(value).strip()


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)

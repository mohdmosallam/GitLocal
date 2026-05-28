"""Automatic tendon-zone generation for Stage 2D."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import load_workbook


DEFAULT_SETTINGS: dict[str, Any] = {
    "support_grouping_tolerance_m": 0.50,
    "support_line_merge_tolerance_m": 1.00,
    "support_line_min_support_count": 3,
    "minimum_zone_width_m": 1.00,
    "maximum_zone_width_m": 12.00,
    "minimum_valid_span_m": 2.00,
    "preferred_min_span_m": 4.00,
    "preferred_max_span_m": 12.00,
    "default_distributed_system": "XF10-12.7mm Bonded",
    "default_banded_system": "XF20-12.7mm Bonded",
    "default_balance_target_percent": 80.0,
    "default_inflection_ratio_left": 0.10,
    "default_inflection_ratio_right": 0.10,
    "default_minimum_radius_m": 1.5,
    "default_slab_top_cover_mm": 30.0,
    "default_slab_bottom_cover_mm": 30.0,
    "nominal_duct_height_mm": 20.0,
    "fallback_slab_thickness_mm": 200.0,
    "concrete_density_kN_m3": 25.0,
    "auto_overwrite_unconfirmed_rows": "YES",
    "auto_overwrite_confirmed_rows": "NO",
}

EXPECTED_STRANDS = {"XF10-12.7mm Bonded": 3, "XF20-12.7mm Bonded": 5}


def read_auto_zoning_settings(workbook_path: str | Path) -> dict[str, Any]:
    settings = dict(DEFAULT_SETTINGS)
    wb = load_workbook(workbook_path, read_only=True, data_only=True)
    if "AUTO_ZONING_SETTINGS" not in wb.sheetnames:
        return settings
    ws = wb["AUTO_ZONING_SETTINGS"]
    headers = [str(cell.value).strip() if cell.value is not None else "" for cell in ws[1]]
    try:
        param_idx = headers.index("Parameter")
        value_idx = headers.index("Value")
    except ValueError:
        return settings
    for row in ws.iter_rows(min_row=2, values_only=True):
        parameter = str(row[param_idx] or "").strip()
        if not parameter:
            continue
        settings[parameter] = _setting_value(row[value_idx])
    return settings


def generate_auto_tendon_zones(
    spans: list[dict[str, Any]],
    geometry: dict[str, Any],
    settings: dict[str, Any],
) -> list[dict[str, Any]]:
    bbox = geometry.get("bounding_box") or {}
    min_x = float(bbox.get("min_x", 0.0))
    max_x = float(bbox.get("max_x", 0.0))
    min_y = float(bbox.get("min_y", 0.0))
    max_y = float(bbox.get("max_y", 0.0))
    mid_x = (min_x + max_x) / 2.0
    mid_y = (min_y + max_y) / 2.0
    floor_id = _floor_id_from_model(geometry.get("model_name") or geometry.get("model_filename") or "")
    rows: list[dict[str, Any]] = []

    for idx, span in enumerate(spans, start=1):
        if span.get("Span_Status") == "REJECTED_TOO_SHORT":
            continue
        span_direction = str(span.get("Direction", "X"))
        zone_type = "Distributed" if span_direction == "X" else "Banded"
        system = settings["default_distributed_system"] if zone_type == "Distributed" else settings["default_banded_system"]
        strands_per_duct = EXPECTED_STRANDS.get(str(system), 0)
        band_count = 1
        ducts_per_band = 1
        span_length = float(span.get("Span_Length_m") or 0.0)
        start_coord = float(span.get("Start_Coordinate_m") or 0.0)
        end_coord = float(span.get("End_Coordinate_m") or 0.0)
        if span_direction == "X":
            start_x, start_y, end_x, end_y = start_coord, mid_y, end_coord, mid_y
        else:
            start_x, start_y, end_x, end_y = mid_x, start_coord, mid_x, end_coord

        confidence, confidence_notes = _zone_confidence(span, geometry, span_length)
        zone_id = f"AUTO_{floor_id.replace(' ', '_').replace('-', '')}_{span_direction}_{idx:03d}"
        rows.append(
            {
                "Zone_ID": zone_id,
                "Floor_ID": floor_id,
                "Zone_Name": f"Auto {zone_type.lower()} tendon zone {idx:03d}",
                "Direction": span_direction,
                "Zone_Type": zone_type,
                "Tendon_System": system,
                "Duct_Type": "CCL bonded oval duct",
                "Strands_Per_Duct": strands_per_duct,
                "Band_Count": band_count,
                "Ducts_Per_Band": ducts_per_band,
                "Strands_Total": strands_per_duct * band_count * ducts_per_band,
                "Zone_Width_m": round(span_length, 4),
                "Tributary_Width_m": round(span_length, 4) if span_length > 0 else None,
                "Start_X_m": round(start_x, 4),
                "Start_Y_m": round(start_y, 4),
                "End_X_m": round(end_x, 4),
                "End_Y_m": round(end_y, 4),
                "Span_Count": 1,
                "Sustained_Load_kPa": None,
                "Balance_Target_Selected_Percent": settings["default_balance_target_percent"],
                "Engineer_Confirmed": "NO",
                "Source": "AUTO_FROM_SAFE_GEOMETRY_READ_ONLY",
                "Notes": "Auto-generated proposal. Engineer shall review and confirm before any SAFE write.",
                "Auto_Generation_Method": "support-line span zoning",
                "Confidence": confidence,
                "Review_Status": "Engineer review required",
                "Source_Span_ID": span.get("Span_ID"),
                "Confidence_Notes": confidence_notes,
            }
        )
    return rows


def apply_load_targets_to_zones(zones: list[dict[str, Any]], load_targets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    targets = {target["Zone_ID"]: target for target in load_targets}
    updated: list[dict[str, Any]] = []
    for zone in zones:
        row = dict(zone)
        target = targets.get(row["Zone_ID"])
        if target:
            row["Sustained_Load_kPa"] = target.get("Sustained_Load_kPa")
            row["Balance_Target_Selected_Percent"] = target.get("Balance_Target_Selected_Percent")
        updated.append(row)
    return updated


def _setting_value(value: Any) -> Any:
    if isinstance(value, str):
        text = value.strip()
        try:
            return float(text)
        except ValueError:
            return text
    return value


def _floor_id_from_model(model_name: str) -> str:
    text = model_name.lower()
    if "typical" in text or "1565-25" in text:
        return "Typical Floors 2 to 10"
    return "SAFE active floor"


def _zone_confidence(span: dict[str, Any], geometry: dict[str, Any], span_length: float) -> tuple[str, str]:
    reasons: list[str] = []
    span_confidence = span.get("Confidence")
    if span_confidence == "LOW":
        reasons.append("span confidence is LOW")
    if span.get("Span_Status") != "OK":
        reasons.append(f"span status is {span.get('Span_Status')}")
    if not geometry.get("bounding_box"):
        reasons.append("slab boundary/bounding box is not available")
    if not geometry.get("openings_readable"):
        reasons.append("openings are not readable")
    if span_length <= 0:
        reasons.append("span length is not positive")
    if not geometry.get("slab_thickness_mm") or geometry.get("slab_thickness_source") == "Invalid":
        reasons.append("valid slab thickness is not available")
    if len(geometry.get("support_points", [])) < 4:
        reasons.append("support grouping is sparse")
    if reasons:
        return "LOW", "; ".join(reasons)
    if span_confidence == "MEDIUM":
        return "MEDIUM", "span confidence is MEDIUM"
    return "HIGH", "geometry and support-line data are suitable for preliminary automatic zoning"

"""Automatic tendon-zone generation for Stage 2E.

Same generation logic as Stage 2D. The only differences are
DEFAULT_SETTINGS values to reflect the Stage 2E thresholds
(minimum_valid_span_m raised to 3.0 m, preferred_max_span_m raised to
15.0 m, maximum_zone_width_m raised to 20.0 m) and two new settings
(minimum_bay_m and wall_signature_count) used by the Stage 2E support
line detector.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from stage2.stage2d_auto_zone_generator import (
    EXPECTED_STRANDS,
    apply_load_targets_to_zones as _apply_load_targets_to_zones,
    generate_auto_tendon_zones as _generate_auto_tendon_zones,
)


DEFAULT_SETTINGS: dict[str, Any] = {
    "support_grouping_tolerance_m": 0.50,
    "support_line_merge_tolerance_m": 1.00,
    "support_line_min_support_count": 3,
    "minimum_bay_m": 3.00,
    "wall_signature_count": 12,
    "minimum_zone_width_m": 1.00,
    "maximum_zone_width_m": 20.00,
    "minimum_valid_span_m": 3.00,
    "preferred_min_span_m": 4.00,
    "preferred_max_span_m": 15.00,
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


def read_auto_zoning_settings(workbook_path: str | Path) -> dict[str, Any]:
    """Read Stage 2E auto-zoning settings from the input workbook.

    Stage 2E reuses the Stage 2D AUTO_ZONING_SETTINGS sheet so the user
    can override defaults without changing the workbook layout. New keys
    minimum_bay_m and wall_signature_count fall back to the defaults
    here if the sheet does not contain them.
    """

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
    """Stage 2E auto tendon zone generator.

    Identical to the Stage 2D generator but flagged with the Stage 2E
    source name and notes so the workbook makes the supersession
    explicit.
    """

    rows = _generate_auto_tendon_zones(spans, geometry, settings)
    for row in rows:
        row["Source"] = "AUTO_FROM_SAFE_GEOMETRY_READ_ONLY_STAGE2E"
        row["Notes"] = (
            "Auto-generated proposal (Stage 2E). Support lines collapsed "
            "from wall mesh footprints per PTI DC80.3 section 4.5 and "
            "ACI 318M-19 section 8.4.1.5. Engineer shall review and "
            "confirm before any SAFE write."
        )
        row["Auto_Generation_Method"] = "Stage 2E support-line span zoning (post-merged)"
    return rows


def apply_load_targets_to_zones(
    zones: list[dict[str, Any]], load_targets: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    return _apply_load_targets_to_zones(zones, load_targets)


def _setting_value(value: Any) -> Any:
    if isinstance(value, str):
        text = value.strip()
        try:
            return float(text)
        except ValueError:
            return text
    return value


__all__ = [
    "DEFAULT_SETTINGS",
    "EXPECTED_STRANDS",
    "apply_load_targets_to_zones",
    "generate_auto_tendon_zones",
    "read_auto_zoning_settings",
]

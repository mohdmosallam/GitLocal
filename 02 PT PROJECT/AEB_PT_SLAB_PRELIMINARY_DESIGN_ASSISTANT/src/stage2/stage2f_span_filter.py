"""Stage 2F filtering of Stage 2E spans."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from stage2.stage2f_midpoint_classifier import (
    CLASS_INSIDE_CORE_EXCLUDED,
    CLASS_INSIDE_OPENING,
    CLASS_INSIDE_SLAB,
    CLASS_OUTSIDE_SLAB,
    KNOWN_INSIDE_CORE_LABELS,
)


EXCLUSION_RULE_SHEET = "STAGE2F_EXCLUSION_RULES"
CORE_EXCLUSION_REASON_CODE = "KNOWN_CORE_SPAN_EXCLUSION"


def load_stage2e_spans(output_dir: str | Path) -> list[dict[str, Any]]:
    path = Path(output_dir) / "stage2e_auto_spans.xlsx"
    return _read_first_sheet(path)


def load_stage2e_zones(output_dir: str | Path) -> list[dict[str, Any]]:
    path = Path(output_dir) / "stage2e_auto_tendon_zones.xlsx"
    return _read_first_sheet(path)


def load_stage2f_exclusion_rules(input_workbook: str | Path) -> list[dict[str, Any]]:
    """Read workbook-controlled Stage 2F exclusion rules."""

    path = Path(input_workbook)
    try:
        frame = pd.read_excel(path, sheet_name=EXCLUSION_RULE_SHEET)
        rows = frame.where(pd.notna(frame), "").to_dict(orient="records")
        for row in rows:
            row["_Sheet_Found"] = True
        return rows
    except ValueError:
        rows = default_exclusion_rules()
        for row in rows:
            row["_Sheet_Found"] = False
        return rows


def default_exclusion_rules() -> list[dict[str, Any]]:
    labels = [
        ("CORE-X-002", "X_002", "X"),
        ("CORE-Y-005", "Y_005", "Y"),
        ("CORE-Y-006", "Y_006", "Y"),
        ("CORE-Y-007", "Y_007", "Y"),
        ("CORE-Y-008", "Y_008", "Y"),
        ("CORE-Y-009", "Y_009", "Y"),
    ]
    return [
        {
            "Rule_ID": rule_id,
            "Rule_Type": "KNOWN_CORE_SPAN",
            "Span_Label": label,
            "Direction": direction,
            "Action": "EXCLUDE",
            "Reason": "Inside core/no PT slab bay",
            "Active": "YES",
            "Notes": "Default Stage 2F Rev 2 known-core suppression rule.",
        }
        for rule_id, label, direction in labels
    ]


def apply_exclusion_rules(
    classified_rows: list[dict[str, Any]],
    exclusion_rules: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply active known-core exclusions after midpoint classification."""

    active_rules = {
        _clean_label(rule.get("Span_Label")): rule
        for rule in exclusion_rules
        if _is_active(rule) and str(rule.get("Rule_Type") or "").upper() == "KNOWN_CORE_SPAN"
    }
    updated_rows: list[dict[str, Any]] = []
    applied: list[dict[str, Any]] = []
    for row in classified_rows:
        label = _clean_label(row.get("Known_Inside_Core_Label"))
        rule = active_rules.get(label)
        updated = dict(row)
        if rule and str(rule.get("Action") or "").upper() == "EXCLUDE":
            updated["Classification"] = CLASS_INSIDE_CORE_EXCLUDED
            updated["Final_Classification"] = CLASS_INSIDE_CORE_EXCLUDED
            updated["Reason_Code"] = CORE_EXCLUSION_REASON_CODE
            updated["Final_Reason_Code"] = CORE_EXCLUSION_REASON_CODE
            updated["Exclusion_Rule_Applied"] = "YES"
            updated["Exclusion_Rule_ID"] = rule.get("Rule_ID")
            updated["Exclusion_Rule_Action"] = rule.get("Action")
            updated["Exclusion_Rule_Reason"] = rule.get("Reason")
            applied.append(
                {
                    "Rule_ID": rule.get("Rule_ID"),
                    "Rule_Type": rule.get("Rule_Type"),
                    "Span_Label": label,
                    "Direction": rule.get("Direction"),
                    "Action": rule.get("Action"),
                    "Reason": rule.get("Reason"),
                    "Original_Midpoint_Classification": row.get("Original_Midpoint_Classification"),
                    "Final_Classification": CLASS_INSIDE_CORE_EXCLUDED,
                    "Stage2E_Span_ID": row.get("Span_ID"),
                    "Stage2E_Zone_ID": row.get("Zone_ID"),
                }
            )
        updated_rows.append(updated)
    return updated_rows, applied


def filter_classified_spans(classified_rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    retained = []
    excluded_inside_opening = []
    excluded_core = []
    excluded_outside_slab = []
    excluded_unknown = []
    for row in classified_rows:
        classification = row.get("Classification")
        if classification == CLASS_INSIDE_SLAB:
            retained.append(row | {"Stage2F_Filter_Status": "RETAINED_INSIDE_SLAB"})
        elif classification == CLASS_INSIDE_OPENING:
            excluded_inside_opening.append(row | {"Stage2F_Filter_Status": "EXCLUDED_INSIDE_OPENING"})
        elif classification == CLASS_INSIDE_CORE_EXCLUDED:
            excluded_core.append(row | {"Stage2F_Filter_Status": "EXCLUDED_CORE_SPAN"})
        elif classification == CLASS_OUTSIDE_SLAB:
            excluded_outside_slab.append(row | {"Stage2F_Filter_Status": "EXCLUDED_OUTSIDE_SLAB"})
        else:
            excluded_unknown.append(row | {"Stage2F_Filter_Status": "EXCLUDED_UNKNOWN"})
    return {
        "retained": retained,
        "excluded_inside_opening": excluded_inside_opening,
        "excluded_core": excluded_core,
        "excluded_outside_slab": excluded_outside_slab,
        "excluded_unknown": excluded_unknown,
    }


def build_filtered_span_rows(classified_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    filtered = filter_classified_spans(classified_rows)
    rows: list[dict[str, Any]] = []
    for key in ("retained", "excluded_inside_opening", "excluded_core", "excluded_outside_slab", "excluded_unknown"):
        rows.extend(filtered[key])
    return rows


def build_final_tendon_zones(
    retained_spans: list[dict[str, Any]],
    stage2e_zones: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    zone_by_id = {str(zone.get("Zone_ID") or ""): zone for zone in stage2e_zones}
    rows: list[dict[str, Any]] = []
    for span in retained_spans:
        zone_id = str(span.get("Zone_ID") or "")
        base = dict(zone_by_id.get(zone_id, {}))
        if not base:
            continue
        base.update(
            {
                "Stage2F_Filter_Status": "RETAINED_INSIDE_SLAB",
                "Stage2F_Classification": span.get("Classification"),
                "Stage2F_Reason_Code": span.get("Reason_Code"),
                "Stage2F_Matched_Area": span.get("Matched_Area"),
                "Midpoint_X_m": span.get("Midpoint_X_m"),
                "Midpoint_Y_m": span.get("Midpoint_Y_m"),
                "Review_Status": "Engineer review required",
            }
        )
        rows.append(base)
    return rows


def _read_first_sheet(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Required Stage 2E file not found: {path}")
    frame = pd.read_excel(path, sheet_name=0)
    return frame.where(pd.notna(frame), None).to_dict(orient="records")


def _is_active(rule: dict[str, Any]) -> bool:
    return str(rule.get("Active") or "").strip().upper() in {"YES", "Y", "TRUE", "1", "ACTIVE"}


def _clean_label(value: Any) -> str:
    text = str(value or "").strip().upper().replace("-", "_")
    return text if text in KNOWN_INSIDE_CORE_LABELS else text

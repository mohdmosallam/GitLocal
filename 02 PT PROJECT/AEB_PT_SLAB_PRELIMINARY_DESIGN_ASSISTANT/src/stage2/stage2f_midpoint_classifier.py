"""Stage 2F midpoint-in-polygon classification."""

from __future__ import annotations

import re
from typing import Any


CLASS_INSIDE_SLAB = "INSIDE_SLAB"
CLASS_INSIDE_OPENING = "INSIDE_OPENING"
CLASS_INSIDE_CORE_EXCLUDED = "INSIDE_CORE_EXCLUDED"
CLASS_OUTSIDE_SLAB = "OUTSIDE_SLAB"
CLASS_UNKNOWN = "UNKNOWN"
KNOWN_INSIDE_CORE_LABELS = {"X_002", "Y_005", "Y_006", "Y_007", "Y_008", "Y_009"}


def classify_stage2e_spans(
    stage2e_spans: list[dict[str, Any]],
    stage2e_zones: list[dict[str, Any]],
    slab_polygons: list[dict[str, Any]],
    opening_polygons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Calculate midpoint for each Stage 2E span and classify it."""

    rows: list[dict[str, Any]] = []
    for index, span in enumerate(stage2e_spans):
        zone = stage2e_zones[index] if index < len(stage2e_zones) else {}
        midpoint = _midpoint_from_zone_or_span(zone, span)
        classification, reason, matched_area = classify_midpoint(
            midpoint.get("x"),
            midpoint.get("y"),
            slab_polygons,
            opening_polygons,
        )
        zone_id = str(zone.get("Zone_ID") or "")
        known_label = _known_label_from_zone(zone_id)
        rows.append(
            {
                "Span_ID": span.get("Span_ID"),
                "Zone_ID": zone_id,
                "Known_Inside_Core_Label": known_label,
                "Direction": span.get("Direction") or zone.get("Direction"),
                "Start_X_m": _num_or_none(zone.get("Start_X_m")),
                "Start_Y_m": _num_or_none(zone.get("Start_Y_m")),
                "End_X_m": _num_or_none(zone.get("End_X_m")),
                "End_Y_m": _num_or_none(zone.get("End_Y_m")),
                "Midpoint_X_m": midpoint.get("x"),
                "Midpoint_Y_m": midpoint.get("y"),
                "Original_Midpoint_Classification": classification,
                "Original_Reason_Code": reason,
                "Classification": classification,
                "Final_Classification": classification,
                "Reason_Code": reason,
                "Final_Reason_Code": reason,
                "Matched_Area": matched_area,
                "Exclusion_Rule_Applied": "NO",
                "Exclusion_Rule_ID": "",
                "Exclusion_Rule_Action": "",
                "Exclusion_Rule_Reason": "",
                "Original_Confidence": span.get("Confidence") or zone.get("Confidence"),
                "Original_Span_Status": span.get("Span_Status"),
                "Source_Stage2E_File": "output/stage2e_auto_spans.xlsx + output/stage2e_auto_tendon_zones.xlsx",
            }
        )
    return rows


def classify_midpoint(
    x: float | None,
    y: float | None,
    slab_polygons: list[dict[str, Any]],
    opening_polygons: list[dict[str, Any]],
) -> tuple[str, str, str]:
    if x is None or y is None:
        return CLASS_UNKNOWN, "MIDPOINT_NOT_AVAILABLE", ""
    for polygon in opening_polygons:
        if point_in_polygon(float(x), float(y), polygon.get("Polygon", [])):
            return CLASS_INSIDE_OPENING, "MIDPOINT_INSIDE_OPENING_POLYGON", str(polygon.get("Area_Name") or "")
    if not slab_polygons:
        return CLASS_UNKNOWN, "NO_SLAB_POLYGONS_AVAILABLE", ""
    for polygon in slab_polygons:
        if point_in_polygon(float(x), float(y), polygon.get("Polygon", [])):
            return CLASS_INSIDE_SLAB, "MIDPOINT_INSIDE_SAFE_SLAB_AREA", str(polygon.get("Area_Name") or "")
    return CLASS_OUTSIDE_SLAB, "MIDPOINT_NOT_INSIDE_ANY_SAFE_SLAB_AREA", ""


def point_in_polygon(x: float, y: float, polygon: list[dict[str, Any]]) -> bool:
    """Ray-casting point-in-polygon test with boundary accepted as inside."""

    if len(polygon) < 3:
        return False
    inside = False
    j = len(polygon) - 1
    for i, point_i in enumerate(polygon):
        point_j = polygon[j]
        xi, yi = float(point_i["x"]), float(point_i["y"])
        xj, yj = float(point_j["x"]), float(point_j["y"])
        if _point_on_segment(x, y, xi, yi, xj, yj):
            return True
        crosses = (yi > y) != (yj > y)
        if crosses:
            x_intersect = (xj - xi) * (y - yi) / ((yj - yi) or 1.0e-12) + xi
            if x <= x_intersect:
                inside = not inside
        j = i
    return inside


def _midpoint_from_zone_or_span(zone: dict[str, Any], span: dict[str, Any]) -> dict[str, float | None]:
    start_x = _num_or_none(zone.get("Start_X_m"))
    end_x = _num_or_none(zone.get("End_X_m"))
    start_y = _num_or_none(zone.get("Start_Y_m"))
    end_y = _num_or_none(zone.get("End_Y_m"))
    if None not in (start_x, end_x, start_y, end_y):
        return {"x": (start_x + end_x) / 2.0, "y": (start_y + end_y) / 2.0}

    direction = str(span.get("Direction") or "").upper()
    start = _num_or_none(span.get("Start_Coordinate_m"))
    end = _num_or_none(span.get("End_Coordinate_m"))
    if start is None or end is None:
        return {"x": None, "y": None}
    mid = (start + end) / 2.0
    if direction == "X":
        return {"x": mid, "y": None}
    if direction == "Y":
        return {"x": None, "y": mid}
    return {"x": None, "y": None}


def _known_label_from_zone(zone_id: str) -> str:
    match = re.search(r"_([XY]_\d{3})$", zone_id)
    if not match:
        return ""
    label = match.group(1)
    return label if label in KNOWN_INSIDE_CORE_LABELS else ""


def _point_on_segment(x: float, y: float, x1: float, y1: float, x2: float, y2: float) -> bool:
    cross = (y - y1) * (x2 - x1) - (x - x1) * (y2 - y1)
    if abs(cross) > 1.0e-9:
        return False
    return min(x1, x2) - 1.0e-9 <= x <= max(x1, x2) + 1.0e-9 and min(y1, y2) - 1.0e-9 <= y <= max(y1, y2) + 1.0e-9


def _num_or_none(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

"""Stage 2F SAFE area polygon preparation.

Stage 2F reads SAFE geometry in read-only mode and converts area objects
into polygon rows for midpoint classification. No SAFE write, save,
analysis, load-pattern, or load-assignment calls are made here.
"""

from __future__ import annotations

import json
from typing import Any


STAGE2F_NOTE = (
    "Stage 2F slab-area midpoint filter only. SAFE read-only. "
    "No PT load applied and no PT design acceptance performed."
)


def build_area_polygon_payload(geometry: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Return export rows plus polygon objects for Stage 2F classification."""

    slab_polygons: list[dict[str, Any]] = []
    opening_polygons: list[dict[str, Any]] = []
    export_rows: list[dict[str, Any]] = []

    for area in geometry.get("areas", []):
        polygon = _clean_polygon(area.get("polygon", []))
        if len(polygon) < 3:
            continue
        name = str(area.get("name") or "")
        prop = str(area.get("property") or "")
        is_opening = _looks_like_opening(name, prop, area)
        row = _polygon_export_row(name, prop, polygon, is_opening, "SAFE AreaObj.GetPoints")
        export_rows.append(row)
        target = opening_polygons if is_opening else slab_polygons
        target.append(
            {
                "Area_Name": name,
                "Property": prop,
                "Polygon": polygon,
                "Is_Opening": is_opening,
                "Source": "SAFE AreaObj.GetPoints",
            }
        )

    for opening in geometry.get("openings", []):
        polygon = _clean_polygon(opening.get("polygon", []))
        if len(polygon) < 3:
            continue
        name = str(opening.get("name") or opening.get("area") or "SAFE_OPENING")
        prop = str(opening.get("property") or "OPENING")
        export_rows.append(_polygon_export_row(name, prop, polygon, True, "SAFE opening geometry"))
        opening_polygons.append(
            {
                "Area_Name": name,
                "Property": prop,
                "Polygon": polygon,
                "Is_Opening": True,
                "Source": "SAFE opening geometry",
            }
        )

    return {
        "rows": export_rows,
        "slab_polygons": slab_polygons,
        "opening_polygons": opening_polygons,
    }


def build_mock_area_polygon_payload() -> dict[str, list[dict[str, Any]]]:
    """Build deterministic MICBP-like polygons for local Stage 2F testing."""

    slab_specs = [
        ("MOCK_SLAB_LEFT_BAY", "SLAB350", [(79.0, 20.0), (93.5, 20.0), (93.5, 45.0), (79.0, 45.0)]),
        ("MOCK_SLAB_RIGHT_BAY", "SLAB350", [(98.5, 20.0), (112.5, 20.0), (112.5, 45.0), (98.5, 45.0)]),
        ("MOCK_SLAB_BOTTOM_BAY", "SLAB350", [(90.0, 8.0), (101.0, 8.0), (101.0, 22.0), (90.0, 22.0)]),
        ("MOCK_SLAB_TOP_BAY", "SLAB350", [(90.0, 43.0), (101.0, 43.0), (101.0, 56.0), (90.0, 56.0)]),
    ]
    opening_specs = [
        ("MOCK_CORE_OPENING", "OPENING", [(93.0, 21.5), (99.0, 21.5), (99.0, 43.2), (93.0, 43.2)]),
    ]

    rows: list[dict[str, Any]] = []
    slab_polygons: list[dict[str, Any]] = []
    opening_polygons: list[dict[str, Any]] = []
    for name, prop, points in slab_specs:
        polygon = [{"x": x, "y": y} for x, y in points]
        rows.append(_polygon_export_row(name, prop, polygon, False, "MOCK_SAFE_AREA_POLYGON"))
        slab_polygons.append(
            {"Area_Name": name, "Property": prop, "Polygon": polygon, "Is_Opening": False, "Source": "MOCK_SAFE_AREA_POLYGON"}
        )
    for name, prop, points in opening_specs:
        polygon = [{"x": x, "y": y} for x, y in points]
        rows.append(_polygon_export_row(name, prop, polygon, True, "MOCK_SAFE_OPENING_POLYGON"))
        opening_polygons.append(
            {"Area_Name": name, "Property": prop, "Polygon": polygon, "Is_Opening": True, "Source": "MOCK_SAFE_OPENING_POLYGON"}
        )
    return {"rows": rows, "slab_polygons": slab_polygons, "opening_polygons": opening_polygons}


def _clean_polygon(points: list[dict[str, Any]]) -> list[dict[str, float]]:
    polygon: list[dict[str, float]] = []
    for point in points or []:
        try:
            x = float(point.get("x"))
            y = float(point.get("y"))
        except (TypeError, ValueError, AttributeError):
            continue
        polygon.append({"x": x, "y": y})
    return polygon


def _looks_like_opening(name: str, prop: str, area: dict[str, Any]) -> bool:
    haystack = " ".join([name, prop, str(area.get("type") or ""), str(area.get("label") or "")]).upper()
    return any(token in haystack for token in ("OPENING", "VOID", "SHAFT", "CORE VOID", "LIFT", "STAIR"))


def _polygon_export_row(
    name: str,
    prop: str,
    polygon: list[dict[str, float]],
    is_opening: bool,
    source: str,
) -> dict[str, Any]:
    xs = [point["x"] for point in polygon]
    ys = [point["y"] for point in polygon]
    return {
        "Area_Name": name,
        "Property": prop,
        "Polygon_Type": "OPENING" if is_opening else "SLAB",
        "Point_Count": len(polygon),
        "Min_X_m": min(xs),
        "Max_X_m": max(xs),
        "Min_Y_m": min(ys),
        "Max_Y_m": max(ys),
        "Source": source,
        "Polygon_JSON": json.dumps(polygon, ensure_ascii=False),
    }

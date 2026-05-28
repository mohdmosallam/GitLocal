"""SAFE read-only reader for Stage 2D automatic zoning.

Stage 2D automatic tendon zoning proposal only. SAFE read-only. No PT load
applied and no PT design acceptance performed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from safe_oapi.safe_connector import try_call_oapi
from safe_oapi.safe_model_reader import read_safe_model


STAGE2D_NOTE = (
    "Stage 2D automatic tendon zoning proposal only. SAFE read-only. "
    "No PT load applied and no PT design acceptance performed."
)
MIN_VALID_THICKNESS_MM = 100.0
MAX_VALID_THICKNESS_MM = 1000.0


@dataclass
class Stage2DSafeReadResult:
    connected: bool
    safe_model_filename: str
    summary: dict[str, Any]
    geometry: dict[str, Any]
    safe_oapi_used: bool
    safe_oapi_mode: str
    warnings: list[str] = field(default_factory=list)
    read_at_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def read_safe_model_readonly() -> Stage2DSafeReadResult:
    """Attach to the open SAFE model and read data without any write calls."""

    from safe_oapi.safe_connector import attach_to_running_safe

    connection = attach_to_running_safe()
    summary = read_safe_model(connection.sap_model)
    openings = _read_openings_readonly(connection.sap_model, summary)
    if openings:
        summary["openings"] = openings
    geometry = normalize_safe_summary(summary)
    return Stage2DSafeReadResult(
        connected=True,
        safe_model_filename=geometry["model_filename"],
        summary=summary,
        geometry=geometry,
        safe_oapi_used=True,
        safe_oapi_mode="READ_ONLY",
        warnings=geometry.get("warnings", []),
    )


def normalize_safe_summary(summary: dict[str, Any]) -> dict[str, Any]:
    points = _point_coordinates(summary.get("point_objects", []))
    areas = _area_polygons(summary.get("slab_area_objects", []), points)
    support_point_names = [str(row.get("point", "")).strip() for row in summary.get("support_points", [])]
    support_points = [points[name] | {"name": name} for name in support_point_names if name in points]
    bbox = _bounding_box(points.values())
    thickness_info = _detect_slab_thickness(summary.get("slab_properties", []))
    slab_thickness_mm = thickness_info["thickness_mm"]
    concrete_density = _detect_concrete_density(summary.get("materials", []))
    openings = summary.get("openings", [])
    warnings: list[str] = []
    if not points:
        warnings.append("Point coordinates could not be read from SAFE.")
    if not areas:
        warnings.append("Slab/area polygons could not be built from SAFE area point lists.")
    if not support_points:
        warnings.append("Support points could not be detected from SAFE restraints.")
    if not bbox:
        warnings.append("Floor bounding box could not be detected.")
    if slab_thickness_mm is None:
        warnings.append("Valid slab thickness could not be detected from SAFE slab properties.")
    if not openings:
        warnings.append("Openings were not detected or not readable through the available SAFE data.")

    model = summary.get("model", {})
    filename = str(model.get("filename") or model.get("name") or "")
    return {
        "stage_note": STAGE2D_NOTE,
        "model_filename": filename,
        "model_name": Path(filename).name if filename else "",
        "points": points,
        "areas": areas,
        "support_points": support_points,
        "support_point_names": support_point_names,
        "line_objects": summary.get("line_objects", []),
        "openings": openings,
        "openings_readable": bool(openings),
        "area_loads": summary.get("area_loads", []),
        "load_patterns": summary.get("load_patterns", []),
        "load_combinations": summary.get("load_combinations", []),
        "slab_properties": summary.get("slab_properties", []),
        "slab_thickness_mm": slab_thickness_mm,
        "slab_thickness_source": thickness_info["source"],
        "slab_thickness_raw_candidates": thickness_info["raw_candidates"],
        "slab_thickness_invalid_candidates": thickness_info["invalid_candidates"],
        "slab_thickness_warning": thickness_info["warning"],
        "concrete_density_kN_m3": concrete_density,
        "bounding_box": bbox,
        "warnings": warnings,
    }


def apply_workbook_thickness_fallback(geometry: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    """Use workbook fallback thickness only when SAFE thickness is invalid."""

    updated = dict(geometry)
    thickness = _valid_thickness_or_none(updated.get("slab_thickness_mm"))
    if thickness is not None:
        updated["slab_thickness_mm"] = thickness
        updated["slab_thickness_source"] = "SAFE"
        return updated

    fallback = _valid_thickness_or_none(settings.get("fallback_slab_thickness_mm"))
    if fallback is not None:
        updated["slab_thickness_mm"] = fallback
        updated["slab_thickness_source"] = "Workbook_Fallback"
        warning = (
            "SAFE slab thickness was invalid or unavailable; workbook fallback "
            f"{fallback:.1f} mm is used with WARN status."
        )
        updated["slab_thickness_warning"] = warning
        updated.setdefault("warnings", []).append(warning)
        return updated

    updated["slab_thickness_mm"] = None
    updated["slab_thickness_source"] = "Invalid"
    warning = "SAFE slab thickness is invalid and no valid workbook fallback was provided."
    updated["slab_thickness_warning"] = warning
    updated.setdefault("warnings", []).append(warning)
    return updated


def build_mock_safe_read_result() -> Stage2DSafeReadResult:
    """Build deterministic read-only geometry for local Stage 2D testing."""

    points = [
        {"name": "P1", "GetCoordCartesian": [0.0, 0.0, 0.0, 0]},
        {"name": "P2", "GetCoordCartesian": [6.0, 0.0, 0.0, 0]},
        {"name": "P3", "GetCoordCartesian": [12.0, 0.0, 0.0, 0]},
        {"name": "P4", "GetCoordCartesian": [0.0, 7.0, 0.0, 0]},
        {"name": "P5", "GetCoordCartesian": [6.0, 7.0, 0.0, 0]},
        {"name": "P6", "GetCoordCartesian": [12.0, 7.0, 0.0, 0]},
        {"name": "P7", "GetCoordCartesian": [0.0, 14.0, 0.0, 0]},
        {"name": "P8", "GetCoordCartesian": [6.0, 14.0, 0.0, 0]},
        {"name": "P9", "GetCoordCartesian": [12.0, 14.0, 0.0, 0]},
    ]
    supports = [{"point": row["name"], "restraint": [[True, True, True, False, False, False], 0]} for row in points]
    summary = {
        "stage_note": STAGE2D_NOTE,
        "model": {
            "filename": r"D:\16 Codex\02 PT PROJECT\1565-25 MICBP Tower -TYPICAL ULS.FDB",
            "name": "1565-25 MICBP Tower -TYPICAL ULS.FDB",
        },
        "materials": [{"name": "C40", "GetWeightAndMass": [25.0, 2.55, 0]}],
        "slab_area_objects": [
            {"name": "A1", "GetProperty": ["SLAB200", 0], "GetPoints": [4, ["P1", "P2", "P5", "P4"], 0]},
            {"name": "A2", "GetProperty": ["SLAB200", 0], "GetPoints": [4, ["P2", "P3", "P6", "P5"], 0]},
            {"name": "A3", "GetProperty": ["SLAB200", 0], "GetPoints": [4, ["P4", "P5", "P8", "P7"], 0]},
            {"name": "A4", "GetProperty": ["SLAB200", 0], "GetPoints": [4, ["P5", "P6", "P9", "P8"], 0]},
        ],
        "point_objects": points,
        "line_objects": [],
        "slab_properties": [{"name": "SLAB200", "GetSlab": [0, "C40", 200.0, 0]}],
        "load_patterns": [{"name": "DEAD"}, {"name": "SDL"}, {"name": "LIVE"}],
        "load_combinations": [{"name": "SVC"}],
        "area_loads": [{"area": "A1", "load_method": "GetLoadUniform", "data": [1, ["SDL"], [-1.5], 0]}],
        "support_points": supports,
        "openings": [{"name": "OPENING-MOCK-01", "source": "mock geometry"}],
    }
    geometry = normalize_safe_summary(summary)
    return Stage2DSafeReadResult(
        connected=True,
        safe_model_filename=geometry["model_filename"],
        summary=summary,
        geometry=geometry,
        safe_oapi_used=False,
        safe_oapi_mode="MOCK_READ_ONLY",
        warnings=geometry.get("warnings", []),
    )


def _read_openings_readonly(sap_model: Any, summary: dict[str, Any]) -> list[dict[str, Any]]:
    area_obj = getattr(sap_model, "AreaObj", None)
    rows: list[dict[str, Any]] = []
    for area in summary.get("slab_area_objects", []):
        name = str(area.get("name", "")).strip()
        if not name:
            continue
        call = try_call_oapi(area_obj, "GetOpening", name)
        if call["ok"] and _has_opening_payload(call["result"]):
            rows.append({"area": name, "method": "AreaObj.GetOpening", "data": call["result"]})
    return rows


def _point_coordinates(point_objects: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    points: dict[str, dict[str, float]] = {}
    for point in point_objects:
        name = str(point.get("name", "")).strip()
        coords = _numeric_values(point.get("GetCoordCartesian"))
        if name and len(coords) >= 2:
            points[name] = {"x": coords[0], "y": coords[1], "z": coords[2] if len(coords) >= 3 else 0.0}
    return points


def _area_polygons(area_objects: list[dict[str, Any]], points: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    areas: list[dict[str, Any]] = []
    for area in area_objects:
        point_names = _string_list(area.get("GetPoints"))
        polygon = [points[name] | {"point": name} for name in point_names if name in points]
        if polygon:
            areas.append(
                {
                    "name": area.get("name"),
                    "property": _first_string(area.get("GetProperty")),
                    "point_names": point_names,
                    "polygon": polygon,
                }
            )
    return areas


def _bounding_box(points: Any) -> dict[str, float] | None:
    pts = list(points)
    if not pts:
        return None
    xs = [float(point["x"]) for point in pts]
    ys = [float(point["y"]) for point in pts]
    return {"min_x": min(xs), "max_x": max(xs), "min_y": min(ys), "max_y": max(ys)}


def _detect_slab_thickness(slab_properties: list[dict[str, Any]]) -> dict[str, Any]:
    raw_candidates: list[float] = []
    valid_candidates: list[float] = []
    invalid_candidates: list[float] = []
    for prop in slab_properties:
        for key, value in prop.items():
            if key == "name":
                continue
            for number in _numeric_values(value):
                if number <= 0:
                    continue
                raw_candidates.append(number)
                thickness = _coerce_thickness_to_mm(number)
                if thickness is None:
                    invalid_candidates.append(number)
                else:
                    valid_candidates.append(thickness)
    if valid_candidates:
        # Use the most common/lowest realistic thickness rather than any large
        # internal SAFE numeric value that happens to sit in the same tuple.
        thickness = min(valid_candidates)
        return {
            "thickness_mm": thickness,
            "source": "SAFE",
            "raw_candidates": raw_candidates,
            "invalid_candidates": invalid_candidates,
            "warning": "",
        }
    warning = "No realistic SAFE slab thickness candidate within 100-1000 mm."
    return {
        "thickness_mm": None,
        "source": "Invalid",
        "raw_candidates": raw_candidates,
        "invalid_candidates": invalid_candidates,
        "warning": warning,
    }


def _coerce_thickness_to_mm(value: float) -> float | None:
    if MIN_VALID_THICKNESS_MM <= value <= MAX_VALID_THICKNESS_MM:
        return float(value)
    if 0.10 <= value <= 1.00:
        mm_value = value * 1000.0
        if MIN_VALID_THICKNESS_MM <= mm_value <= MAX_VALID_THICKNESS_MM:
            return mm_value
    return None


def _valid_thickness_or_none(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return _coerce_thickness_to_mm(number)


def _detect_concrete_density(materials: list[dict[str, Any]]) -> float | None:
    for material in materials:
        values = _numeric_values(material.get("GetWeightAndMass"))
        if values and 10 <= values[0] <= 35:
            return values[0]
    return None


def _numeric_values(value: Any) -> list[float]:
    if value is None:
        return []
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [float(value)]
    if isinstance(value, (list, tuple)):
        values: list[float] = []
        for item in value:
            values.extend(_numeric_values(item))
        return values
    return []


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        if value and all(isinstance(item, str) for item in value):
            return [str(item) for item in value]
        for item in value:
            found = _string_list(item)
            if found:
                return found
    return []


def _first_string(value: Any) -> str:
    values = _string_list(value)
    return values[0] if values else ""


def _has_opening_payload(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value not in (0, 0.0)
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple)):
        return any(_has_opening_payload(item) for item in value[:-1] if item is not None)
    return True

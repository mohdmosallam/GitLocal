"""Read basic model data from SAFE OAPI.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from safe_oapi.safe_connector import (
    STAGE1_NOTE,
    extract_string_list,
    json_safe,
    try_call_oapi,
)


def read_safe_model(sap_model: Any) -> dict[str, Any]:
    """Read the Stage 1 model summary from a live SapModel object."""

    summary: dict[str, Any] = {
        "stage_note": STAGE1_NOTE,
        "read_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": {},
        "materials": [],
        "slab_area_objects": [],
        "point_objects": [],
        "line_objects": [],
        "slab_properties": [],
        "load_patterns": [],
        "load_cases": [],
        "load_combinations": [],
        "area_loads": [],
        "point_loads": [],
        "support_points": [],
        "warnings": [],
    }

    summary["model"]["filename"] = _read_model_filename(sap_model)
    summary["model"]["name"] = Path(summary["model"]["filename"]).name if summary["model"]["filename"] else ""
    summary["model"]["present_units"] = _read_present_units(sap_model)
    summary["model"]["database_units"] = _read_database_units(sap_model)

    material_names = _get_name_list(_get_child(sap_model, "PropMaterial"))
    area_names = _get_name_list(_get_child(sap_model, "AreaObj"))
    point_names = _get_name_list(_get_child(sap_model, "PointObj"))
    line_names = _read_line_names(sap_model)
    slab_property_names = _read_slab_property_names(sap_model)
    load_pattern_names = _get_name_list(_get_child(sap_model, "LoadPatterns"))
    load_case_names = _read_load_case_names(sap_model)
    combo_names = _get_name_list(_get_child(sap_model, "RespCombo"))

    summary["materials"] = _read_materials(sap_model, material_names)
    summary["slab_area_objects"] = _read_area_objects(sap_model, area_names)
    summary["point_objects"] = _read_point_objects(sap_model, point_names)
    summary["line_objects"] = _read_line_objects(sap_model, line_names)
    summary["slab_properties"] = _read_slab_properties(sap_model, slab_property_names)
    summary["load_patterns"] = _read_load_patterns(sap_model, load_pattern_names)
    summary["load_cases"] = _read_load_cases(sap_model, load_case_names)
    summary["load_combinations"] = _read_load_combinations(sap_model, combo_names)
    summary["area_loads"] = _read_area_loads(sap_model, area_names)
    summary["point_loads"] = _read_point_loads(sap_model, point_names)
    summary["support_points"] = _read_support_points(sap_model, point_names)
    summary["counts"] = {
        "materials": len(summary["materials"]),
        "slab_area_objects": len(summary["slab_area_objects"]),
        "point_objects": len(summary["point_objects"]),
        "line_objects": len(summary["line_objects"]),
        "slab_properties": len(summary["slab_properties"]),
        "load_patterns": len(summary["load_patterns"]),
        "load_cases": len(summary["load_cases"]),
        "load_combinations": len(summary["load_combinations"]),
        "area_loads": len(summary["area_loads"]),
        "point_loads": len(summary["point_loads"]),
        "support_points": len(summary["support_points"]),
    }
    return summary


def _read_model_filename(sap_model: Any) -> str:
    call = try_call_oapi(sap_model, "GetModelFilename")
    result = call["result"]
    if isinstance(result, str):
        return result
    if isinstance(result, list):
        for value in result:
            if isinstance(value, str) and value:
                return value
    return ""


def _read_present_units(sap_model: Any) -> Any:
    call = try_call_oapi(sap_model, "GetPresentUnits")
    return call["result"] if call["ok"] else {"warning": call["error"]}


def _read_database_units(sap_model: Any) -> Any:
    call = try_call_oapi(sap_model, "GetDatabaseUnits")
    return call["result"] if call["ok"] else {"warning": call["error"]}


def _get_child(root: Any, dotted_name: str) -> Any:
    child = root
    for part in dotted_name.split("."):
        child = getattr(child, part, None)
        if child is None:
            return None
    return child


def _get_name_list(container: Any, methods: tuple[str, ...] = ("GetNameList",)) -> list[str]:
    if container is None:
        return []
    for method in methods:
        call = try_call_oapi(container, method)
        if call["ok"]:
            names = extract_string_list(call["result"])
            if names:
                return names
    return []


def _read_line_names(sap_model: Any) -> list[str]:
    names = _get_name_list(_get_child(sap_model, "LineObj"))
    if names:
        return names
    return _get_name_list(_get_child(sap_model, "FrameObj"))


def _read_slab_property_names(sap_model: Any) -> list[str]:
    prop_area = _get_child(sap_model, "PropArea")
    names = _get_name_list(prop_area, ("GetSlabNameList", "GetNameList"))
    return names


def _read_materials(sap_model: Any, names: list[str]) -> list[dict[str, Any]]:
    prop_material = _get_child(sap_model, "PropMaterial")
    materials: list[dict[str, Any]] = []
    for name in names:
        record: dict[str, Any] = {"name": name}
        for method in (
            "GetTypeOAPI",
            "GetWeightAndMass",
            "GetMPIsotropic",
            "GetOConcrete",
            "GetOSteel",
        ):
            call = try_call_oapi(prop_material, method, name)
            if call["ok"]:
                record[method] = call["result"]
        materials.append(record)
    return materials


def _read_area_objects(sap_model: Any, names: list[str]) -> list[dict[str, Any]]:
    area_obj = _get_child(sap_model, "AreaObj")
    rows: list[dict[str, Any]] = []
    for name in names:
        record: dict[str, Any] = {"name": name}
        for method in ("GetLabelFromName", "GetProperty", "GetPoints", "GetGUID"):
            call = try_call_oapi(area_obj, method, name)
            if call["ok"]:
                record[method] = call["result"]
        rows.append(record)
    return rows


def _read_point_objects(sap_model: Any, names: list[str]) -> list[dict[str, Any]]:
    point_obj = _get_child(sap_model, "PointObj")
    rows: list[dict[str, Any]] = []
    for name in names:
        record: dict[str, Any] = {"name": name}
        for method in ("GetCoordCartesian", "GetLabelFromName", "GetGUID"):
            call = try_call_oapi(point_obj, method, name)
            if call["ok"]:
                record[method] = call["result"]
        rows.append(record)
    return rows


def _read_line_objects(sap_model: Any, names: list[str]) -> list[dict[str, Any]]:
    line_obj = _get_child(sap_model, "LineObj") or _get_child(sap_model, "FrameObj")
    rows: list[dict[str, Any]] = []
    for name in names:
        record: dict[str, Any] = {"name": name}
        for method in ("GetLabelFromName", "GetProperty", "GetPoints", "GetGUID"):
            call = try_call_oapi(line_obj, method, name)
            if call["ok"]:
                record[method] = call["result"]
        rows.append(record)
    return rows


def _read_slab_properties(sap_model: Any, names: list[str]) -> list[dict[str, Any]]:
    prop_area = _get_child(sap_model, "PropArea")
    rows: list[dict[str, Any]] = []
    for name in names:
        record: dict[str, Any] = {"name": name}
        for method in ("GetSlab", "GetShell", "GetDeck", "GetWall"):
            call = try_call_oapi(prop_area, method, name)
            if call["ok"]:
                record[method] = call["result"]
        rows.append(record)
    return rows


def _read_load_patterns(sap_model: Any, names: list[str]) -> list[dict[str, Any]]:
    load_patterns = _get_child(sap_model, "LoadPatterns")
    rows: list[dict[str, Any]] = []
    for name in names:
        record: dict[str, Any] = {"name": name}
        for method in ("GetLoadType", "GetSelfWTMultiplier", "GetAutoSeismicCode", "GetAutoWindCode"):
            call = try_call_oapi(load_patterns, method, name)
            if call["ok"]:
                record[method] = call["result"]
        rows.append(record)
    return rows


def _read_load_case_names(sap_model: Any) -> list[str]:
    names = _get_name_list(_get_child(sap_model, "LoadCases"))
    if names:
        return names
    static_linear = _get_child(sap_model, "LoadCases.StaticLinear")
    return _get_name_list(static_linear)


def _read_load_cases(sap_model: Any, names: list[str]) -> list[dict[str, Any]]:
    load_cases = _get_child(sap_model, "LoadCases")
    static_linear = _get_child(sap_model, "LoadCases.StaticLinear")
    rows: list[dict[str, Any]] = []
    for name in names:
        record: dict[str, Any] = {"name": name}
        for target, method in (
            (load_cases, "GetTypeOAPI"),
            (static_linear, "GetLoads"),
            (static_linear, "GetInitialCase"),
        ):
            call = try_call_oapi(target, method, name)
            if call["ok"]:
                record[method] = call["result"]
        rows.append(record)
    return rows


def _read_load_combinations(sap_model: Any, names: list[str]) -> list[dict[str, Any]]:
    resp_combo = _get_child(sap_model, "RespCombo")
    rows: list[dict[str, Any]] = []
    for name in names:
        record: dict[str, Any] = {"name": name}
        for method in ("GetTypeCombo", "GetCaseList"):
            call = try_call_oapi(resp_combo, method, name)
            if call["ok"]:
                record[method] = call["result"]
        rows.append(record)
    return rows


def _read_area_loads(sap_model: Any, area_names: list[str]) -> list[dict[str, Any]]:
    area_obj = _get_child(sap_model, "AreaObj")
    rows: list[dict[str, Any]] = []
    for area in area_names:
        for method in ("GetLoadUniform", "GetLoadSurfacePressure", "GetLoadWindPressure"):
            call = try_call_oapi(area_obj, method, area)
            if call["ok"] and _has_payload(call["result"]):
                rows.append({"area": area, "load_method": method, "data": call["result"]})
    return rows


def _read_point_loads(sap_model: Any, point_names: list[str]) -> list[dict[str, Any]]:
    point_obj = _get_child(sap_model, "PointObj")
    rows: list[dict[str, Any]] = []
    for point in point_names:
        for method in ("GetLoadForce", "GetLoadDispl"):
            call = try_call_oapi(point_obj, method, point)
            if call["ok"] and _has_payload(call["result"]):
                rows.append({"point": point, "load_method": method, "data": call["result"]})
    return rows


def _read_support_points(sap_model: Any, point_names: list[str]) -> list[dict[str, Any]]:
    point_obj = _get_child(sap_model, "PointObj")
    rows: list[dict[str, Any]] = []
    for point in point_names:
        call = try_call_oapi(point_obj, "GetRestraint", point)
        if call["ok"]:
            data = json_safe(call["result"])
            restraint_values = _extract_bool_list(data)
            if any(restraint_values):
                rows.append({"point": point, "restraint": data})
    return rows


def _has_payload(result: Any) -> bool:
    if result is None:
        return False
    if isinstance(result, list):
        return any(_has_payload(item) for item in result)
    if isinstance(result, (str, float)):
        return bool(result)
    if isinstance(result, int):
        return result not in (0,)
    return True


def _extract_bool_list(value: Any) -> list[bool]:
    if isinstance(value, bool):
        return [value]
    if isinstance(value, list):
        found: list[bool] = []
        for item in value:
            found.extend(_extract_bool_list(item))
        return found
    return []

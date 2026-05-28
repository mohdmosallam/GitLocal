"""Create/reuse the Stage 1 equivalent PT test load pattern.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from safe_oapi.safe_connector import extract_string_list, get_return_code, try_call_oapi


TEST_LOAD_PATTERN = "PT_EQ_STAGE1_TEST"
DEFAULT_DUMMY_UPWARD_KN_M2 = 0.1
LOAD_PATTERN_TYPE_OTHER = 8
ITEM_TYPE_OBJECT = 0


def create_or_replace_stage1_test_load(
    sap_model: Any,
    area_names: list[str] | None = None,
    pattern_name: str = TEST_LOAD_PATTERN,
    dummy_upward_kn_m2: float = DEFAULT_DUMMY_UPWARD_KN_M2,
    prefer_selected_areas: bool = True,
) -> dict[str, Any]:
    """Create/reuse only the Stage 1 test pattern and apply a tiny area load."""

    summary: dict[str, Any] = {
        "pattern_name": pattern_name,
        "dummy_upward_kn_m2": dummy_upward_kn_m2,
        "safe_action": (
            "Only Stage 1 test data named PT_EQ_STAGE1_TEST was targeted: "
            "test load pattern, same-named static load case, and test area loads."
        ),
        "test_only": True,
        "model_unlocked_for_stage1_write": False,
        "created_or_reused_pattern": False,
        "pattern_action": "",
        "analysis_case_created_or_updated": False,
        "cleared_existing_stage1_loads": False,
        "target_selection_mode": "",
        "candidate_area_count": 0,
        "target_area_count": 0,
        "target_areas": [],
        "applied_load_count": 0,
        "confirmed_load_count": 0,
        "applied_loads": [],
        "area_assignment_diagnostics": [],
        "api_calls": [],
        "warnings": [],
        "written_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    _unlock_model_for_stage1_write(sap_model, summary)
    pattern_ok = _create_or_reuse_load_pattern(sap_model, pattern_name, summary)
    _ensure_stage1_static_case(sap_model, pattern_name, summary)

    area_names = area_names or _get_area_names(sap_model, summary)
    valid_areas = _get_loadable_area_names(sap_model, area_names, summary)
    selected = _get_selected_area_names(sap_model, summary) if prefer_selected_areas else []
    selected_valid = [name for name in selected if name in valid_areas]
    target_areas = selected_valid or valid_areas
    summary["candidate_area_count"] = len(area_names)
    summary["target_selection_mode"] = (
        "selected valid slab/area objects" if selected_valid else "all valid slab/area objects"
    )
    summary["target_areas"] = list(target_areas)
    summary["target_area_count"] = len(target_areas)

    _clear_existing_stage1_area_loads(sap_model, area_names, pattern_name, summary)

    if not pattern_ok:
        summary["warnings"].append("Skipped dummy load assignment because PT_EQ_STAGE1_TEST was not available.")
        return summary
    if not target_areas:
        summary["warnings"].append("No valid slab/area objects were available for dummy load assignment.")
        return summary

    for area in target_areas:
        applied = _apply_uniform_upward_area_load(
            sap_model,
            area_name=area,
            pattern_name=pattern_name,
            dummy_upward_kn_m2=dummy_upward_kn_m2,
        )
        if applied["ok"]:
            summary["applied_load_count"] += 1
            if applied.get("verified"):
                summary["confirmed_load_count"] += 1
            if len(summary["applied_loads"]) < 25:
                summary["applied_loads"].append(applied)
        elif len(summary["area_assignment_diagnostics"]) < 50:
            summary["area_assignment_diagnostics"].append(applied)

    if summary["applied_load_count"] == 0:
        summary["warnings"].append(
            "No area load assignment returned success. Review area_assignment_diagnostics for exact SAFE calls."
        )
    elif summary["confirmed_load_count"] == 0:
        summary["warnings"].append(
            "Area load assignments returned success, but GetLoadUniform did not confirm them. "
            "Review SAFE model if confirmation is required by office QA."
        )

    return summary


def _unlock_model_for_stage1_write(sap_model: Any, summary: dict[str, Any]) -> None:
    call = try_call_oapi(sap_model, "SetModelIsLocked", False)
    _record_api_call(
        summary,
        "unlock_model",
        "SapModel.SetModelIsLocked(False)",
        (),
        call,
    )
    if call["ok"]:
        summary["model_unlocked_for_stage1_write"] = True
    else:
        summary["warnings"].append(
            f"Could not explicitly unlock SAFE model before Stage 1 write: {call['error']}"
        )


def _create_or_reuse_load_pattern(sap_model: Any, pattern_name: str, summary: dict[str, Any]) -> bool:
    load_patterns = getattr(sap_model, "LoadPatterns", None)
    existing_names = extract_string_list(try_call_oapi(load_patterns, "GetNameList")["result"])

    if pattern_name in existing_names:
        summary["created_or_reused_pattern"] = True
        summary["pattern_action"] = "reused_existing_pattern"
        _record_api_call(
            summary,
            "add_load_pattern",
            "SapModel.LoadPatterns.GetNameList()",
            (),
            {"ok": True, "result": f"{pattern_name} already exists", "return_code": 0, "error": None},
        )
        return True

    attempts = (
        ("SapModel.LoadPatterns.Add(Name, eLoadPatternType.Other=8, SelfWTMultiplier=0.0, AddAnalysisCase=True)", (pattern_name, LOAD_PATTERN_TYPE_OTHER, 0.0, True)),
        ("SapModel.LoadPatterns.Add(Name, eLoadPatternType.Other=8, SelfWTMultiplier=0.0)", (pattern_name, LOAD_PATTERN_TYPE_OTHER, 0.0)),
        ("SapModel.LoadPatterns.Add(Name, eLoadPatternType.Other=8)", (pattern_name, LOAD_PATTERN_TYPE_OTHER)),
    )
    for signature, args in attempts:
        call = try_call_oapi(load_patterns, "Add", *args)
        _record_api_call(summary, "add_load_pattern", signature, args, call)
        if call["ok"]:
            summary["created_or_reused_pattern"] = True
            summary["pattern_action"] = "created_new_pattern"
            return True

    summary["warnings"].append(
        "Could not create PT_EQ_STAGE1_TEST load pattern with supported SAFE OAPI signatures."
    )
    return False


def _ensure_stage1_static_case(sap_model: Any, pattern_name: str, summary: dict[str, Any]) -> None:
    static_linear = getattr(getattr(sap_model, "LoadCases", None), "StaticLinear", None)
    if static_linear is None:
        summary["warnings"].append("SapModel.LoadCases.StaticLinear is not available; result case may not exist.")
        return

    set_case = try_call_oapi(static_linear, "SetCase", pattern_name)
    _record_api_call(
        summary,
        "create_or_update_test_case",
        "SapModel.LoadCases.StaticLinear.SetCase(PT_EQ_STAGE1_TEST)",
        (pattern_name,),
        set_case,
    )

    load_attempts = (
        (
            "SapModel.LoadCases.StaticLinear.SetLoads(Name, NumberLoads, LoadType[], LoadName[], SF[])",
            (pattern_name, 1, ["Load"], [pattern_name], [1.0]),
        ),
        (
            "SapModel.LoadCases.StaticLinear.SetLoads(Name, NumberLoads, LoadType[], LoadName[], SF[], TimeFactor[], ArrivalTime[], CoordSys[], Angles[])",
            (pattern_name, 1, ["Load"], [pattern_name], [1.0], [1.0], [0.0], ["Global"], [0.0]),
        ),
    )
    set_loads_ok = False
    for signature, args in load_attempts:
        call = try_call_oapi(static_linear, "SetLoads", *args)
        _record_api_call(summary, "create_or_update_test_case", signature, args, call)
        if call["ok"]:
            set_loads_ok = True
            break

    summary["analysis_case_created_or_updated"] = bool(set_case["ok"] and set_loads_ok)
    if not summary["analysis_case_created_or_updated"]:
        summary["warnings"].append(
            "Could not confirm same-named PT_EQ_STAGE1_TEST static load case. "
            "Analysis may still run existing cases only."
        )


def _clear_existing_stage1_area_loads(
    sap_model: Any,
    area_names: list[str],
    pattern_name: str,
    summary: dict[str, Any],
) -> None:
    area_obj = getattr(sap_model, "AreaObj", None)
    cleared_any = False
    for area in area_names:
        for method in ("DeleteLoadUniform", "DeleteLoadSurfacePressure"):
            call = try_call_oapi(area_obj, method, area, pattern_name)
            if call["ok"]:
                cleared_any = True
    summary["cleared_existing_stage1_loads"] = cleared_any
    _record_api_call(
        summary,
        "clear_existing_stage1_area_loads",
        "SapModel.AreaObj.DeleteLoadUniform/DeleteLoadSurfacePressure(Name, PT_EQ_STAGE1_TEST)",
        ("<each candidate area>", pattern_name),
        {"ok": True, "result": f"cleared_any={cleared_any}", "return_code": 0, "error": None},
    )


def _apply_uniform_upward_area_load(
    sap_model: Any,
    area_name: str,
    pattern_name: str,
    dummy_upward_kn_m2: float,
) -> dict[str, Any]:
    area_obj = getattr(sap_model, "AreaObj", None)
    value_gravity_upward = -abs(float(dummy_upward_kn_m2))
    value_global_z_upward = abs(float(dummy_upward_kn_m2))
    attempts = (
        {
            "signature": "SapModel.AreaObj.SetLoadUniform(Name, LoadPat, Value=-0.1, Dir=10 Gravity, Replace=True, CSys=Global, ItemType=0 Object)",
            "args": (area_name, pattern_name, value_gravity_upward, 10, True, "Global", ITEM_TYPE_OBJECT),
            "value": value_gravity_upward,
            "direction": "Gravity direction, negative value intended upward",
        },
        {
            "signature": "SapModel.AreaObj.SetLoadUniform(Name, LoadPat, Value=+0.1, Dir=6 Global Z, Replace=True, CSys=Global, ItemType=0 Object)",
            "args": (area_name, pattern_name, value_global_z_upward, 6, True, "Global", ITEM_TYPE_OBJECT),
            "value": value_global_z_upward,
            "direction": "Global Z direction, positive value intended upward",
        },
        {
            "signature": "SapModel.AreaObj.SetLoadUniform(Name, LoadPat, Value=+0.1, Dir=3 Local 3, Replace=True, CSys=Local, ItemType=0 Object)",
            "args": (area_name, pattern_name, value_global_z_upward, 3, True, "Local", ITEM_TYPE_OBJECT),
            "value": value_global_z_upward,
            "direction": "Local 3 direction fallback",
        },
        {
            "signature": "SapModel.AreaObj.SetLoadUniform(Name, LoadPat, Value=-0.1, Dir=10 Gravity, Replace=True, CSys=Global)",
            "args": (area_name, pattern_name, value_gravity_upward, 10, True, "Global"),
            "value": value_gravity_upward,
            "direction": "Gravity direction, negative value intended upward",
        },
    )
    errors: list[str] = []
    api_attempts: list[dict[str, Any]] = []
    for attempt in attempts:
        try:
            result = getattr(area_obj, "SetLoadUniform")(*attempt["args"])
            ret = get_return_code(result)
            call_record = {
                "signature": attempt["signature"],
                "args": _safe_args(attempt["args"]),
                "return_code": ret,
                "ok": ret in (None, 0),
                "error": None,
            }
            api_attempts.append(call_record)
            if ret in (None, 0):
                verified = _verify_area_load(area_obj, area_name, pattern_name)
                return {
                    "ok": True,
                    "verified": verified["ok"],
                    "area": area_name,
                    "pattern": pattern_name,
                    "value": attempt["value"],
                    "unit": "kN/m2 expected from project input",
                    "direction_note": attempt["direction"],
                    "signature": attempt["signature"],
                    "api_attempts": api_attempts,
                    "verification": verified,
                    "test_only": True,
                }
            errors.append(f"{attempt['signature']} returned {ret}")
        except Exception as exc:
            api_attempts.append(
                {
                    "signature": attempt["signature"],
                    "args": _safe_args(attempt["args"]),
                    "return_code": None,
                    "ok": False,
                    "error": str(exc),
                }
            )
            errors.append(f"{attempt['signature']}: {exc}")

    return {
        "ok": False,
        "verified": False,
        "area": area_name,
        "pattern": pattern_name,
        "api_attempts": api_attempts,
        "error": " | ".join(errors),
    }


def _verify_area_load(area_obj: Any, area_name: str, pattern_name: str) -> dict[str, Any]:
    call = try_call_oapi(area_obj, "GetLoadUniform", area_name)
    result = call["result"]
    found = _result_contains_pattern(result, pattern_name)
    return {
        "ok": bool(call["ok"] and found),
        "call": "SapModel.AreaObj.GetLoadUniform(Name)",
        "return_code": call["return_code"],
        "error": call["error"],
        "pattern_found": found,
    }


def _get_area_names(sap_model: Any, summary: dict[str, Any]) -> list[str]:
    area_obj = getattr(sap_model, "AreaObj", None)
    call = try_call_oapi(area_obj, "GetNameList")
    _record_api_call(summary, "read_area_names", "SapModel.AreaObj.GetNameList()", (), call)
    return extract_string_list(call["result"]) if call["ok"] else []


def _get_loadable_area_names(
    sap_model: Any,
    area_names: list[str],
    summary: dict[str, Any],
) -> list[str]:
    area_obj = getattr(sap_model, "AreaObj", None)
    loadable: list[str] = []
    skipped: list[str] = []
    for area in area_names:
        property_call = try_call_oapi(area_obj, "GetProperty", area)
        prop_name = _first_string(property_call["result"])
        opening_call = try_call_oapi(area_obj, "GetOpening", area)
        is_opening = _first_bool(opening_call["result"])
        if property_call["ok"] and prop_name and prop_name.lower() not in {"none", "null"} and not is_opening:
            loadable.append(area)
        elif len(skipped) < 25:
            skipped.append(
                f"{area}: property={prop_name or '<not read>'}, opening={is_opening}, "
                f"property_call_ok={property_call['ok']}"
            )

    if skipped:
        summary["warnings"].append(
            f"Skipped {len(area_names) - len(loadable)} area objects before load assignment. "
            f"Sample skipped: {skipped}"
        )
    return loadable


def _get_selected_area_names(sap_model: Any, summary: dict[str, Any]) -> list[str]:
    select_obj = getattr(sap_model, "SelectObj", None)
    call = try_call_oapi(select_obj, "GetSelected")
    _record_api_call(summary, "read_selected_objects", "SapModel.SelectObj.GetSelected()", (), call)
    if not call["ok"]:
        return []
    result = call["result"]
    if not isinstance(result, list):
        return []

    arrays = [item for item in result if isinstance(item, list)]
    if len(arrays) < 2:
        return []
    object_types = arrays[0]
    object_names = arrays[1]
    selected: list[str] = []
    for object_type, object_name in zip(object_types, object_names):
        if str(object_type).lower() in {"5", "area", "areaobj", "area object"}:
            selected.append(str(object_name))
    return selected


def _record_api_call(
    summary: dict[str, Any],
    action: str,
    signature: str,
    args: tuple[Any, ...],
    call: dict[str, Any],
) -> None:
    calls = summary.setdefault("api_calls", [])
    if len(calls) >= 250:
        return
    calls.append(
        {
            "action": action,
            "signature": signature,
            "args": _safe_args(args),
            "ok": call.get("ok"),
            "return_code": call.get("return_code"),
            "error": call.get("error"),
            "result": call.get("result"),
        }
    )


def _safe_args(args: tuple[Any, ...]) -> list[Any]:
    safe: list[Any] = []
    for arg in args:
        if isinstance(arg, (str, int, float, bool)) or arg is None:
            safe.append(arg)
        elif isinstance(arg, list):
            safe.append([_safe_args((item,))[0] for item in arg])
        else:
            safe.append(str(arg))
    return safe


def _result_contains_pattern(result: Any, pattern_name: str) -> bool:
    if isinstance(result, str):
        return result == pattern_name
    if isinstance(result, list):
        return any(_result_contains_pattern(item, pattern_name) for item in result)
    return False


def _first_string(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        for item in value:
            found = _first_string(item)
            if found:
                return found
    return ""


def _first_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, list):
        for item in value:
            if _first_bool(item):
                return True
    return False

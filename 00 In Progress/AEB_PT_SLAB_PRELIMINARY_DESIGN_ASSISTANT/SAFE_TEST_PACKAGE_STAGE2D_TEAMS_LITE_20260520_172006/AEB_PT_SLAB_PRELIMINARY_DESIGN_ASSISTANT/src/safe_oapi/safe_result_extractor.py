"""Extract basic Stage 1 results from SAFE OAPI.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from safe_oapi.safe_connector import extract_string_list, try_call_oapi


def extract_basic_results(
    sap_model: Any,
    preferred_case: str = "PT_EQ_STAGE1_TEST",
) -> dict[str, Any]:
    """Extract joint displacements, support reactions, and area forces where available."""

    results: dict[str, Any] = {
        "stage_note": "Stage 1 proof-of-concept only. No PT design has been performed.",
        "extracted_at_utc": datetime.now(timezone.utc).isoformat(),
        "selected_case": "",
        "selected_output_type": "",
        "joint_displacements": [],
        "support_reactions": [],
        "slab_forces": [],
        "warnings": [],
        "api_calls": [],
        "raw": {},
    }

    case_info = _choose_output_case_or_combo(sap_model, preferred_case)
    results["selected_case"] = case_info["name"]
    results["selected_output_type"] = case_info["type"]
    if case_info["name"]:
        _select_case_or_combo_for_output(sap_model, case_info, results)
    else:
        results["warnings"].append("No load case or combination was available for result output selection.")

    result_obj = getattr(sap_model, "Results", None)

    joint_call = _try_result_calls(result_obj, "JointDispl", _joint_displ_fields())
    results["joint_displacements"] = joint_call["rows"]
    results["raw"]["JointDispl"] = joint_call["raw_call"]
    results["api_calls"].extend(joint_call["api_calls"])
    if not joint_call["rows"]:
        results["warnings"].append("Joint displacement extraction returned zero rows.")

    reaction_call = _try_result_calls(result_obj, "JointReact", _joint_react_fields())
    results["support_reactions"] = reaction_call["rows"]
    results["raw"]["JointReact"] = reaction_call["raw_call"]
    results["api_calls"].extend(reaction_call["api_calls"])
    if not reaction_call["rows"]:
        results["warnings"].append("Support reaction extraction returned zero rows.")

    area_call = _try_result_calls(result_obj, "AreaForceShell", _area_force_fields())
    results["slab_forces"] = area_call["rows"]
    results["raw"]["AreaForceShell"] = area_call["raw_call"]
    results["api_calls"].extend(area_call["api_calls"])
    if not area_call["rows"]:
        results["warnings"].append("Slab/area force extraction returned zero rows.")

    return results


def _choose_output_case_or_combo(sap_model: Any, preferred_case: str) -> dict[str, str]:
    load_case_names = _read_load_case_names(sap_model)
    combo_names = extract_string_list(
        try_call_oapi(getattr(sap_model, "RespCombo", None), "GetNameList")["result"]
    )
    if preferred_case in load_case_names:
        return {"name": preferred_case, "type": "case"}
    if preferred_case in combo_names:
        return {"name": preferred_case, "type": "combo"}
    if load_case_names:
        return {"name": load_case_names[0], "type": "case"}
    if combo_names:
        return {"name": combo_names[0], "type": "combo"}
    return {"name": "", "type": ""}


def _read_load_case_names(sap_model: Any) -> list[str]:
    names = extract_string_list(try_call_oapi(getattr(sap_model, "LoadCases", None), "GetNameList")["result"])
    if names:
        return names
    static_linear = getattr(getattr(sap_model, "LoadCases", None), "StaticLinear", None)
    return extract_string_list(try_call_oapi(static_linear, "GetNameList")["result"])


def _select_case_or_combo_for_output(
    sap_model: Any,
    case_info: dict[str, str],
    results: dict[str, Any],
) -> None:
    setup = getattr(getattr(sap_model, "Results", None), "Setup", None)
    deselect = try_call_oapi(setup, "DeselectAllCasesAndCombosForOutput")
    _record_api_call(
        results,
        "select_output",
        "SapModel.Results.Setup.DeselectAllCasesAndCombosForOutput()",
        (),
        deselect,
    )

    if case_info["type"] == "combo":
        select = try_call_oapi(setup, "SetComboSelectedForOutput", case_info["name"])
        signature = "SapModel.Results.Setup.SetComboSelectedForOutput(Name)"
    else:
        select = try_call_oapi(setup, "SetCaseSelectedForOutput", case_info["name"])
        signature = "SapModel.Results.Setup.SetCaseSelectedForOutput(Name)"

    _record_api_call(results, "select_output", signature, (case_info["name"],), select)
    if not deselect["ok"]:
        results["warnings"].append(f"Could not clear previous output selection: {deselect['error']}")
    if not select["ok"]:
        results["warnings"].append(
            f"Could not select output {case_info['type']} {case_info['name']}: {select['error']}"
        )


def _try_result_calls(result_obj: Any, method_name: str, fields: list[str]) -> dict[str, Any]:
    attempts = (
        ("Name='ALL', ItemTypeElm=2 GroupElm", ("ALL", 2)),
        ("Name='', ItemTypeElm=2 GroupElm", ("", 2)),
        ("Name='', ItemTypeElm=0 ObjectElm", ("", 0)),
        ("No arguments", ()),
    )
    best_rows: list[dict[str, Any]] = []
    best_raw: dict[str, Any] = {}
    api_calls: list[dict[str, Any]] = []
    for label, args in attempts:
        call = try_call_oapi(result_obj, method_name, *args)
        rows = _parse_csi_result_table(call["result"], fields) if call["ok"] else []
        raw_count = _read_number_results(call["result"])
        api_record = {
            "action": "extract_results",
            "signature": f"SapModel.Results.{method_name}({label})",
            "args": list(args),
            "ok": call["ok"],
            "return_code": call["return_code"],
            "error": call["error"],
            "row_count": len(rows),
            "number_results": raw_count,
        }
        api_calls.append(api_record)
        if rows:
            return {"rows": rows, "raw_call": call, "api_calls": api_calls}
        if not best_raw:
            best_raw = call
            best_rows = rows
    return {"rows": best_rows, "raw_call": best_raw, "api_calls": api_calls}


def _parse_csi_result_table(result: Any, fields: list[str]) -> list[dict[str, Any]]:
    if not isinstance(result, list):
        return []

    values = list(result)
    if values and isinstance(values[-1], int):
        values = values[:-1]
    if values and isinstance(values[0], int):
        values = values[1:]

    arrays = [value for value in values if isinstance(value, list)]
    if not arrays:
        return []

    row_count = min(len(value) for value in arrays)
    if row_count == 0:
        return []

    usable_fields = fields[: len(arrays)]
    rows: list[dict[str, Any]] = []
    for idx in range(row_count):
        row = {field: arrays[col][idx] for col, field in enumerate(usable_fields)}
        rows.append(row)
    return rows


def _read_number_results(result: Any) -> Any:
    if isinstance(result, list) and result and isinstance(result[0], int):
        return result[0]
    return None


def _record_api_call(
    results: dict[str, Any],
    action: str,
    signature: str,
    args: tuple[Any, ...],
    call: dict[str, Any],
) -> None:
    results.setdefault("api_calls", []).append(
        {
            "action": action,
            "signature": signature,
            "args": list(args),
            "ok": call.get("ok"),
            "return_code": call.get("return_code"),
            "error": call.get("error"),
        }
    )


def _joint_displ_fields() -> list[str]:
    return ["Obj", "Elm", "LoadCase", "StepType", "StepNum", "U1", "U2", "U3", "R1", "R2", "R3"]


def _joint_react_fields() -> list[str]:
    return ["Obj", "Elm", "LoadCase", "StepType", "StepNum", "F1", "F2", "F3", "M1", "M2", "M3"]


def _area_force_fields() -> list[str]:
    return [
        "Obj",
        "Elm",
        "PointElm",
        "LoadCase",
        "StepType",
        "StepNum",
        "F11",
        "F22",
        "F12",
        "FMax",
        "FMin",
        "FAngle",
        "FVM",
        "M11",
        "M22",
        "M12",
        "MMax",
        "MMin",
        "MAngle",
        "V13",
        "V23",
        "VMax",
        "VAngle",
    ]

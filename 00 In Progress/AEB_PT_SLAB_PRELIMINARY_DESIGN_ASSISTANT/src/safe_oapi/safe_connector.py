"""SAFE OAPI live connector for Stage 1.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


SAFE_PROG_ID = "CSI.SAFE.API.ETABSObject"
HELPER_PROG_ID = "CSiAPIv1.Helper"
STAGE1_NOTE = "Stage 1 proof-of-concept only. No PT design has been performed."


class SafeConnectionError(RuntimeError):
    """Raised when a live SAFE OAPI connection cannot be established."""


@dataclass
class SafeConnection:
    """Holds the attached SAFE COM object and SapModel handle."""

    safe_object: Any
    sap_model: Any
    prog_id: str = SAFE_PROG_ID
    helper_prog_id: str = HELPER_PROG_ID
    attach_method: str = ""
    connected_at_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    messages: list[str] = field(default_factory=list)

    def get_model_filename(self) -> str:
        result = call_oapi(self.sap_model, "GetModelFilename")
        if isinstance(result, tuple):
            strings = [value for value in result if isinstance(value, str)]
            return strings[0] if strings else ""
        return result if isinstance(result, str) else ""

    def get_present_units(self) -> Any:
        if hasattr(self.sap_model, "GetPresentUnits"):
            return call_oapi(self.sap_model, "GetPresentUnits")
        return None


def attach_to_running_safe(
    prog_id: str = SAFE_PROG_ID,
    helper_prog_id: str = HELPER_PROG_ID,
) -> SafeConnection:
    """Attach to the currently running SAFE model.

    The primary route uses the unified CSI helper, as requested:
    CSiAPIv1.Helper -> GetObject("CSI.SAFE.API.ETABSObject").
    A GetActiveObject fallback is kept for diagnostic resilience only.
    """

    try:
        import comtypes.client  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on office machine
        raise SafeConnectionError(
            "Python package 'comtypes' is required to attach to SAFE OAPI."
        ) from exc

    errors: list[str] = []

    try:
        helper = comtypes.client.CreateObject(helper_prog_id)
        helper = _query_csi_helper_interface(helper)
        safe_object = helper.GetObject(prog_id)
        sap_model = getattr(safe_object, "SapModel", None)
        if sap_model is None:
            raise SafeConnectionError("Attached SAFE object has no SapModel handle.")
        return SafeConnection(
            safe_object=safe_object,
            sap_model=sap_model,
            prog_id=prog_id,
            helper_prog_id=helper_prog_id,
            attach_method=f"{helper_prog_id}.GetObject({prog_id})",
            messages=[STAGE1_NOTE],
        )
    except Exception as exc:  # pragma: no cover - depends on office machine
        errors.append(f"Helper attach failed: {exc}")

    try:
        safe_object = comtypes.client.GetActiveObject(prog_id)
        sap_model = getattr(safe_object, "SapModel", None)
        if sap_model is None:
            raise SafeConnectionError("Active SAFE object has no SapModel handle.")
        return SafeConnection(
            safe_object=safe_object,
            sap_model=sap_model,
            prog_id=prog_id,
            helper_prog_id=helper_prog_id,
            attach_method=f"GetActiveObject({prog_id})",
            messages=[STAGE1_NOTE, *errors],
        )
    except Exception as exc:  # pragma: no cover - depends on office machine
        errors.append(f"GetActiveObject attach failed: {exc}")

    raise SafeConnectionError(
        "Could not attach to a currently running SAFE model. "
        "Open the target .FDB in SAFE first, then rerun Stage 1. "
        + " | ".join(errors)
    )


def _query_csi_helper_interface(helper: Any) -> Any:
    """Best-effort QueryInterface for the CSI helper without hard failing."""

    try:  # pragma: no cover - generated COM modules exist only on SAFE machine
        import comtypes.gen.CSiAPIv1 as CSiAPIv1  # type: ignore

        return helper.QueryInterface(CSiAPIv1.cHelper)
    except Exception:
        return helper


def call_oapi(obj: Any, method_name: str, *args: Any) -> Any:
    """Call an OAPI method and raise if the CSI return code indicates failure."""

    method = getattr(obj, method_name)
    result = method(*args)
    ret = get_return_code(result)
    if ret not in (None, 0):
        raise RuntimeError(f"OAPI call {method_name} failed with return code {ret}.")
    return result


def try_call_oapi(obj: Any, method_name: str, *args: Any) -> dict[str, Any]:
    """Non-throwing OAPI call wrapper used by readers/exporters."""

    if obj is None or not hasattr(obj, method_name):
        return {
            "ok": False,
            "method": method_name,
            "result": None,
            "return_code": None,
            "error": "Method not available",
        }
    try:
        result = getattr(obj, method_name)(*args)
        ret = get_return_code(result)
        return {
            "ok": ret in (None, 0),
            "method": method_name,
            "result": json_safe(result),
            "return_code": ret,
            "error": None if ret in (None, 0) else f"Return code {ret}",
        }
    except Exception as exc:
        return {
            "ok": False,
            "method": method_name,
            "result": None,
            "return_code": None,
            "error": str(exc),
        }


def get_return_code(result: Any) -> int | None:
    """Infer a CSI return code from common comtypes return shapes."""

    if isinstance(result, bool):
        return None
    if isinstance(result, int):
        return result
    if isinstance(result, tuple) and result:
        first = result[0]
        last = result[-1]
        if isinstance(last, int) and not isinstance(last, bool) and last in range(-1000, 1001):
            return last
        if isinstance(first, int) and not isinstance(first, bool) and first in range(-1000, 1001):
            if len(result) == 1 or first == 0:
                return first
    return None


def extract_string_list(result: Any) -> list[str]:
    """Extract the first string-array-like value from a CSI result tuple."""

    result = _unwrap_json_safe(result)
    if isinstance(result, str):
        return [result]
    if isinstance(result, (list, tuple)) and result and all(
        isinstance(item, str) for item in result
    ):
        return list(result)
    if isinstance(result, (list, tuple)):
        for item in result:
            names = extract_string_list(item)
            if names:
                return names
    return []


def json_safe(value: Any) -> Any:
    """Convert COM/Python objects into JSON-friendly values."""

    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if hasattr(value, "tolist"):
        return json_safe(value.tolist())
    return str(value)


def _unwrap_json_safe(value: Any) -> Any:
    if isinstance(value, dict) and "result" in value:
        return value["result"]
    return value

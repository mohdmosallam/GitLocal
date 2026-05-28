"""Run SAFE analysis through OAPI.

Stage 1 proof-of-concept only. No PT design has been performed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from safe_oapi.safe_connector import try_call_oapi


def run_safe_analysis(sap_model: Any, stage1_case_name: str = "PT_EQ_STAGE1_TEST") -> dict[str, Any]:
    """Run analysis and return a compact execution summary."""

    analyze = getattr(sap_model, "Analyze", None)
    started_at = datetime.now(timezone.utc).isoformat()
    api_calls: list[dict[str, Any]] = []

    set_flag = try_call_oapi(analyze, "SetRunCaseFlag", stage1_case_name, True)
    api_calls.append(
        {
            "action": "select_stage1_case_for_analysis",
            "signature": "SapModel.Analyze.SetRunCaseFlag(PT_EQ_STAGE1_TEST, True)",
            "ok": set_flag["ok"],
            "return_code": set_flag["return_code"],
            "error": set_flag["error"],
        }
    )

    call = try_call_oapi(analyze, "RunAnalysis")
    api_calls.append(
        {
            "action": "run_analysis",
            "signature": "SapModel.Analyze.RunAnalysis()",
            "ok": call["ok"],
            "return_code": call["return_code"],
            "error": call["error"],
        }
    )
    return {
        "started_at_utc": started_at,
        "finished_at_utc": datetime.now(timezone.utc).isoformat(),
        "ok": bool(call["ok"]),
        "return_code": call["return_code"],
        "error": call["error"],
        "api_calls": api_calls,
        "stage_note": "Stage 1 proof-of-concept only. No PT design has been performed.",
    }

"""Stage 2G load-target refinement."""

from __future__ import annotations

from typing import Any


def refine_load_targets(
    refined_zones: list[dict[str, Any]],
    stage2e_load_targets: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    targets_by_zone = {str(row.get("Zone_ID") or ""): row for row in stage2e_load_targets}
    rows: list[dict[str, Any]] = []
    for zone in refined_zones:
        source_zone_id = str(zone.get("Source_Stage2F_Zone_ID") or "")
        source = targets_by_zone.get(source_zone_id, {})
        thickness = _num_or_none(source.get("Slab_Thickness_mm"))
        density = 25.0
        self_weight = thickness / 1000.0 * density if thickness is not None else _num_or_none(source.get("Self_Weight_kPa"))
        if self_weight is not None and not (2.0 <= self_weight <= 30.0):
            self_weight = None
        sdl = _num_or_none(source.get("SDL_kPa"))
        sustained = self_weight + sdl if self_weight is not None and sdl is not None else None
        min_percent = _num_or_default(source.get("Balance_Target_Min_Percent"), 70.0)
        max_percent = _num_or_default(source.get("Balance_Target_Max_Percent"), 90.0)
        selected = _num_or_default(source.get("Balance_Target_Selected_Percent"), 80.0)
        target_balance = sustained * selected / 100.0 if sustained is not None else None
        rows.append(
            {
                "Stage2G_Zone_ID": zone["Stage2G_Zone_ID"],
                "Source_Stage2F_Zone_ID": source_zone_id,
                "Self_Weight_kPa": _round_or_none(self_weight),
                "SDL_kPa": _round_or_none(sdl),
                "Sustained_Load_kPa": _round_or_none(sustained),
                "Balance_Target_Min_Percent": min_percent,
                "Balance_Target_Max_Percent": max_percent,
                "Balance_Target_Selected_Percent": selected,
                "Target_Balance_Load_kPa": _round_or_none(target_balance),
                "Engineer_Confirmed": "NO",
                "Source": "STAGE2G_REFINED_FROM_STAGE2E_LOAD_TARGETS",
                "Load_Detection_Method": source.get("Load_Detection_Method") or "SDL unavailable unless source Stage 2E target detected it",
                "Confidence": source.get("Confidence") or ("HIGH" if sustained is not None else "MEDIUM"),
                "Review_Status": "Engineer review required",
                "Slab_Thickness_mm": _round_or_none(thickness),
                "Thickness_Source": source.get("Thickness_Source") or "",
                "Notes": _notes(self_weight, sdl, sustained),
            }
        )
    return rows


def _notes(self_weight: float | None, sdl: float | None, sustained: float | None) -> str:
    if self_weight is None:
        return "Self-weight unavailable; engineer review required. No PT design acceptance has been performed."
    if sdl is None or sustained is None:
        return "SDL not confidently available; sustained load and balance ratio remain WARN for engineer confirmation."
    return "Sustained load carried from available Stage 2E target data. Engineer confirmation still required."


def _num_or_default(value: Any, default: float) -> float:
    number = _num_or_none(value)
    return default if number is None else number


def _num_or_none(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _round_or_none(value: float | None) -> float | None:
    return None if value is None else round(value, 4)

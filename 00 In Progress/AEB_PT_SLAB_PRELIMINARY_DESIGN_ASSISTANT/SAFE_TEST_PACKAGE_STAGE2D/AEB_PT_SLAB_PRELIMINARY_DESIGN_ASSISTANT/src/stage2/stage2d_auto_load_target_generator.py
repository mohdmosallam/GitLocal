"""Automatic load target and equivalent load preparation for Stage 2D."""

from __future__ import annotations

from typing import Any


def generate_auto_load_targets(
    zones: list[dict[str, Any]],
    geometry: dict[str, Any],
    settings: dict[str, Any],
) -> list[dict[str, Any]]:
    density = float(settings.get("concrete_density_kN_m3") or geometry.get("concrete_density_kN_m3") or 25.0)
    thickness_mm = geometry.get("slab_thickness_mm")
    self_weight = _self_weight_kpa(thickness_mm, density)
    self_weight_status = _self_weight_status(self_weight)
    sdl, sdl_method = _detect_sdl_kpa(geometry.get("area_loads", []))
    rows: list[dict[str, Any]] = []
    for zone in zones:
        sustained = self_weight + sdl if self_weight is not None and sdl is not None else None
        selected = float(settings.get("default_balance_target_percent") or 80.0)
        target_balance = sustained * selected / 100.0 if sustained is not None else None
        confidence = _target_confidence(self_weight, sdl)
        rows.append(
            {
                "Zone_ID": zone["Zone_ID"],
                "Self_Weight_kPa": _round_or_none(self_weight),
                "SDL_kPa": _round_or_none(sdl),
                "Sustained_Load_kPa": _round_or_none(sustained),
                "Balance_Target_Min_Percent": 70,
                "Balance_Target_Max_Percent": 90,
                "Balance_Target_Selected_Percent": selected,
                "Target_Balance_Load_kPa": _round_or_none(target_balance),
                "Engineer_Confirmed": "NO",
                "Source": "AUTO_FROM_SAFE_GEOMETRY_AND_AREA_LOADS",
                "Notes": "Engineer shall confirm sustained load before design use. " + self_weight_status,
                "Load_Detection_Method": sdl_method,
                "Confidence": confidence,
                "Review_Status": "Engineer review required",
                "Thickness_Source": geometry.get("slab_thickness_source", "Invalid"),
                "Slab_Thickness_mm": _round_or_none(_num_or_none(thickness_mm)),
                "Self_Weight_Status": self_weight_status,
            }
        )
    return rows


def build_auto_equivalent_load_rows(
    zones: list[dict[str, Any]],
    profiles: list[dict[str, Any]],
    load_targets: list[dict[str, Any]],
    systems: dict[str, Any],
) -> list[dict[str, Any]]:
    zones_by_id = {zone["Zone_ID"]: zone for zone in zones}
    targets_by_id = {target["Zone_ID"]: target for target in load_targets}
    rows: list[dict[str, Any]] = []
    for profile in profiles:
        zone = zones_by_id.get(profile.get("Zone_ID"))
        if not zone:
            continue
        target = targets_by_id.get(zone["Zone_ID"], {})
        system = systems.get(zone.get("Tendon_System"))
        fse = getattr(system, "fse_mpa", 0.0) if system is not None else 0.0
        aps = getattr(system, "aps_mm2", 0.0) if system is not None else 0.0
        pe_per_strand = fse * aps / 1000.0
        strands_total = float(zone.get("Strands_Total") or 0.0)
        pe_total = pe_per_strand * strands_total
        length = _num_or_none(profile.get("Span_Length_L_m")) or 0.0
        drape_mm = _num_or_none(profile.get("Drape_a_mm"))
        drape_m = drape_mm / 1000.0 if drape_mm is not None else None
        e_end_mm = _num_or_none(profile.get("End_Eccentricity_e_end_mm"))
        e_end_m = e_end_mm / 1000.0 if e_end_mm is not None else None
        wp = 8.0 * pe_total * drape_m / (length**2) if drape_m is not None and length > 0 else None
        anchor_m = pe_total * e_end_m if e_end_m is not None else None
        trib = float(zone.get("Tributary_Width_m") or 0.0)
        wp_kpa = wp / trib if wp is not None and trib > 0 else None
        sustained = _num_or_none(target.get("Sustained_Load_kPa"))
        ratio = wp_kpa / sustained if wp_kpa is not None and sustained and sustained > 0 else None
        selected = _num_or_none(target.get("Balance_Target_Selected_Percent"))
        target_balance = sustained * selected / 100.0 if sustained is not None and selected is not None else None
        rows.append(
            {
                "Zone_ID": zone["Zone_ID"],
                "Profile_ID": profile["Profile_ID"],
                "Span_ID": profile["Span_ID"],
                "Direction": zone["Direction"],
                "Zone_Type": zone["Zone_Type"],
                "Tendon_System": zone["Tendon_System"],
                "Band_Count": zone["Band_Count"],
                "Ducts_Per_Band": zone["Ducts_Per_Band"],
                "Strands_Per_Duct": zone["Strands_Per_Duct"],
                "Strands_Total": zone["Strands_Total"],
                "Pe_per_strand_kN": round(pe_per_strand, 3),
                "Pe_total_kN": round(pe_total, 3),
                "Drape_a_m": _round_or_none(drape_m),
                "Span_Length_L_m": length,
                "wp_kN_per_m": _round_or_none(wp),
                "Anchor_P_kN": round(pe_total, 3),
                "End_Eccentricity_e_end_m": _round_or_none(e_end_m),
                "Anchor_M_kNm": _round_or_none(anchor_m),
                "Tributary_Width_m": trib if trib > 0 else None,
                "wp_kPa_equiv": _round_or_none(wp_kpa),
                "Sustained_Load_kPa": sustained,
                "Balance_Target_Selected_Percent": selected,
                "Target_Balance_Load_kPa": _round_or_none(target_balance),
                "Balance_Ratio_Actual": round(ratio, 4) if ratio is not None else None,
                "Balance_Ratio_Check": "WARN" if ratio is None else "FOR_REVIEW",
                "Balance_Ratio_Note": "Engineer confirmation required. This is not a PT design acceptance check.",
                "Confidence": zone.get("Confidence"),
                "Profile_Status": profile.get("Profile_Status", ""),
                "Thickness_Source": profile.get("Thickness_Source", ""),
                "Review_Status": "Engineer review required",
                "SAFE_Write_Status": "NOT_APPLIED_STAGE2D",
            }
        )
    return rows


def _detect_sdl_kpa(area_loads: list[dict[str, Any]]) -> tuple[float | None, str]:
    values: list[float] = []
    for row in area_loads:
        data = row.get("data")
        patterns = [text.upper() for text in _string_values(data)]
        if not any("SDL" in text or "SUPER" in text or "FINISH" in text for text in patterns):
            continue
        values.extend(abs(value) for value in _numeric_values(data) if 0 < abs(value) < 100)
    if not values:
        return None, "SDL not confidently detected from SAFE area loads"
    return sum(values) / len(values), "Detected from SAFE area load patterns containing SDL/SUPER/FINISH"


def _target_confidence(self_weight: float | None, sdl: float | None) -> str:
    if self_weight is not None and sdl is not None:
        return "HIGH"
    if self_weight is not None:
        return "MEDIUM"
    return "LOW"


def _self_weight_kpa(thickness_mm: Any, density: float) -> float | None:
    thickness = _num_or_none(thickness_mm)
    if thickness is None or not (100.0 <= thickness <= 1000.0):
        return None
    self_weight = thickness / 1000.0 * density
    if not (2.0 <= self_weight <= 30.0):
        return None
    return self_weight


def _self_weight_status(self_weight: float | None) -> str:
    if self_weight is None:
        return "Self-weight invalid or unavailable; expected range is 2-30 kPa."
    return "Self-weight is within expected 2-30 kPa range."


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


def _string_values(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        values: list[str] = []
        for item in value:
            values.extend(_string_values(item))
        return values
    return []


def _num_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _round_or_none(value: float | None) -> float | None:
    if value is None:
        return None
    return round(value, 4)

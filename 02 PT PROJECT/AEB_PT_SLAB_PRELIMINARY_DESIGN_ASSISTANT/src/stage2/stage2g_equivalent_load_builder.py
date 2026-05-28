"""Stage 2G equivalent PT load review-table builder."""

from __future__ import annotations

from math import ceil
from typing import Any


def build_stage2g_equivalent_loads(
    refined_zones: list[dict[str, Any]],
    refined_profiles: list[dict[str, Any]],
    load_targets: list[dict[str, Any]],
    systems: dict[str, Any],
) -> list[dict[str, Any]]:
    zones_by_id = {row["Stage2G_Zone_ID"]: row for row in refined_zones}
    targets_by_id = {row["Stage2G_Zone_ID"]: row for row in load_targets}
    rows: list[dict[str, Any]] = []
    for profile in refined_profiles:
        zone = zones_by_id.get(profile.get("Stage2G_Zone_ID"))
        if not zone:
            continue
        target = targets_by_id.get(zone["Stage2G_Zone_ID"], {})
        system = systems.get(zone.get("Tendon_System"))
        fse = getattr(system, "fse_mpa", 1100.0) if system is not None else 1100.0
        aps = getattr(system, "aps_mm2", 98.7) if system is not None else 98.7
        pe_per_strand = fse * aps / 1000.0
        strands_total = _num_or_none(zone.get("Strands_Total")) or 0.0
        pe_total = pe_per_strand * strands_total
        length = _num_or_none(profile.get("Span_Length_L_m"))
        drape_mm = _num_or_none(profile.get("Drape_a_mm"))
        drape_m = drape_mm / 1000.0 if drape_mm is not None else None
        e_end_mm = _num_or_none(profile.get("End_Eccentricity_e_end_mm"))
        e_end_m = e_end_mm / 1000.0 if e_end_mm is not None else None
        wp = 8.0 * pe_total * drape_m / (length**2) if length and length > 0 and drape_m is not None else None
        anchor_m = pe_total * e_end_m if e_end_m is not None else None
        trib = _num_or_none(zone.get("Tributary_Width_m"))
        wp_kpa = wp / trib if wp is not None and trib and trib > 0 else None
        sustained = _num_or_none(target.get("Sustained_Load_kPa"))
        ratio = wp_kpa / sustained if wp_kpa is not None and sustained and sustained > 0 else None
        selected = _num_or_none(target.get("Balance_Target_Selected_Percent"))
        target_balance = sustained * selected / 100.0 if sustained is not None and selected is not None else None
        target_wp = target_balance * trib if target_balance is not None and trib is not None else None
        pe_required = target_wp * (length**2) / (8.0 * drape_m) if target_wp is not None and length and drape_m else None
        required_strands = ceil(pe_required / pe_per_strand) if pe_required is not None and pe_per_strand > 0 else None
        strands_per_duct = int(_num_or_none(zone.get("Strands_Per_Duct")) or 0)
        required_ducts = ceil(required_strands / strands_per_duct) if required_strands is not None and strands_per_duct > 0 else None
        proposed_band_count = int(_num_or_none(zone.get("Band_Count")) or 1)
        proposed_ducts_per_band = required_ducts if required_ducts is not None else None
        proposed_strands = (
            proposed_band_count * proposed_ducts_per_band * strands_per_duct
            if proposed_ducts_per_band is not None and strands_per_duct > 0
            else None
        )
        proposed_pe = pe_per_strand * proposed_strands if proposed_strands is not None else None
        proposed_wp = 8.0 * proposed_pe * drape_m / (length**2) if proposed_pe is not None and length and drape_m else None
        proposed_wp_kpa = proposed_wp / trib if proposed_wp is not None and trib and trib > 0 else None
        proposed_ratio = proposed_wp_kpa / sustained if proposed_wp_kpa is not None and sustained and sustained > 0 else None
        balance_status = _balance_status(ratio)
        proposed_status = _balance_status(proposed_ratio)
        rows.append(
            {
                "Stage2G_Zone_ID": zone["Stage2G_Zone_ID"],
                "Source_Stage2F_Zone_ID": zone["Source_Stage2F_Zone_ID"],
                "Profile_ID": profile["Profile_ID"],
                "Span_ID": profile.get("Span_ID"),
                "Direction": zone.get("Direction"),
                "Zone_Type": zone.get("Zone_Type"),
                "Tendon_System": zone.get("Tendon_System"),
                "Band_Count": zone.get("Band_Count"),
                "Ducts_Per_Band": zone.get("Ducts_Per_Band"),
                "Strands_Per_Duct": zone.get("Strands_Per_Duct"),
                "Strands_Total": zone.get("Strands_Total"),
                "Pe_per_strand_kN": round(pe_per_strand, 3),
                "Pe_total_kN": round(pe_total, 3),
                "Drape_a_m": _round_or_none(drape_m),
                "Span_Length_L_m": _round_or_none(length),
                "wp_kN_per_m": _round_or_none(wp),
                "Anchor_P_kN": round(pe_total, 3),
                "End_Eccentricity_e_end_m": _round_or_none(e_end_m),
                "Anchor_M_kNm": _round_or_none(anchor_m),
                "Tributary_Width_m": _round_or_none(trib),
                "wp_kPa_equiv": _round_or_none(wp_kpa),
                "Sustained_Load_kPa": _round_or_none(sustained),
                "Balance_Target_Selected_Percent": _round_or_none(selected),
                "Target_Balance_Load_kPa": _round_or_none(target_balance),
                "Balance_Ratio_Actual": round(ratio, 4) if ratio is not None else None,
                "Balance_Status": balance_status,
                "target_wp_kN_per_m": _round_or_none(target_wp),
                "Pe_required_kN": _round_or_none(pe_required),
                "Required_Strands_Total": required_strands,
                "Required_Ducts": required_ducts,
                "Proposed_Ducts_Per_Band": proposed_ducts_per_band,
                "Proposed_Band_Count": proposed_band_count,
                "Proposed_Strands_Total": proposed_strands,
                "Proposed_Pe_total_kN": _round_or_none(proposed_pe),
                "Proposed_wp_kN_per_m": _round_or_none(proposed_wp),
                "Proposed_wp_kPa_equiv": _round_or_none(proposed_wp_kpa),
                "Proposed_Balance_Ratio": round(proposed_ratio, 4) if proposed_ratio is not None else None,
                "Proposed_Balance_Status": proposed_status,
                "Balance_Ratio_Check": proposed_status if proposed_ratio is not None else "WARN",
                "Balance_Ratio_Note": (
                    "Initial one-duct result is shown for traceability. Proposed quantity is preliminary sizing "
                    "for engineer review only, not PT design acceptance."
                ),
                "Engineer_Override": "",
                "Review_Status": "Engineer review required",
                "SAFE_Write_Status": "NOT_APPLIED_STAGE2G",
            }
        )
    return rows


def build_engineer_review_summary(equivalent_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in equivalent_rows:
        rows.append(
            {
                "Stage2G_Zone_ID": row.get("Stage2G_Zone_ID"),
                "Source_Stage2F_Zone_ID": row.get("Source_Stage2F_Zone_ID"),
                "Tendon_System": row.get("Tendon_System"),
                "Initial_Strands_Total": row.get("Strands_Total"),
                "Initial_wp_kPa_equiv": row.get("wp_kPa_equiv"),
                "Initial_Balance_Ratio": row.get("Balance_Ratio_Actual"),
                "Target_Balance_Load_kPa": row.get("Target_Balance_Load_kPa"),
                "Target_wp_kN_per_m": row.get("target_wp_kN_per_m"),
                "Required_Strands_Total": row.get("Required_Strands_Total"),
                "Required_Ducts": row.get("Required_Ducts"),
                "Proposed_Band_Count": row.get("Proposed_Band_Count"),
                "Proposed_Ducts_Per_Band": row.get("Proposed_Ducts_Per_Band"),
                "Proposed_Strands_Total": row.get("Proposed_Strands_Total"),
                "Proposed_wp_kPa_equiv": row.get("Proposed_wp_kPa_equiv"),
                "Proposed_Balance_Ratio": row.get("Proposed_Balance_Ratio"),
                "Balance_Status": row.get("Proposed_Balance_Status"),
                "Engineer_Confirmed": "NO",
                "Engineer_Comments": "",
                "Notes": "Stage 2G preliminary tendon quantity sizing for review only. No PT design acceptance has been performed.",
            }
        )
    return rows


def _num_or_none(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _round_or_none(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def _balance_status(ratio: float | None) -> str:
    if ratio is None:
        return "WARN"
    if 0.70 <= ratio <= 0.90:
        return "PASS"
    if 0.60 <= ratio <= 1.00:
        return "WARN"
    return "FAIL"

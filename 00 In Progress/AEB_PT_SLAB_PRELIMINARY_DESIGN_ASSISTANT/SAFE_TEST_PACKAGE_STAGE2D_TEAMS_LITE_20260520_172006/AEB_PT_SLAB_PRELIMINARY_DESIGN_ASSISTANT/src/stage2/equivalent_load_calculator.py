"""Stage 2A equivalent load preparation calculations.

Stage 2A preparation only. No PT design acceptance has been performed.
"""

from __future__ import annotations

from typing import Any

from stage2.tendon_profile_schema import SpanProfile
from stage2.tendon_zone_schema import TendonSystem, TendonZone


STAGE2A_NOTE = "Stage 2A preparation only. No PT design acceptance has been performed."


def calculate_equivalent_loads(
    zones: list[TendonZone],
    spans: list[SpanProfile],
    systems: dict[str, TendonSystem],
) -> list[dict[str, Any]]:
    zones_by_id = {zone.zone_id: zone for zone in zones}
    rows: list[dict[str, Any]] = []
    for span in spans:
        zone = zones_by_id.get(span.zone_id)
        if zone is None:
            continue
        system = systems.get(zone.tendon_system)
        if system is None:
            continue
        number_of_strands = zone.strands_per_duct
        pe_per_strand_kn = system.fse_mpa * system.aps_mm2 / 1000.0
        pe_total_kn = pe_per_strand_kn * number_of_strands
        drape_a_m = span.calculated_drape_m
        length_m = span.calculated_span_length_m
        wp_kn_per_m = 8.0 * pe_total_kn * drape_a_m / (length_m**2) if length_m > 0 else 0.0
        e_end_m = abs(span.high_point_e_mm) / 1000.0
        anchor_m_knm = pe_total_kn * e_end_m
        rows.append(
            {
                "Stage_Note": STAGE2A_NOTE,
                "Zone_ID": zone.zone_id,
                "Profile_ID": span.profile_id,
                "Span_ID": span.span_id,
                "Direction": zone.direction,
                "Tendon_System": zone.tendon_system,
                "Number_of_Strands": number_of_strands,
                "fse_MPa": system.fse_mpa,
                "Aps_mm2": system.aps_mm2,
                "Pe_per_strand_kN": round(pe_per_strand_kn, 3),
                "Pe_total_kN": round(pe_total_kn, 3),
                "Span_Length_L_m": round(length_m, 3),
                "Drape_a_m": round(drape_a_m, 4),
                "wp_kN_per_m": round(wp_kn_per_m, 4),
                "Anchor_P_kN": round(pe_total_kn, 3),
                "e_end_m": round(e_end_m, 4),
                "Anchor_M_kNm": round(anchor_m_knm, 4),
                "Sign_Convention_Note": (
                    "Positive wp is uplift magnitude for review. SAFE sign convention must be verified "
                    "before any later PT_EQ_STAGE2 model write."
                ),
                "SAFE_Write_Status": "NOT_APPLIED_STAGE2A",
                "Review_Status": "FOR_ENGINEER_REVIEW",
            }
        )
    return rows


def build_zone_summary(
    zones: list[TendonZone],
    spans: list[SpanProfile],
    systems: dict[str, TendonSystem],
) -> list[dict[str, Any]]:
    spans_by_zone = {span.zone_id: span for span in spans}
    rows: list[dict[str, Any]] = []
    for zone in zones:
        system = systems.get(zone.tendon_system)
        span = spans_by_zone.get(zone.zone_id)
        rows.append(
            {
                "Stage_Note": STAGE2A_NOTE,
                "Zone_ID": zone.zone_id,
                "Floor_ID": zone.floor_id,
                "Zone_Name": zone.zone_name,
                "Direction": zone.direction,
                "Tendon_System": zone.tendon_system,
                "Strands_Per_Duct": zone.strands_per_duct,
                "Tributary_Width_m": zone.tributary_width_m,
                "Design_Status": zone.design_status,
                "System_fpu_MPa": system.fpu_mpa if system else None,
                "System_fse_MPa": system.fse_mpa if system else None,
                "System_Aps_mm2": system.aps_mm2 if system else None,
                "Profile_ID": span.profile_id if span else "",
                "Calculated_Span_Length_m": span.calculated_span_length_m if span else None,
                "Calculated_Drape_m": span.calculated_drape_m if span else None,
                "Estimated_Profile_Radius_m": round(span.estimated_profile_radius_m, 3) if span else None,
                "Radius_Check_Status": span.radius_check_status if span else "WARN",
                "Cover_Check_Status": span.cover_check_status if span else "",
                "Notes": zone.notes,
            }
        )
    return rows


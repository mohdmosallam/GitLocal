"""Build Stage 2B tendon zoning objects.

Stage 2B real tendon zoning preparation only. No PT design acceptance has been performed.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Any


ALLOWED_DIRECTIONS = {"X", "Y", "Latitude", "Longitude"}
ALLOWED_SYSTEMS = {"XF10-12.7mm Bonded", "XF20-12.7mm Bonded"}
ALLOWED_ZONE_TYPES = {"Banded", "Distributed", "Edge", "Opening_Adjustment", "Manual_Review"}
EXPECTED_STRANDS_PER_DUCT = {"XF10-12.7mm Bonded": 3, "XF20-12.7mm Bonded": 5}


@dataclass(frozen=True)
class Stage2BTendonSystem:
    name: str
    aps_mm2: float
    fpu_mpa: float
    eps_mpa: float
    fse_mpa: float
    jacking_force_kn: float
    min_radius_m: float
    strands_per_duct: int


@dataclass(frozen=True)
class Stage2BZone:
    zone_id: str
    floor_id: str
    zone_name: str
    direction: str
    tendon_system: str
    duct_type: str
    strands_per_duct: int
    zone_type: str
    zone_width_m: float
    tributary_width_m: float
    start_x_m: float
    start_y_m: float
    end_x_m: float
    end_y_m: float
    band_count: int
    ducts_per_band: int
    strands_total: int
    span_count: int
    design_status: str
    notes: str

    @property
    def calculated_length_m(self) -> float:
        return sqrt((self.end_x_m - self.start_x_m) ** 2 + (self.end_y_m - self.start_y_m) ** 2)


@dataclass(frozen=True)
class Stage2BProfile:
    profile_id: str
    zone_id: str
    span_id: str
    span_length_l_m: float
    high_point_left_e_mm: float
    low_point_mid_e_mm: float
    high_point_right_e_mm: float
    drape_a_mm: float
    end_eccentricity_e_end_mm: float
    inflection_ratio_left: float
    inflection_ratio_right: float
    minimum_radius_m: float
    cover_top_mm: float
    cover_bottom_mm: float
    cover_check_status: str
    profile_status: str
    notes: str

    @property
    def drape_a_m(self) -> float:
        return self.drape_a_mm / 1000.0

    @property
    def e_end_m(self) -> float:
        return self.end_eccentricity_e_end_mm / 1000.0


@dataclass(frozen=True)
class Stage2BLoadTarget:
    zone_id: str
    target_load_source: str
    self_weight_kpa: float | None
    sdl_kpa: float | None
    sustained_load_kpa: float | None
    balance_target_min_percent: float
    balance_target_max_percent: float
    balance_target_selected_percent: float
    target_balance_load_kpa: float | None
    notes: str


def build_systems(strand_rows: list[dict[str, Any]], duct_rows: list[dict[str, Any]]) -> dict[str, Stage2BTendonSystem]:
    systems: dict[str, Stage2BTendonSystem] = {}
    for system_name in ALLOWED_SYSTEMS:
        strand = _find_row(strand_rows, "System_Name", system_name)
        duct = _find_row(duct_rows, "Duct_Name", system_name)
        systems[system_name] = Stage2BTendonSystem(
            name=system_name,
            aps_mm2=_num(strand.get("Aps_mm2"), 0.0) or 0.0,
            fpu_mpa=_num(strand.get("fpu_N_mm2"), 0.0) or 0.0,
            eps_mpa=_num(strand.get("Eps_N_mm2"), 0.0) or 0.0,
            fse_mpa=_num(strand.get("fse_N_mm2"), 0.0) or 0.0,
            jacking_force_kn=_num(strand.get("Jacking_Force_kN"), 0.0) or 0.0,
            min_radius_m=_num(strand.get("Min_Radius_m"), 1.5) or 1.5,
            strands_per_duct=int(_num(duct.get("Max_Strands_Per_Duct"), EXPECTED_STRANDS_PER_DUCT[system_name]) or 0),
        )
    return systems


def build_zones(rows: list[dict[str, Any]]) -> list[Stage2BZone]:
    zones: list[Stage2BZone] = []
    for row in rows:
        strands_per_duct = int(_num(row.get("Strands_Per_Duct"), 0) or 0)
        band_count = int(_num(row.get("Band_Count"), 1) or 1)
        ducts_per_band = int(_num(row.get("Ducts_Per_Band"), 1) or 1)
        computed_strands = strands_per_duct * ducts_per_band * band_count
        strands_total = int(_num(row.get("Strands_Total"), computed_strands) or computed_strands)
        zones.append(
            Stage2BZone(
                zone_id=str(row.get("Zone_ID", "")).strip(),
                floor_id=str(row.get("Floor_ID", "")).strip(),
                zone_name=str(row.get("Zone_Name", "")).strip(),
                direction=str(row.get("Direction", "")).strip(),
                tendon_system=str(row.get("Tendon_System", "")).strip(),
                duct_type=str(row.get("Duct_Type", "")).strip(),
                strands_per_duct=strands_per_duct,
                zone_type=str(row.get("Zone_Type", "")).strip(),
                zone_width_m=_num(row.get("Zone_Width_m"), 0.0) or 0.0,
                tributary_width_m=_num(row.get("Tributary_Width_m"), 0.0) or 0.0,
                start_x_m=_num(row.get("Start_X_m"), 0.0) or 0.0,
                start_y_m=_num(row.get("Start_Y_m"), 0.0) or 0.0,
                end_x_m=_num(row.get("End_X_m"), 0.0) or 0.0,
                end_y_m=_num(row.get("End_Y_m"), 0.0) or 0.0,
                band_count=band_count,
                ducts_per_band=ducts_per_band,
                strands_total=strands_total,
                span_count=int(_num(row.get("Span_Count"), 0) or 0),
                design_status=str(row.get("Design_Status", "")).strip(),
                notes=str(row.get("Notes", "") or "").strip(),
            )
        )
    return zones


def build_profiles(rows: list[dict[str, Any]]) -> list[Stage2BProfile]:
    return [
        Stage2BProfile(
            profile_id=str(row.get("Profile_ID", "")).strip(),
            zone_id=str(row.get("Zone_ID", "")).strip(),
            span_id=str(row.get("Span_ID", "")).strip(),
            span_length_l_m=_num(row.get("Span_Length_L_m"), 0.0) or 0.0,
            high_point_left_e_mm=_num(row.get("High_Point_Left_e_mm"), 0.0) or 0.0,
            low_point_mid_e_mm=_num(row.get("Low_Point_Mid_e_mm"), 0.0) or 0.0,
            high_point_right_e_mm=_num(row.get("High_Point_Right_e_mm"), 0.0) or 0.0,
            drape_a_mm=_num(row.get("Drape_a_mm"), 0.0) or 0.0,
            end_eccentricity_e_end_mm=_num(row.get("End_Eccentricity_e_end_mm"), 0.0) or 0.0,
            inflection_ratio_left=_num(row.get("Inflection_Ratio_Left"), 0.0) or 0.0,
            inflection_ratio_right=_num(row.get("Inflection_Ratio_Right"), 0.0) or 0.0,
            minimum_radius_m=_num(row.get("Minimum_Radius_m"), 0.0) or 0.0,
            cover_top_mm=_num(row.get("Cover_Top_mm"), 0.0) or 0.0,
            cover_bottom_mm=_num(row.get("Cover_Bottom_mm"), 0.0) or 0.0,
            cover_check_status=str(row.get("Cover_Check_Status", "")).strip(),
            profile_status=str(row.get("Profile_Status", "")).strip(),
            notes=str(row.get("Notes", "") or "").strip(),
        )
        for row in rows
    ]


def build_load_targets(rows: list[dict[str, Any]]) -> dict[str, Stage2BLoadTarget]:
    targets: dict[str, Stage2BLoadTarget] = {}
    for row in rows:
        min_percent = _num(row.get("Balance_Target_Min_Percent"), 70.0) or 70.0
        max_percent = _num(row.get("Balance_Target_Max_Percent"), 90.0) or 90.0
        selected = _num(row.get("Balance_Target_Selected_Percent"), None)
        selected_percent = selected if selected is not None else (min_percent + max_percent) / 2.0
        sustained = _num(row.get("Sustained_Load_kPa"), None)
        self_weight = _num(row.get("Self_Weight_kPa"), None)
        sdl = _num(row.get("SDL_kPa"), None)
        target_load = _num(row.get("Target_Balance_Load_kPa"), None)
        if target_load is None and sustained is not None:
            target_load = sustained * selected_percent / 100.0
        target = Stage2BLoadTarget(
            zone_id=str(row.get("Zone_ID", "")).strip(),
            target_load_source=str(row.get("Target_Load_Source", "")).strip(),
            self_weight_kpa=self_weight,
            sdl_kpa=sdl,
            sustained_load_kpa=sustained,
            balance_target_min_percent=min_percent,
            balance_target_max_percent=max_percent,
            balance_target_selected_percent=selected_percent,
            target_balance_load_kpa=target_load,
            notes=str(row.get("Notes", "") or "").strip(),
        )
        targets[target.zone_id] = target
    return targets


def _find_row(rows: list[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    for row in rows:
        if str(row.get(key, "")).strip() == value:
            return row
    return {}


def _num(value: Any, default: float | None = 0.0) -> float | None:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


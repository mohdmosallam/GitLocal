"""Build Stage 2C real tendon zoning objects.

Stage 2C real tendon zoning input preparation only. No SAFE write and no PT
design acceptance has been performed.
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
class Stage2CTendonSystem:
    name: str
    aps_mm2: float
    fpu_mpa: float
    eps_mpa: float
    fse_mpa: float
    jacking_force_kn: float
    min_radius_m: float
    strands_per_duct: int


@dataclass(frozen=True)
class Stage2CZone:
    zone_id: str
    floor_id: str
    zone_name: str
    direction: str
    zone_type: str
    tendon_system: str
    duct_type: str
    strands_per_duct: int | None
    band_count: int | None
    ducts_per_band: int | None
    strands_total: int | None
    zone_width_m: float | None
    tributary_width_m: float | None
    start_x_m: float | None
    start_y_m: float | None
    end_x_m: float | None
    end_y_m: float | None
    span_count: int | None
    sustained_load_kpa: float | None
    balance_target_selected_percent: float | None
    engineer_confirmed: str
    source: str
    notes: str

    @property
    def calculated_length_m(self) -> float:
        sx = self.start_x_m or 0.0
        sy = self.start_y_m or 0.0
        ex = self.end_x_m or 0.0
        ey = self.end_y_m or 0.0
        return sqrt((ex - sx) ** 2 + (ey - sy) ** 2)

    @property
    def calculated_strands_total(self) -> int | None:
        if self.strands_per_duct is None or self.band_count is None or self.ducts_per_band is None:
            return None
        return self.strands_per_duct * self.band_count * self.ducts_per_band

    @property
    def is_engineer_confirmed(self) -> bool:
        return _is_yes(self.engineer_confirmed)


@dataclass(frozen=True)
class Stage2CProfile:
    profile_id: str
    zone_id: str
    span_id: str
    span_length_l_m: float | None
    high_point_left_e_mm: float | None
    low_point_mid_e_mm: float | None
    high_point_right_e_mm: float | None
    drape_a_mm: float | None
    end_eccentricity_e_end_mm: float | None
    inflection_ratio_left: float | None
    inflection_ratio_right: float | None
    minimum_radius_m: float | None
    cover_top_mm: float | None
    cover_bottom_mm: float | None
    profile_source: str
    engineer_confirmed: str
    notes: str

    @property
    def drape_a_m(self) -> float | None:
        return None if self.drape_a_mm is None else self.drape_a_mm / 1000.0

    @property
    def e_end_m(self) -> float | None:
        return None if self.end_eccentricity_e_end_mm is None else self.end_eccentricity_e_end_mm / 1000.0

    @property
    def is_engineer_confirmed(self) -> bool:
        return _is_yes(self.engineer_confirmed)


@dataclass(frozen=True)
class Stage2CLoadTarget:
    zone_id: str
    self_weight_kpa: float | None
    sdl_kpa: float | None
    sustained_load_kpa: float | None
    balance_target_min_percent: float
    balance_target_max_percent: float
    balance_target_selected_percent: float
    target_balance_load_kpa: float | None
    engineer_confirmed: str
    source: str
    notes: str

    @property
    def is_engineer_confirmed(self) -> bool:
        return _is_yes(self.engineer_confirmed)


def build_systems(strand_rows: list[dict[str, Any]], duct_rows: list[dict[str, Any]]) -> dict[str, Stage2CTendonSystem]:
    systems: dict[str, Stage2CTendonSystem] = {}
    for system_name in ALLOWED_SYSTEMS:
        strand = _find_row(strand_rows, "System_Name", system_name)
        duct = _find_row(duct_rows, "Duct_Name", system_name)
        systems[system_name] = Stage2CTendonSystem(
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


def build_zones(rows: list[dict[str, Any]]) -> list[Stage2CZone]:
    zones: list[Stage2CZone] = []
    for row in rows:
        strands_per_duct = _int_or_none(row.get("Strands_Per_Duct"))
        band_count = _int_or_none(row.get("Band_Count"))
        ducts_per_band = _int_or_none(row.get("Ducts_Per_Band"))
        computed = None
        if strands_per_duct is not None and band_count is not None and ducts_per_band is not None:
            computed = strands_per_duct * band_count * ducts_per_band
        zones.append(
            Stage2CZone(
                zone_id=str(row.get("Zone_ID", "")).strip(),
                floor_id=str(row.get("Floor_ID", "")).strip(),
                zone_name=str(row.get("Zone_Name", "")).strip(),
                direction=str(row.get("Direction", "")).strip(),
                zone_type=str(row.get("Zone_Type", "")).strip(),
                tendon_system=str(row.get("Tendon_System", "")).strip(),
                duct_type=str(row.get("Duct_Type", "")).strip(),
                strands_per_duct=strands_per_duct,
                band_count=band_count,
                ducts_per_band=ducts_per_band,
                strands_total=_int_or_none(row.get("Strands_Total")) or computed,
                zone_width_m=_num(row.get("Zone_Width_m"), None),
                tributary_width_m=_num(row.get("Tributary_Width_m"), None),
                start_x_m=_num(row.get("Start_X_m"), None),
                start_y_m=_num(row.get("Start_Y_m"), None),
                end_x_m=_num(row.get("End_X_m"), None),
                end_y_m=_num(row.get("End_Y_m"), None),
                span_count=_int_or_none(row.get("Span_Count")),
                sustained_load_kpa=_num(row.get("Sustained_Load_kPa"), None),
                balance_target_selected_percent=_num(row.get("Balance_Target_Selected_Percent"), None),
                engineer_confirmed=str(row.get("Engineer_Confirmed", "")).strip(),
                source=str(row.get("Source", "") or "").strip(),
                notes=str(row.get("Notes", "") or "").strip(),
            )
        )
    return zones


def build_profiles(rows: list[dict[str, Any]]) -> list[Stage2CProfile]:
    return [
        Stage2CProfile(
            profile_id=str(row.get("Profile_ID", "")).strip(),
            zone_id=str(row.get("Zone_ID", "")).strip(),
            span_id=str(row.get("Span_ID", "")).strip(),
            span_length_l_m=_num(row.get("Span_Length_L_m"), None),
            high_point_left_e_mm=_num(row.get("High_Point_Left_e_mm"), None),
            low_point_mid_e_mm=_num(row.get("Low_Point_Mid_e_mm"), None),
            high_point_right_e_mm=_num(row.get("High_Point_Right_e_mm"), None),
            drape_a_mm=_num(row.get("Drape_a_mm"), None),
            end_eccentricity_e_end_mm=_num(row.get("End_Eccentricity_e_end_mm"), None),
            inflection_ratio_left=_num(row.get("Inflection_Ratio_Left"), None),
            inflection_ratio_right=_num(row.get("Inflection_Ratio_Right"), None),
            minimum_radius_m=_num(row.get("Minimum_Radius_m"), None),
            cover_top_mm=_num(row.get("Cover_Top_mm"), None),
            cover_bottom_mm=_num(row.get("Cover_Bottom_mm"), None),
            profile_source=str(row.get("Profile_Source", "") or "").strip(),
            engineer_confirmed=str(row.get("Engineer_Confirmed", "")).strip(),
            notes=str(row.get("Notes", "") or "").strip(),
        )
        for row in rows
    ]


def build_load_targets(rows: list[dict[str, Any]]) -> dict[str, Stage2CLoadTarget]:
    targets: dict[str, Stage2CLoadTarget] = {}
    for row in rows:
        min_percent = _num(row.get("Balance_Target_Min_Percent"), 70.0) or 70.0
        max_percent = _num(row.get("Balance_Target_Max_Percent"), 90.0) or 90.0
        selected = _num(row.get("Balance_Target_Selected_Percent"), None)
        selected_percent = selected if selected is not None else (min_percent + max_percent) / 2.0
        sustained = _num(row.get("Sustained_Load_kPa"), None)
        target_load = _num(row.get("Target_Balance_Load_kPa"), None)
        if target_load is None and sustained is not None:
            target_load = sustained * selected_percent / 100.0
        target = Stage2CLoadTarget(
            zone_id=str(row.get("Zone_ID", "")).strip(),
            self_weight_kpa=_num(row.get("Self_Weight_kPa"), None),
            sdl_kpa=_num(row.get("SDL_kPa"), None),
            sustained_load_kpa=sustained,
            balance_target_min_percent=min_percent,
            balance_target_max_percent=max_percent,
            balance_target_selected_percent=selected_percent,
            target_balance_load_kpa=target_load,
            engineer_confirmed=str(row.get("Engineer_Confirmed", "")).strip(),
            source=str(row.get("Source", "") or "").strip(),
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


def _int_or_none(value: Any) -> int | None:
    number = _num(value, None)
    if number is None:
        return None
    return int(number)


def _is_yes(value: str) -> bool:
    return str(value).strip().upper() in {"YES", "Y", "TRUE"}

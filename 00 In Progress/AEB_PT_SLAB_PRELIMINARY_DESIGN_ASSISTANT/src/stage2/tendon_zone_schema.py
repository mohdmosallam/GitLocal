"""Stage 2A tendon zone data structures.

Stage 2A preparation only. No PT design acceptance has been performed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


ALLOWED_DIRECTIONS = {"X", "Y", "Latitude", "Longitude"}
ALLOWED_SYSTEMS = {"XF10-12.7mm Bonded", "XF20-12.7mm Bonded"}
EXPECTED_STRANDS = {"XF10-12.7mm Bonded": 3, "XF20-12.7mm Bonded": 5}


@dataclass(frozen=True)
class TendonSystem:
    name: str
    tendon_type: str
    strand_dia_mm: float
    aps_mm2: float
    eps_mpa: float
    fpu_mpa: float
    jacking_stress_mpa: float
    jacking_force_kn: float
    fse_mpa: float
    strands_per_duct: int
    min_radius_m: float

    @classmethod
    def from_rows(
        cls,
        system_name: str,
        strand_rows: list[dict[str, Any]],
        duct_rows: list[dict[str, Any]],
    ) -> "TendonSystem":
        strand = _find_row(strand_rows, "System_Name", system_name)
        duct = _find_row(duct_rows, "Duct_Name", system_name)
        expected = EXPECTED_STRANDS.get(system_name, int(_num(duct.get("Max_Strands_Per_Duct"), 0)))
        return cls(
            name=system_name,
            tendon_type=str(strand.get("Tendon_Type", "")),
            strand_dia_mm=_num(strand.get("Strand_Dia_mm"), 0.0),
            aps_mm2=_num(strand.get("Aps_mm2"), 0.0),
            eps_mpa=_num(strand.get("Eps_N_mm2"), 0.0),
            fpu_mpa=_num(strand.get("fpu_N_mm2"), 0.0),
            jacking_stress_mpa=_num(strand.get("Jacking_Stress_N_mm2"), 0.0),
            jacking_force_kn=_num(strand.get("Jacking_Force_kN"), 0.0),
            fse_mpa=_num(strand.get("fse_N_mm2"), 0.0),
            strands_per_duct=expected,
            min_radius_m=_num(strand.get("Min_Radius_m"), 1.5),
        )

    def validate(self) -> list[str]:
        warnings: list[str] = []
        if self.name not in ALLOWED_SYSTEMS:
            warnings.append(f"{self.name}: tendon system is not an accepted CCL XF10/XF20 system.")
        if self.strands_per_duct != EXPECTED_STRANDS.get(self.name):
            warnings.append(f"{self.name}: strand count does not match expected CCL system.")
        for field_name, value in (
            ("Aps", self.aps_mm2),
            ("fpu", self.fpu_mpa),
            ("fse", self.fse_mpa),
            ("jacking force", self.jacking_force_kn),
        ):
            if value <= 0:
                warnings.append(f"{self.name}: {field_name} is missing or non-positive.")
        return warnings


@dataclass(frozen=True)
class TendonZone:
    zone_id: str
    floor_id: str
    zone_name: str
    direction: str
    tendon_system: str
    duct_type: str
    strands_per_duct: int
    zone_width_m: float
    tributary_width_m: float
    start_x_m: float
    start_y_m: float
    end_x_m: float
    end_y_m: float
    design_status: str
    notes: str

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "TendonZone":
        return cls(
            zone_id=str(row.get("Zone_ID", "")).strip(),
            floor_id=str(row.get("Floor_ID", "")).strip(),
            zone_name=str(row.get("Zone_Name", "")).strip(),
            direction=str(row.get("Direction", "")).strip(),
            tendon_system=str(row.get("Tendon_System", "")).strip(),
            duct_type=str(row.get("Duct_Type", "")).strip(),
            strands_per_duct=int(_num(row.get("Strands_Per_Duct"), 0)),
            zone_width_m=_num(row.get("Zone_Width_m"), 0.0),
            tributary_width_m=_num(row.get("Tributary_Width_m"), 0.0),
            start_x_m=_num(row.get("Start_X_m"), 0.0),
            start_y_m=_num(row.get("Start_Y_m"), 0.0),
            end_x_m=_num(row.get("End_X_m"), 0.0),
            end_y_m=_num(row.get("End_Y_m"), 0.0),
            design_status=str(row.get("Design_Status", "")).strip(),
            notes=str(row.get("Notes", "") or "").strip(),
        )

    def validate(self) -> list[str]:
        warnings: list[str] = []
        if not self.zone_id:
            warnings.append("Zone_ID is required.")
        if self.direction not in ALLOWED_DIRECTIONS:
            warnings.append(f"{self.zone_id}: Direction must be one of {sorted(ALLOWED_DIRECTIONS)}.")
        if self.tendon_system not in ALLOWED_SYSTEMS:
            warnings.append(f"{self.zone_id}: Tendon_System must be XF10/XF20 CCL bonded.")
        expected = EXPECTED_STRANDS.get(self.tendon_system)
        if expected and self.strands_per_duct != expected:
            warnings.append(f"{self.zone_id}: Strands_Per_Duct must be {expected} for {self.tendon_system}.")
        if self.tributary_width_m <= 0:
            warnings.append(f"{self.zone_id}: Tributary_Width_m must be positive.")
        return warnings


@dataclass(frozen=True)
class TendonBand:
    zone_id: str
    tendon_system: str
    tributary_width_m: float
    strands_per_duct: int
    design_status: str

    @classmethod
    def from_zone(cls, zone: TendonZone) -> "TendonBand":
        return cls(
            zone_id=zone.zone_id,
            tendon_system=zone.tendon_system,
            tributary_width_m=zone.tributary_width_m,
            strands_per_duct=zone.strands_per_duct,
            design_status=zone.design_status,
        )


def build_systems(strand_rows: list[dict[str, Any]], duct_rows: list[dict[str, Any]]) -> dict[str, TendonSystem]:
    systems: dict[str, TendonSystem] = {}
    for name in sorted(ALLOWED_SYSTEMS):
        systems[name] = TendonSystem.from_rows(name, strand_rows, duct_rows)
    return systems


def build_zones(rows: list[dict[str, Any]]) -> list[TendonZone]:
    return [TendonZone.from_row(row) for row in rows]


def _find_row(rows: list[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    for row in rows:
        if str(row.get(key, "")).strip() == value:
            return row
    return {}


def _num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


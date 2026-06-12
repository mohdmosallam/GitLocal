"""
HRR / zone helpers. Pure functions, no external dependencies.

HRR% = (HR - 45) / (191 - 45) * 100
HR from HRR%: HR = 45 + pct/100 * (191 - 45)
"""

REST_HR = 45
MAX_HR = 191
HRR_RANGE = MAX_HR - REST_HR  # 146


def hr_to_hrr(hr: int | float, rest_hr: int = REST_HR, max_hr: int = MAX_HR) -> float:
    """Convert absolute HR to %HRR."""
    hrr_range = max_hr - rest_hr
    if hrr_range <= 0:
        return 0.0
    return (hr - rest_hr) / hrr_range * 100.0


def hrr_to_hr(pct: float, rest_hr: int = REST_HR, max_hr: int = MAX_HR) -> float:
    """Convert %HRR to absolute HR."""
    return rest_hr + pct / 100.0 * (max_hr - rest_hr)


_DEFAULT_ZONES = {
    "Z1": (53, 70),
    "Z2": (71, 78),
    "Z3": (79, 82),
    "Z4": (83, 92),
    "Z5": (93, 100),
}


def get_zone(hr: int | float, zones: dict | None = None,
             rest_hr: int = REST_HR, max_hr: int = MAX_HR) -> str | None:
    """Return zone name ('Z1'–'Z5') for a given HR, or None if out of range."""
    if hr is None:
        return None
    pct = hr_to_hrr(hr, rest_hr, max_hr)
    _zones = zones or _DEFAULT_ZONES
    for name, (lo, hi) in _zones.items():
        if lo <= pct <= hi:
            return name
    return None


def zone_boundaries_hr(zones: dict | None = None,
                        rest_hr: int = REST_HR,
                        max_hr: int = MAX_HR) -> dict[str, tuple[float, float]]:
    """Return zone boundaries in absolute HR (bpm)."""
    _zones = zones or _DEFAULT_ZONES
    return {
        name: (hrr_to_hr(lo, rest_hr, max_hr), hrr_to_hr(hi, rest_hr, max_hr))
        for name, (lo, hi) in _zones.items()
    }

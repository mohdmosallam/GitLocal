"""
CSV/XLSX lap + structured-workout parser.
Pure Python + openpyxl. Importable WITHOUT FastAPI.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Any, Optional

try:
    import openpyxl
    _OPENPYXL_AVAILABLE = True
except ImportError:
    _OPENPYXL_AVAILABLE = False

# ── Header synonym table ───────────────────────────────────────────────────────
# Canonical field → set of accepted headers (lower, stripped, whitespace/dot-tolerant)

def _norm_header(h: str) -> str:
    """Normalize a header for matching: lower, strip, collapse whitespace, remove dots."""
    return re.sub(r'\s+', ' ', h.lower().strip().replace('.', ''))

_HEADER_MAP: dict[str, list[str]] = {
    "lap_index":        ["laps", "lap", "interval", "#", "split"],
    "step_type":        ["step type", "type", "intensity"],
    "distance_km":      ["distance", "distance (km)", "dist", "distance km",
                         "distance (mi)", "distance (miles)", "distance mi"],
    "duration_sec":     ["time", "duration", "moving time", "elapsed time", "lap time"],
    "pace_sec_per_km":  ["avg pace", "avg pace min/km", "pace", "avg pace (min/km)",
                         "avg pace (min/mi)", "avg pace min/mi"],
    "avg_hr":           ["avg hr", "average hr", "avg heart rate", "hr"],
    "max_hr":           ["max hr", "maximum hr", "max heart rate"],
    "avg_cadence_spm":  ["avg run cadence", "avg cadence", "cadence",
                         "avg run cadence (spm)"],
    "avg_power_w":      ["avg power", "power", "avg power (w)"],
    "avg_temp_c":       ["avg temperature", "temperature", "temp", "avg temp (°c)",
                         "avg temp (c)", "avg temp"],
}

# Headers that indicate miles (trigger unit conversion)
_MILES_HEADERS = {"distance (mi)", "distance (miles)", "distance mi"}
# Pace min/mi headers
_PACE_MI_HEADERS = {"avg pace (min/mi)", "avg pace min/mi"}

# Step-type synonym detection: any header matching step_type → structured_workout
_STEP_TYPE_NORMALIZED = set(_HEADER_MAP["step_type"])

# Summary/total row labels
_SUMMARY_LABELS = {"summary", "total", "totals"}

# Step type normalization
_STEP_TYPE_MAP = {
    "warm up": "WarmUp",
    "warmup": "WarmUp",
    "warm-up": "WarmUp",
    "run": "Run",
    "rest": "Rest",
    "recovery": "Rest",
    "cool down": "CoolDown",
    "cooldown": "CoolDown",
    "cool-down": "CoolDown",
}

# Missing value markers
_NULL_MARKERS = {"--", "-", "", "n/a", "na", "null", "none"}


def _is_null(val: Any) -> bool:
    if val is None:
        return True
    s = str(val).strip()
    return s.lower() in _NULL_MARKERS


def _parse_float(val: Any) -> Optional[float]:
    """Parse float; handle comma-decimal, strip non-numeric suffixes."""
    if _is_null(val):
        return None
    s = str(val).strip()
    # Strip degree/unit suffixes
    s = re.sub(r'[°℃cC°F\s]+$', '', s).strip()
    if not s:
        return None
    # Comma-decimal: ^\d+,\d+$ with no thousands grouping
    if re.match(r'^\d+,\d+$', s):
        s = s.replace(',', '.')
    else:
        # Thousands comma: 1,234.5 → strip thousands comma
        if re.match(r'^\d{1,3}(,\d{3})+(\.\d+)?$', s):
            s = s.replace(',', '')
    try:
        return float(s)
    except ValueError:
        return None


def _parse_int(val: Any) -> Optional[int]:
    f = _parse_float(val)
    if f is None:
        return None
    return round(f)


def _parse_duration(val: Any) -> Optional[int]:
    """Parse duration: mm:ss, h:mm:ss, hh:mm:ss, bare seconds. Returns integer seconds."""
    if _is_null(val):
        return None
    s = str(val).strip()
    if not s:
        return None
    # Try bare number
    try:
        return round(float(s))
    except ValueError:
        pass
    # Split on ':'
    parts = s.split(':')
    if len(parts) == 2:
        # mm:ss or mm:ss.t
        try:
            m = int(parts[0])
            sec_f = float(parts[1])
            return m * 60 + round(sec_f)
        except ValueError:
            return None
    elif len(parts) == 3:
        # h:mm:ss or hh:mm:ss
        try:
            h = int(parts[0])
            m = int(parts[1])
            sec_f = float(parts[2])
            return h * 3600 + m * 60 + round(sec_f)
        except ValueError:
            return None
    return None


def _parse_pace(val: Any, miles: bool = False) -> Optional[float]:
    """Parse mm:ss pace → sec/km. Returns float or None."""
    if _is_null(val):
        return None
    sec = _parse_duration(val)
    if sec is None:
        return None
    if miles:
        sec = sec / 1.60934
    return float(sec)


def _parse_step_type(val: Any) -> Optional[str]:
    if _is_null(val):
        return None
    s = str(val).strip().lower()
    return _STEP_TYPE_MAP.get(s)


def _map_headers(raw_headers: list[str]) -> tuple[dict[str, int], bool, bool, bool]:
    """
    Map raw headers to canonical field names.
    Returns:
        col_map: {canonical_field: column_index}
        is_structured: True if any step_type header found
        miles_dist: True if distance is in miles
        miles_pace: True if pace is in min/mi
    """
    col_map: dict[str, int] = {}
    is_structured = False
    miles_dist = False
    miles_pace = False

    for i, raw in enumerate(raw_headers):
        norm = _norm_header(raw)
        for canonical, synonyms in _HEADER_MAP.items():
            if norm in [_norm_header(s) for s in synonyms]:
                if canonical not in col_map:
                    col_map[canonical] = i
                if canonical == "step_type":
                    is_structured = True
                if canonical == "distance_km" and norm in [_norm_header(s) for s in _MILES_HEADERS]:
                    miles_dist = True
                if canonical == "pace_sec_per_km" and norm in [_norm_header(s) for s in _PACE_MI_HEADERS]:
                    miles_pace = True
                break

    return col_map, is_structured, miles_dist, miles_pace


def _row_to_lap(
    row: list[Any],
    col_map: dict[str, int],
    lap_index: int,
    miles_dist: bool = False,
    miles_pace: bool = False,
) -> Optional[dict]:
    """Convert a data row to a lap dict. Returns None for summary/skip rows."""

    def get(field: str) -> Any:
        idx = col_map.get(field)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    # Skip summary rows
    lap_label = get("lap_index")
    if lap_label is not None and str(lap_label).strip().lower() in _SUMMARY_LABELS:
        return None

    step_type = _parse_step_type(get("step_type"))

    dist_raw = get("distance_km")
    dist = _parse_float(dist_raw)
    if dist is not None and miles_dist:
        dist = dist * 1.60934

    dur = _parse_duration(get("duration_sec"))
    pace = _parse_pace(get("pace_sec_per_km"), miles=miles_pace)

    # If no pace but we have dist/dur, compute
    if pace is None and dist and dist > 0 and dur and dur > 0:
        pace = dur / dist

    avg_hr = _parse_int(get("avg_hr"))
    max_hr = _parse_int(get("max_hr"))
    cadence = _parse_int(get("avg_cadence_spm"))
    power = _parse_int(get("avg_power_w"))
    temp = _parse_float(get("avg_temp_c"))

    return {
        "lap_index": lap_index,
        "step_type": step_type,
        "distance_km": round(dist, 4) if dist is not None else None,
        "duration_sec": dur,
        "pace_sec_per_km": round(pace, 2) if pace is not None else None,
        "avg_hr": avg_hr,
        "max_hr": max_hr,
        "avg_cadence_spm": cadence,
        "avg_power_w": power,
        "avg_temp_c": round(temp, 1) if temp is not None else None,
    }


def _rollup(laps: list[dict]) -> dict:
    """Compute activity-level rollup from laps."""
    total_dist = sum(l["distance_km"] or 0.0 for l in laps)
    total_dur = sum(l["duration_sec"] or 0 for l in laps)

    # Duration-weighted HR
    hr_num = sum((l["avg_hr"] or 0) * (l["duration_sec"] or 0)
                 for l in laps if l.get("avg_hr") is not None)
    hr_den = sum(l["duration_sec"] or 0
                 for l in laps if l.get("avg_hr") is not None)
    avg_hr = round(hr_num / hr_den) if hr_den > 0 else None

    max_hr = None
    for l in laps:
        mhr = l.get("max_hr")
        if mhr is not None:
            max_hr = max(max_hr, mhr) if max_hr is not None else mhr

    # Duration-weighted cadence
    cad_num = sum((l["avg_cadence_spm"] or 0) * (l["duration_sec"] or 0)
                  for l in laps if l.get("avg_cadence_spm") is not None)
    cad_den = sum(l["duration_sec"] or 0
                  for l in laps if l.get("avg_cadence_spm") is not None)
    avg_cadence = round(cad_num / cad_den) if cad_den > 0 else None

    # Duration-weighted power
    pow_num = sum((l["avg_power_w"] or 0) * (l["duration_sec"] or 0)
                  for l in laps if l.get("avg_power_w") is not None)
    pow_den = sum(l["duration_sec"] or 0
                  for l in laps if l.get("avg_power_w") is not None)
    avg_power = round(pow_num / pow_den) if pow_den > 0 else None

    # Duration-weighted temp
    temp_num = sum((l["avg_temp_c"] or 0.0) * (l["duration_sec"] or 0)
                   for l in laps if l.get("avg_temp_c") is not None)
    temp_den = sum(l["duration_sec"] or 0
                   for l in laps if l.get("avg_temp_c") is not None)
    avg_temp = round(temp_num / temp_den, 1) if temp_den > 0 else None

    avg_pace = round(total_dur / total_dist, 2) if total_dist > 0 else None

    return {
        "distance_km": round(total_dist, 4),
        "duration_sec": total_dur,
        "avg_pace_sec_per_km": avg_pace,
        "avg_hr": avg_hr,
        "max_hr": max_hr,
        "avg_cadence_spm": avg_cadence,
        "avg_power_w": avg_power,
        "avg_temp_c": avg_temp,
    }


def _parse_rows(
    headers: list[str],
    data_rows: list[list[Any]],
    activity_date: Optional[str] = None,
) -> dict:
    """
    Parse a set of rows (headers + data rows) into laps + activity rollup.
    Returns: { format: str, laps: [...], activity: {...}, errors: [...] }
    """
    col_map, is_structured, miles_dist, miles_pace = _map_headers(headers)

    # Validate: need at least one useful column
    useful = {"distance_km", "duration_sec"} & col_map.keys()
    if not useful and not col_map:
        unmatched = [h for h in headers if h.strip()]
        return {
            "error": "VALIDATION",
            "message": "No recognizable columns found.",
            "unmatched_headers": unmatched,
        }

    laps: list[dict] = []
    lap_index = 1
    errors: list[str] = []

    for row in data_rows:
        # Skip blank rows
        if all(_is_null(cell) for cell in row):
            continue
        try:
            lap = _row_to_lap(row, col_map, lap_index, miles_dist, miles_pace)
        except Exception as e:
            errors.append(f"Row {lap_index}: {e}")
            continue
        if lap is None:
            continue  # summary row
        laps.append(lap)
        lap_index += 1

    if not laps:
        return {
            "error": "VALIDATION",
            "message": "No data rows parsed.",
            "unmatched_headers": [],
        }

    rollup = _rollup(laps)

    # Extract date from first lap's date field if present
    date_col_idx = None
    for header_idx, h in enumerate(headers):
        if _norm_header(h) in ("date", "activity date", "start date"):
            date_col_idx = header_idx
            break

    start_date_local = activity_date
    if start_date_local is None:
        # Try first data row date column
        if date_col_idx is not None and data_rows:
            start_date_local = str(data_rows[0][date_col_idx]).strip()

    if start_date_local is None:
        return {
            "error": "VALIDATION",
            "message": "No activity date. Provide 'activity_date' form parameter.",
            "unmatched_headers": [],
        }

    start_time_utc = f"{start_date_local}T00:00:00Z"

    activity = {
        "source": "upload",
        "start_time_utc": start_time_utc,
        "start_date_local": start_date_local,
        **rollup,
    }

    fmt = "structured_workout" if is_structured else "simple_lap"

    return {
        "format": fmt,
        "laps": laps,
        "activity": activity,
        "errors": errors,
    }


def parse_csv(
    content: bytes | str,
    activity_date: Optional[str] = None,
) -> dict:
    """Parse CSV bytes/str into { format, laps, activity } or { error, ... }."""
    if isinstance(content, bytes):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
    else:
        text = content

    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return {"error": "VALIDATION", "message": "Empty file.", "unmatched_headers": []}

    # Find first non-empty row as headers
    header_row_idx = 0
    for i, row in enumerate(rows):
        if any(c.strip() for c in row):
            header_row_idx = i
            break

    headers = [c.strip() for c in rows[header_row_idx]]
    data_rows = [list(row) for row in rows[header_row_idx + 1:]]

    return _parse_rows(headers, data_rows, activity_date)


def parse_xlsx(
    content: bytes,
    activity_date: Optional[str] = None,
) -> dict:
    """Parse XLSX bytes into { format, laps, activity } or { error, ... }."""
    if not _OPENPYXL_AVAILABLE:
        return {"error": "VALIDATION", "message": "openpyxl not installed.", "unmatched_headers": []}

    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    ws = wb.active

    rows = []
    for row in ws.iter_rows(values_only=True):
        rows.append(list(row))

    if not rows:
        return {"error": "VALIDATION", "message": "Empty workbook.", "unmatched_headers": []}

    # Find first non-empty row as headers
    header_row_idx = 0
    for i, row in enumerate(rows):
        if any(c is not None and str(c).strip() for c in row):
            header_row_idx = i
            break

    headers = [str(c).strip() if c is not None else "" for c in rows[header_row_idx]]
    data_rows = rows[header_row_idx + 1:]

    return _parse_rows(headers, data_rows, activity_date)


def parse_file(
    filename: str,
    content: bytes,
    activity_date: Optional[str] = None,
) -> dict:
    """Dispatch to CSV or XLSX parser based on filename extension."""
    lower = filename.lower()
    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        return parse_xlsx(content, activity_date)
    return parse_csv(content, activity_date)

"""
Configuration: env loading, defaults, derived paths.
All other modules import from here; never call os.environ directly.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv optional at import time

# ── credentials ────────────────────────────────────────────────────────────────
GARMIN_EMAIL: str = os.environ.get("GARMIN_EMAIL", "").strip()
GARMIN_PASSWORD: str = os.environ.get("GARMIN_PASSWORD", "").strip()

# ── server ─────────────────────────────────────────────────────────────────────
HOST: str = os.environ.get("HOST", "0.0.0.0")
PORT: int = int(os.environ.get("PORT", "8765"))

# ── paths ──────────────────────────────────────────────────────────────────────
_APP_ROOT = Path(__file__).parent.parent  # RUNNING_COACH_APP/


def _resolve_data_dir() -> Path:
    return Path(os.environ.get("DATA_DIR", str(_APP_ROOT / "data"))).resolve()


DATA_DIR: Path = _resolve_data_dir()
DB_PATH: Path = DATA_DIR / "running_coach.db"
GARTH_DIR: Path = DATA_DIR / "garth"

# ── timezone ───────────────────────────────────────────────────────────────────
TZ: str = os.environ.get("TZ", "Asia/Qatar")

# ── athlete constants (seeded, but available for pure-function modules) ─────────
REST_HR: int = 45
MAX_HR: int = 191
LTHR: int = 173
ATHLETE_WEIGHT_KG: float = 87.0

MARATHON_KM: float = 42.195
HALF_KM: float = 21.0975
RIEGEL_EXP: float = 1.06

# ── goal race ──────────────────────────────────────────────────────────────────
GOAL_RACE_NAME: str = "Ooredoo Marathon"
GOAL_RACE_DATE: str = "2027-01-17"
GOAL_TARGET_SEC: int = 12300   # 3:25:00
GOAL_STRETCH_SEC: int = 11700  # 3:15:00

# Half goal_line_sec: Riegel of marathon goal → 12300*(21.0975/42.195)^1.06 ≈ 5897
HALF_GOAL_LINE_SEC: int = 5897


def sync_backfill_days() -> int:
    """How far the first Garmin sync reaches back (days). Env-overridable."""
    try:
        return max(1, int(os.environ.get("SYNC_BACKFILL_DAYS", "365")))
    except ValueError:
        return 365


def ensure_data_dir() -> None:
    """Create DATA_DIR and GARTH_DIR if they don't exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    GARTH_DIR.mkdir(parents=True, exist_ok=True)


def reload_from_env() -> None:
    """Re-read credentials from environment (used by CLI after .env prompt)."""
    global GARMIN_EMAIL, GARMIN_PASSWORD
    GARMIN_EMAIL = os.environ.get("GARMIN_EMAIL", "").strip()
    GARMIN_PASSWORD = os.environ.get("GARMIN_PASSWORD", "").strip()

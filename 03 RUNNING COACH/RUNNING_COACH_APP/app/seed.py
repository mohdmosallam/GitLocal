"""
Seeds settings, plan_phases, weight_targets, glide_path on first run.
Idempotent: uses INSERT OR IGNORE / INSERT OR REPLACE for settings.
"""
import json
import sqlite3


_ZONES_JSON = json.dumps({
    "Z1": [53, 70],
    "Z2": [71, 78],
    "Z3": [79, 82],
    "Z4": [83, 92],
    "Z5": [93, 100],
})

_PLAN_PHASES = [
    # (name, start_date, end_date, weekly_min_km, weekly_max_km, long_run_max_km, notes, sort_order)
    ("Rebuild",           "2026-06-01", "2026-06-28",  30.0, 40.0, None, None, 1),
    ("Summer Maintain",   "2026-06-29", "2026-08-13",  45.0, 55.0, None, None, 2),
    ("Vacation",          "2026-08-14", "2026-09-01",  15.0, 25.0, None, None, 3),
    ("Base Build",        "2026-09-02", "2026-10-18",  50.0, 65.0, None, None, 4),
    ("Marathon Specific", "2026-10-19", "2026-12-06",  65.0, 80.0, 32.0, None, 5),
    ("Peak",              "2026-12-07", "2027-01-03",  70.0, 85.0, None, None, 6),
    ("Taper",             "2027-01-04", "2027-01-16",  None, None, None, "taper", 7),
]

_WEIGHT_TARGETS = [
    ("2026-08-13", 84.0),
    ("2026-10-18", 83.0),
]

_GLIDE_PATH = [
    # (race, point_date, target_sec)
    ("marathon", "2026-06-01", 13200),
    ("marathon", "2027-01-17", 12300),
    ("half",     "2026-06-01", 6300),
    ("half",     "2027-01-17", 5897),
]


def run(conn: sqlite3.Connection) -> None:
    """Seed all reference data. Safe to call multiple times (idempotent)."""

    # ── settings (single row, id=1) ────────────────────────────────────────────
    conn.execute(
        """
        INSERT OR IGNORE INTO settings
            (id, rest_hr, max_hr, lthr, weight_kg, timezone,
             goal_race_name, goal_race_date, goal_target_sec, goal_stretch_sec, zones_json)
        VALUES (1, 45, 191, 173, 87.0, 'Asia/Qatar',
                'Ooredoo Marathon', '2027-01-17', 12300, 11700, ?)
        """,
        (_ZONES_JSON,),
    )

    # ── sync_state (single row, id=1) ──────────────────────────────────────────
    conn.execute(
        "INSERT OR IGNORE INTO sync_state (id, state) VALUES (1, 'NO_CREDS')"
    )

    # ── plan_phases (seed only if table is empty) ──────────────────────────────
    existing_count = conn.execute("SELECT COUNT(*) FROM plan_phases").fetchone()[0]
    if existing_count == 0:
        for phase in _PLAN_PHASES:
            conn.execute(
                """
                INSERT INTO plan_phases
                    (name, start_date, end_date, weekly_min_km, weekly_max_km,
                     long_run_max_km, notes, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                phase,
            )

    # ── weight_targets ─────────────────────────────────────────────────────────
    for target_date, target_kg in _WEIGHT_TARGETS:
        conn.execute(
            "INSERT OR IGNORE INTO weight_targets (target_date, target_kg) VALUES (?, ?)",
            (target_date, target_kg),
        )

    # ── glide_path ─────────────────────────────────────────────────────────────
    for race, point_date, target_sec in _GLIDE_PATH:
        conn.execute(
            """
            INSERT OR IGNORE INTO glide_path (race, point_date, target_sec)
            VALUES (?, ?, ?)
            """,
            (race, point_date, target_sec),
        )

    conn.commit()

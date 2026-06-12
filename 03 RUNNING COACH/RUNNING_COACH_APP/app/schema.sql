-- AI Running Coach — full DDL
-- Applied idempotently on startup via CREATE TABLE IF NOT EXISTS.

-- ---------- settings (single-row config + editable target) ----------
CREATE TABLE IF NOT EXISTS settings (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    rest_hr         INTEGER NOT NULL DEFAULT 45,
    max_hr          INTEGER NOT NULL DEFAULT 191,
    lthr            INTEGER NOT NULL DEFAULT 173,
    weight_kg       REAL    NOT NULL DEFAULT 87.0,
    timezone        TEXT    NOT NULL DEFAULT 'Asia/Qatar',
    goal_race_name  TEXT    NOT NULL DEFAULT 'Ooredoo Marathon',
    goal_race_date  TEXT    NOT NULL DEFAULT '2027-01-17',
    goal_target_sec INTEGER NOT NULL DEFAULT 12300,
    goal_stretch_sec INTEGER NOT NULL DEFAULT 11700,
    zones_json      TEXT    NOT NULL
);

-- ---------- activities ----------
CREATE TABLE IF NOT EXISTS activities (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    garmin_activity_id  INTEGER UNIQUE,
    source              TEXT NOT NULL CHECK (source IN ('garmin','upload')),
    title               TEXT,
    start_time_utc      TEXT NOT NULL,
    start_date_local    TEXT NOT NULL,
    distance_km         REAL NOT NULL,
    duration_sec        INTEGER NOT NULL,
    avg_pace_sec_per_km REAL,
    avg_hr              INTEGER,
    max_hr              INTEGER,
    avg_cadence_spm     INTEGER,
    avg_power_w         INTEGER,
    avg_temp_c          REAL,
    activity_type       TEXT NOT NULL DEFAULT 'easy'
                        CHECK (activity_type IN ('easy','long','interval','tempo','race')),
    type_overridden     INTEGER NOT NULL DEFAULT 0  CHECK (type_overridden IN (0,1)),
    is_quality          INTEGER NOT NULL DEFAULT 0  CHECK (is_quality IN (0,1)),
    heat_violation      TEXT,
    raw_json            TEXT,
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE INDEX IF NOT EXISTS ix_activities_date   ON activities(start_date_local);
CREATE INDEX IF NOT EXISTS ix_activities_type   ON activities(activity_type);
CREATE INDEX IF NOT EXISTS ix_activities_garmin ON activities(garmin_activity_id);
CREATE INDEX IF NOT EXISTS ix_activities_dedupe ON activities(start_date_local, distance_km);

-- ---------- laps ----------
CREATE TABLE IF NOT EXISTS laps (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id     INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    lap_index       INTEGER NOT NULL,
    step_type       TEXT,
    distance_km     REAL,
    duration_sec    INTEGER,
    pace_sec_per_km REAL,
    avg_hr          INTEGER,
    max_hr          INTEGER,
    avg_cadence_spm INTEGER,
    avg_power_w     INTEGER,
    avg_temp_c      REAL,
    UNIQUE(activity_id, lap_index)
);
CREATE INDEX IF NOT EXISTS ix_laps_activity ON laps(activity_id);

-- ---------- sync_state (single row state machine) ----------
CREATE TABLE IF NOT EXISTS sync_state (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    state           TEXT NOT NULL DEFAULT 'NO_CREDS'
                    CHECK (state IN ('NO_CREDS','NEEDS_MFA','TOKEN_EXPIRED','SYNC_OK','SYNC_FAILED')),
    last_sync_utc   TEXT,
    last_error      TEXT,
    activities_last_run INTEGER NOT NULL DEFAULT 0
);

-- ---------- sync_log (append-only audit) ----------
CREATE TABLE IF NOT EXISTS sync_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    trigger     TEXT NOT NULL CHECK (trigger IN ('startup','manual','scheduled','cli')),
    state_after TEXT NOT NULL,
    new_activities INTEGER NOT NULL DEFAULT 0,
    message     TEXT
);
CREATE INDEX IF NOT EXISTS ix_synclog_ts ON sync_log(ts_utc);

-- ---------- plan_phases ----------
CREATE TABLE IF NOT EXISTS plan_phases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    start_date      TEXT NOT NULL,
    end_date        TEXT NOT NULL,
    weekly_min_km   REAL,
    weekly_max_km   REAL,
    long_run_max_km REAL,
    notes           TEXT,
    sort_order      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_phases_dates ON plan_phases(start_date, end_date);

-- ---------- weight_log ----------
CREATE TABLE IF NOT EXISTS weight_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    log_date    TEXT NOT NULL UNIQUE,
    weight_kg   REAL NOT NULL,
    note        TEXT
);
CREATE INDEX IF NOT EXISTS ix_weight_date ON weight_log(log_date);

-- ---------- weight_targets (seeded milestones) ----------
CREATE TABLE IF NOT EXISTS weight_targets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    target_date TEXT NOT NULL UNIQUE,
    target_kg   REAL NOT NULL
);

-- ---------- glide_path ----------
CREATE TABLE IF NOT EXISTS glide_path (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    race        TEXT NOT NULL CHECK (race IN ('marathon','half')),
    point_date  TEXT NOT NULL,
    target_sec  INTEGER NOT NULL,
    UNIQUE(race, point_date)
);
CREATE INDEX IF NOT EXISTS ix_glide_race ON glide_path(race, point_date);

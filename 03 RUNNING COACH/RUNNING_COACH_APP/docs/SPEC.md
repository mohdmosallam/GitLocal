# AI Running Coach — Implementation Specification

Version: 1.0
Status: LOCKED for Phase B implementation
Audience: mid-level implementer. Follow exactly; do not improvise algorithms or constants.

---

## 0. Locked engineering constants

These are authoritative. Never recompute or substitute alternatives.

| Constant | Value | Use |
|---|---|---|
| Riegel exponent | `1.06` | finish-time projection |
| Marathon distance | `42.195` km | projection target |
| Half-marathon distance | `21.0975` km | projection target |
| Tempo HR band | `166–178` bpm | classification + coach fade |
| Aerobic-efficiency HR band | `150–160` bpm | efficiency trend chart |
| Heat: quality threshold | `≥ 34 °C` | heat violation |
| Heat: long threshold | `≥ 38 °C` | heat violation |
| Heat: any-run threshold | `≥ 38 °C AND > 6 km` | heat violation |
| HRR percent | `(HR − 45) / (191 − 45) × 100` | zone computation |

Athlete profile (seeded into `settings`):
RestHR 45, MaxHR 191, LTHR 173, weight 87 kg, TZ `Asia/Qatar`.
%HRR zones (inclusive lower, inclusive upper): Z1 53–70, Z2 71–78, Z3 79–82, Z4 83–92, Z5 93–100.
Goal race: Ooredoo Marathon, `2027-01-17`, target window 3:25–3:30, train-for 3:25:00, stretch 3:15:00.

HRR→HR helper (for reference, bpm): `HR = RestHR + pct/100 × (MaxHR − RestHR)`.
With Rest=45, Max=191, HRR-range = 146 bpm. Examples:
Z1 53–70% → 122–147 bpm; Z2 71–78% → 149–159 bpm; Z3 79–82% → 160–165 bpm; Z4 83–92% → 166–179 bpm; Z5 93–100% → 181–191 bpm.

---

## 1. Directory layout

```
RUNNING_COACH_APP/
├── docs/
│   └── SPEC.md
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app factory, lifespan, route mounts, static mount
│   ├── config.py               # env loading, defaults, paths
│   ├── db.py                   # sqlite3 connection helper, migrations runner, row factory
│   ├── schema.sql              # full DDL (section 2), applied idempotently on startup
│   ├── seed.py                 # seeds settings, plan_phases, default glide path
│   ├── models.py               # dataclasses / TypedDicts for activity, lap, etc.
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── sync.py             # /api/sync/*
│   │   ├── upload.py           # /api/upload
│   │   ├── activities.py       # /api/activities*
│   │   ├── dashboard.py        # /api/dashboard/*
│   │   ├── plan.py             # /api/plan
│   │   ├── weight.py           # /api/weight
│   │   └── coach.py            # /api/coach/*
│   ├── services/
│   │   ├── __init__.py
│   │   ├── garmin_sync.py      # garminconnect client, state machine, upsert
│   │   ├── scheduler.py        # asyncio 05:00 Asia/Qatar daily job
│   │   ├── parser.py           # CSV/XLSX lap + structured-workout parsing
│   │   ├── classify.py         # session auto-classification
│   │   ├── riegel.py           # projection math, equivalent-effort, moving avg
│   │   ├── heat.py             # heat-rule engine
│   │   ├── coach_notes.py      # per-session + weekly rule engine
│   │   └── zones.py            # HRR/zone helpers
│   ├── cli/
│   │   ├── __init__.py
│   │   └── garmin_login.py     # interactive first-time MFA login helper
│   └── static/
│       ├── index.html
│       ├── css/app.css         # dark theme tokens
│       ├── js/
│       │   ├── app.js          # router/tab controller, fetch helpers
│       │   ├── charts.js       # Chart.js config builders
│       │   └── api.js          # thin API client
│       └── vendor/
│           └── chart.umd.js    # vendored Chart.js (offline)
├── tests/
│   ├── __init__.py
│   ├── test_parser.py
│   ├── test_riegel.py
│   ├── test_classify.py
│   ├── test_heat.py
│   ├── test_coach.py
│   ├── fixtures/
│   │   ├── lap_simple.csv
│   │   ├── lap_simple.xlsx
│   │   ├── structured_workout.csv
│   │   └── structured_workout.xlsx
│   └── conftest.py
├── data/                       # DATA_DIR volume (gitignored): running_coach.db, garth tokens
│   └── .gitkeep
├── .env.example
├── .gitignore
├── requirements.txt
├── docker-compose.yml
├── Dockerfile
├── run.sh
└── README.md
```

Notes:
- `data/` is the configurable `DATA_DIR` volume; it holds the SQLite DB and the garth token directory. Never commit it.
- `app/static/vendor/chart.umd.js` is the only frontend dependency and must be committed for offline operation.

---

## 2. SQLite DDL

All timestamps stored as ISO-8601 text in UTC (`YYYY-MM-DDTHH:MM:SSZ`) unless a `*_local` date column is named. Dates for grouping (weeks/phases) use the athlete's local date (`Asia/Qatar`, UTC+3, no DST) computed at write time and stored in `start_date_local` (`YYYY-MM-DD`).

`db.py` opens with `PRAGMA foreign_keys=ON;` `PRAGMA journal_mode=WAL;` and a `sqlite3.Row` row factory. `schema.sql` is applied with `CREATE TABLE IF NOT EXISTS` so startup is idempotent.

```sql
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
    goal_target_sec INTEGER NOT NULL DEFAULT 12300,   -- 3:25:00 train-for
    goal_stretch_sec INTEGER NOT NULL DEFAULT 11700,  -- 3:15:00 stretch
    zones_json      TEXT    NOT NULL                  -- JSON: {"Z1":[53,70],...}
);

-- ---------- activities ----------
CREATE TABLE IF NOT EXISTS activities (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    garmin_activity_id  INTEGER UNIQUE,               -- NULL for manual uploads
    source              TEXT NOT NULL CHECK (source IN ('garmin','upload')),
    title               TEXT,
    start_time_utc      TEXT NOT NULL,                -- ISO-8601 UTC
    start_date_local    TEXT NOT NULL,                -- YYYY-MM-DD Asia/Qatar
    distance_km         REAL NOT NULL,
    duration_sec        INTEGER NOT NULL,
    avg_pace_sec_per_km REAL,                          -- duration/distance fallback
    avg_hr              INTEGER,
    max_hr              INTEGER,
    avg_cadence_spm     INTEGER,                        -- steps per minute (single-foot ×2 normalized)
    avg_power_w         INTEGER,
    avg_temp_c          REAL,
    activity_type       TEXT NOT NULL DEFAULT 'easy'   -- auto value
                        CHECK (activity_type IN ('easy','long','interval','tempo','race')),
    type_overridden     INTEGER NOT NULL DEFAULT 0     CHECK (type_overridden IN (0,1)),
    is_quality          INTEGER NOT NULL DEFAULT 0     CHECK (is_quality IN (0,1)),
    heat_violation      TEXT,                           -- NULL or message (section 6)
    raw_json            TEXT,                           -- original garmin/upload payload
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE INDEX IF NOT EXISTS ix_activities_date   ON activities(start_date_local);
CREATE INDEX IF NOT EXISTS ix_activities_type   ON activities(activity_type);
CREATE INDEX IF NOT EXISTS ix_activities_garmin ON activities(garmin_activity_id);
-- dedupe support for uploads (date+distance tolerance, see 2.x):
CREATE INDEX IF NOT EXISTS ix_activities_dedupe ON activities(start_date_local, distance_km);

-- ---------- laps ----------
CREATE TABLE IF NOT EXISTS laps (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    activity_id         INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    lap_index           INTEGER NOT NULL,               -- 1-based, ordered
    step_type           TEXT,                            -- structured exports: WarmUp/Run/Rest/CoolDown; else NULL
    distance_km         REAL,
    duration_sec        INTEGER,
    pace_sec_per_km     REAL,
    avg_hr              INTEGER,
    max_hr              INTEGER,
    avg_cadence_spm     INTEGER,
    avg_power_w         INTEGER,
    avg_temp_c          REAL,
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
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    trigger         TEXT NOT NULL CHECK (trigger IN ('startup','manual','scheduled','cli')),
    state_after     TEXT NOT NULL,
    new_activities  INTEGER NOT NULL DEFAULT 0,
    message         TEXT
);
CREATE INDEX IF NOT EXISTS ix_synclog_ts ON sync_log(ts_utc);

-- ---------- plan_phases ----------
CREATE TABLE IF NOT EXISTS plan_phases (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    start_date      TEXT NOT NULL,                      -- YYYY-MM-DD local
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
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    log_date        TEXT NOT NULL UNIQUE,               -- YYYY-MM-DD local (weekly cadence)
    weight_kg       REAL NOT NULL,
    note            TEXT
);
CREATE INDEX IF NOT EXISTS ix_weight_date ON weight_log(log_date);

-- ---------- weight_targets (seeded milestones) ----------
CREATE TABLE IF NOT EXISTS weight_targets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    target_date     TEXT NOT NULL UNIQUE,
    target_kg       REAL NOT NULL
);

-- ---------- glide_path (editable target finish-time trajectory) ----------
-- One row per anchor point on the projection chart. race ∈ {marathon,half}.
CREATE TABLE IF NOT EXISTS glide_path (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    race            TEXT NOT NULL CHECK (race IN ('marathon','half')),
    point_date      TEXT NOT NULL,                      -- YYYY-MM-DD local
    target_sec      INTEGER NOT NULL,                   -- finish time in seconds
    UNIQUE(race, point_date)
);
CREATE INDEX IF NOT EXISTS ix_glide_race ON glide_path(race, point_date);
```

### 2.x Dedupe / uniqueness strategy

- **Garmin activities:** `garmin_activity_id` is `UNIQUE`. Upsert is keyed on it (section 7.5). Idempotent by construction.
- **Manual uploads:** have no `garmin_activity_id` (NULL). Before insert, the parser queries for a probable duplicate:
  - Same `start_date_local`, AND
  - `ABS(distance_km − candidate.distance_km) ≤ 0.30` km (tolerance = 300 m), AND
  - either `garmin_activity_id IS NOT NULL` (a synced run on that day) or another upload row.
  - Rationale for 300 m: Garmin GPS rounding plus manual lap-sum rounding rarely exceeds this; two genuinely distinct runs on the same calendar day almost never land within 300 m of the same distance.
- If a duplicate is found, the upload row is **skipped** and reported in the upload response under `skipped[]` with reason `"duplicate of activity {id}"`. The synced record is considered authoritative.
- Manual uploads do not get an `UPDATE`; they are insert-or-skip only.

---

## 3. API routes

Base URL prefix: `/api`. All responses `application/json` unless noted. All times in seconds are integers; paces in `sec_per_km` (float). Errors use a uniform envelope:

```json
{ "error": { "code": "STRING_CODE", "message": "human readable", "detail": {} } }
```

Standard error codes: `VALIDATION` (400), `NOT_FOUND` (404), `CONFLICT` (409), `SYNC_STATE` (409, e.g. NEEDS_MFA), `UPSTREAM` (502, garmin failure), `INTERNAL` (500). Routes never raise unhandled exceptions; the FastAPI exception handler maps everything to this envelope.

### 3.1 Sync

**POST `/api/sync/now`** — trigger a foreground sync (trigger=`manual`).
Response 200:
```json
{ "state": "SYNC_OK", "new_activities": 2, "last_sync_utc": "2026-06-12T02:01:11Z" }
```
If state is `NEEDS_MFA` or `NO_CREDS`, sync is not attempted; respond 409:
```json
{ "error": { "code": "SYNC_STATE", "message": "MFA required; run cli garmin_login", "detail": { "state": "NEEDS_MFA" } } }
```

**GET `/api/sync/status`** — current state machine snapshot.
```json
{
  "state": "SYNC_OK",
  "last_sync_utc": "2026-06-12T02:01:11Z",
  "last_error": null,
  "activities_last_run": 2,
  "recent_log": [
    { "ts_utc": "2026-06-12T02:01:11Z", "trigger": "manual", "state_after": "SYNC_OK", "new_activities": 2, "message": "ok" }
  ]
}
```

### 3.2 Upload

**POST `/api/upload`** — multipart form, field `file` = CSV or XLSX. Optional form field `activity_date` (`YYYY-MM-DD`) used when the file has no date column.
Response 200:
```json
{
  "imported": [ { "id": 184, "start_date_local": "2026-06-10", "distance_km": 12.0, "activity_type": "tempo" } ],
  "skipped":  [ { "reason": "duplicate of activity 177", "distance_km": 21.1, "date": "2026-06-07" } ],
  "format_detected": "structured_workout"
}
```
Errors: `VALIDATION` (unparseable headers, no recognizable columns) 400 with `detail.unmatched_headers[]`.

### 3.3 Activities

**GET `/api/activities`** — list, newest first. Query params:
`type` (one of easy/long/interval/tempo/race), `from` (`YYYY-MM-DD`), `to`, `source` (garmin/upload), `limit` (default 100), `offset` (default 0).
```json
{
  "total": 312,
  "items": [
    {
      "id": 184, "garmin_activity_id": 99887766, "source": "garmin",
      "title": "Doha AM Tempo", "start_time_utc": "2026-06-10T03:10:00Z",
      "start_date_local": "2026-06-10", "distance_km": 12.0, "duration_sec": 3360,
      "avg_pace_sec_per_km": 280.0, "avg_hr": 171, "max_hr": 179,
      "avg_cadence_spm": 178, "avg_power_w": 295, "avg_temp_c": 33.5,
      "activity_type": "tempo", "type_overridden": 0, "is_quality": 1,
      "heat_violation": null
    }
  ]
}
```

**GET `/api/activities/{id}`** — full detail with laps.
```json
{
  "activity": { ...as above... },
  "laps": [
    { "lap_index": 1, "step_type": "WarmUp", "distance_km": 2.0, "duration_sec": 660,
      "pace_sec_per_km": 330.0, "avg_hr": 142, "max_hr": 150, "avg_cadence_spm": 168,
      "avg_power_w": 240, "avg_temp_c": 33.0 }
  ],
  "coach_note": { ...section 6 per-session output... }
}
```
404 if not found.

**PUT `/api/activities/{id}/override`** — set manual type override. Body:
```json
{ "activity_type": "tempo" }
```
Effect: set `activity_type`, `type_overridden=1`, recompute `is_quality` (quality = type in {interval,tempo,race}), recompute `heat_violation`. Response: updated activity object. Validation error if type not in enum.
A `type_overridden=1` activity is never re-classified by future auto-runs.

### 3.4 Dashboard

**GET `/api/dashboard/projection?race=marathon`** — `race` ∈ {marathon, half}, default marathon.
```json
{
  "race": "marathon",
  "target_distance_km": 42.195,
  "goal_sec": 12300,
  "stretch_sec": 11700,
  "points": [
    { "date": "2026-06-07", "activity_id": 177, "projected_sec": 12780, "from_distance_km": 21.1, "from_type": "race" }
  ],
  "trend": [ { "date": "2026-06-07", "projected_sec": 12810 } ],     // 3-pt moving avg
  "glide_path": [ { "date": "2026-06-01", "target_sec": 13200 }, { "date": "2027-01-17", "target_sec": 12300 } ],
  "goal_line_sec": 12300
}
```

**PUT `/api/dashboard/projection/glide`** — replace the glide path for one race.
Body:
```json
{ "race": "marathon", "points": [ { "point_date": "2026-06-01", "target_sec": 13200 }, { "point_date": "2027-01-17", "target_sec": 12300 } ] }
```
Effect: transactional delete of that race's rows then insert. Min 2 points; dates ascending; `target_sec > 0`. Response: stored glide path.

**GET `/api/dashboard/weekly`** — weekly volume (all activities), local ISO weeks (Mon–Sun).
```json
{
  "weeks": [
    { "week_start": "2026-06-08", "actual_km": 48.2, "planned_min_km": 45, "planned_max_km": 55, "phase": "Summer Maintain" }
  ]
}
```

**GET `/api/dashboard/efficiency`** — pace at HR 150–160 over time (section 4.6).
```json
{
  "points": [ { "date": "2026-06-10", "activity_id": 184, "pace_sec_per_km": 312.0, "sample_basis": "laps", "n_laps": 4 } ]
}
```

### 3.5 Plan

**GET `/api/plan`** — phases ordered by `sort_order`, each with executed weekly volume rollup.
```json
{
  "phases": [
    { "id":1, "name":"Rebuild", "start_date":"2026-06-01", "end_date":"2026-06-28",
      "weekly_min_km":30, "weekly_max_km":40, "long_run_max_km":null, "notes":null,
      "weeks": [ { "week_start":"2026-06-01", "actual_km": 33.0 } ] }
  ]
}
```

**PUT `/api/plan/{id}`** — edit a phase. Body any subset of editable fields (`name,start_date,end_date,weekly_min_km,weekly_max_km,long_run_max_km,notes`). Returns updated phase.
**POST `/api/plan`** — create a phase. **DELETE `/api/plan/{id}`** — remove.

### 3.6 Weight

**GET `/api/weight`**:
```json
{
  "entries": [ { "id":12, "log_date":"2026-06-07", "weight_kg":85.4, "note":null } ],
  "targets":  [ { "target_date":"2026-08-13", "target_kg":84.0 }, { "target_date":"2026-10-18", "target_kg":83.0 } ]
}
```
**POST `/api/weight`** body `{ "log_date":"2026-06-07", "weight_kg":85.4, "note":null }` — upsert by `log_date` (UNIQUE). **DELETE `/api/weight/{id}`**.

### 3.7 Coach

**GET `/api/coach/notes?activity_id=184`** — per-session assessment (section 6.2). Single object same shape as `coach_note` embedded in activity detail. 404 if activity not found.

**GET `/api/coach/weekly?week_start=2026-06-08`** — weekly summary (section 6.3); default = current local week.
```json
{
  "week_start": "2026-06-08",
  "volume_km": 48.2,
  "prior_volume_km": 38.0,
  "quality_sessions": 3,
  "days_since_rest": 7,
  "warnings": [
    "Volume up 26.8% vs prior week (>20% jump).",
    "3 quality sessions this week (>3 is excessive — monitor).",
    "7 days since last rest day (>6) — schedule recovery."
  ]
}
```

---

## 4. Riegel projection module (`services/riegel.py`)

### 4.1 Core formula
`T2 = T1 × (D2 / D1) ^ 1.06`, where T in seconds, D in km. Exponent locked at 1.06.

### 4.2 Which sessions qualify as projection inputs
A session is a projection input iff `is_quality = 1` (type ∈ {interval, tempo, race}) — easy and long are excluded per F4. Additional gates:
- `distance_km ≥ 3.0` (below this Riegel is unreliable).
- `duration_sec ≥ 600` (≥10 min of effort).
- Has a usable continuous effort segment (defined per type in 4.3).

### 4.3 Equivalent race-effort conversion (ONE method, documented)
Non-race quality sessions are not run at race effort, so projecting their raw time overstates fitness. **Chosen method: HR-anchored equivalent-distance from the session's hardest sustained segment, then Riegel from that segment.**

Algorithm (numbered):
1. If `activity_type == 'race'`: use the whole activity. `T1 = duration_sec`, `D1 = distance_km`. Skip to step 6.
2. Otherwise build the **effort segment**:
   - For `tempo`: the contiguous set of laps whose `avg_hr` is in 166–178 (tempo band). Sum their `distance_km` → `D1`, `duration_sec` → `T1`.
   - For `interval`: the work laps only (`step_type='Run'`, or if unstructured, laps with `avg_hr ≥ 166`). Sum distance → `D1`, time → `T1`. Recoveries excluded.
3. If no laps (activity-level only) or segment `D1 < 2.0` km: fall back to whole-activity distance/time but multiply effort by the **race-effort factor** in step 5.
4. Require segment `T1 ≥ 600 s`; else the session does not qualify (drop it).
5. **Race-effort factor.** Quality segments are run near but not at maximal race effort. Convert the segment to an equivalent *race-pace* time by scaling pace toward the athlete's threshold. Using HR ratio:
   - `effort_ratio = clamp(segment_avg_hr / LTHR, 0.92, 1.06)` (LTHR=173).
   - `T1_adj = T1 × effort_ratio` if `segment_avg_hr < LTHR` is **false**; precisely: `T1_adj = T1 × (LTHR / segment_avg_hr)`.
     - If segment HR < LTHR (run easier than threshold) → ratio >1 → time inflated → slower projection (correct: they were below race effort).
     - If segment HR > LTHR → ratio <1 → faster projection.
   - Clamp `LTHR/segment_avg_hr` to `[0.94, 1.06]` to avoid wild extrapolation; if `segment_avg_hr` is NULL, set ratio = 1.0 and flag caveat.
6. Project: `projected_sec = round( T1_adj × (TARGET_KM / D1) ^ 1.06 )`, `TARGET_KM` = 42.195 or 21.0975.
7. **Caveat (documented):** races project directly; non-races use an HR-scaled threshold approximation that assumes `avg_hr` reflects sustained effort. Sessions with missing HR get ratio=1.0 and are still plotted but the API marks `from_type` and the implementer must not treat NULL-HR projections as high confidence. This is a single, defensible heuristic; do not add alternatives.

`projected_sec` is computed per qualifying activity → one `points[]` entry (chronological by `start_date_local`).

### 4.4 Moving average (trend)
3-point simple moving average over the chronologically ordered `points[].projected_sec`:
- For index i (0-based), `trend[i] = mean(projected[max(0,i-2)..i])` (trailing window, partial at the start: point 0 = itself, point 1 = mean of first two).
- Round to nearest second. Emitted as `trend[]` aligned to the same dates. This is the **navy** line.

### 4.5 Glide path storage/edit semantics
- Stored in `glide_path` per race as ordered anchor points (≥2). The chart draws straight segments between anchors (linear interpolation); the frontend does not interpolate server-side — it plots the anchors and lets Chart.js connect them.
- Default seed (marathon): `(2026-06-01, 13200)` … `(2027-01-17, 12300)`. Half seed: `(2026-06-01, 6300)`, `(2027-01-17, 5850)` (≈1:45 → 1:37:30; derived from marathon goal via Riegel for consistency, editable).
- Editing replaces the full set transactionally (PUT in 3.4). This is the **pink editable** line.
- The **red dashed goal line** is a horizontal line at `goal_sec` (12300 marathon; for half, Riegel-equivalent of marathon goal = `12300 × (21.0975/42.195)^1.06 = 5897 s`, rounded → store/display 5897). Provided in response as `goal_line_sec`.

### 4.6 Efficiency metric (`/api/dashboard/efficiency`)
For each activity (any type), compute pace at HR 150–160:
1. Prefer laps: select laps with `avg_hr` in [150,160] and `pace_sec_per_km` not null. If `n ≥ 1`: `pace = distance_weighted_mean(pace)`, `sample_basis="laps"`, `n_laps=n`.
2. Else if activity `avg_hr` in [150,160]: use `avg_pace_sec_per_km`, `sample_basis="activity"`.
3. Else: skip the activity (no point).
Lower pace over time at the same HR band = improving efficiency. Plotted as a time series (navy line).

### 4.7 h:mm formatting + reversed axis
- Finish times displayed `H:MM` (e.g., `3:25`) computed `h = sec//3600`, `m = round((sec%3600)/60)`; if m==60 → h+1,m=0. Tooltip shows `H:MM:SS`.
- Y-axis is **reversed** (`reverse: true`) so faster (smaller seconds) appears higher. Tick callback converts seconds→`H:MM` (section 9.4). Y unit is seconds internally; ticks formatted only for display.

---

## 5. Classification algorithm (`services/classify.py`)

Input: an activity with its laps. Output: one of {race, interval, tempo, long, easy}. **Ordered** decision — first match wins. Skipped entirely if `type_overridden=1`.

Helpers:
- `near_max_sustained`: ≥ 60% of `duration_sec` spent (by lap time) in laps with `avg_hr ≥ 0.93 × MaxHR = 178` bpm (Z5 lower ≈181 but classification uses ≥178 to catch race surges) — use `≥ 178`.
- Structured = any lap has non-null `step_type`.

Steps:
1. **race** if title matches the race keyword regex (case-insensitive) `\b(race|marathon|half[\s-]?marathon|10k|5k|parkrun|ooredoo|championship|grand\s?prix|時|competition)\b` **OR** `near_max_sustained` is true AND `distance_km ≥ 5`.
2. **interval** if structured AND there exists ≥1 lap with `step_type='Run'` AND ≥1 lap with `step_type='Rest'`. (Unstructured fallback: ≥3 laps alternating high/low where ≥3 laps have `avg_hr ≥ 166` separated by laps with `avg_hr < 150`.)
3. **long** if `distance_km ≥ 20.0`. (Distance wins over an embedded tempo
   segment: HR drift in heat makes 15–30 min in the tempo band common during
   genuinely easy-paced long runs. Revised 2026-06-12 from the original
   tempo-before-long ordering after real data over-classified tempo.)
4. **tempo** if there is a **sustained 15–30 min segment in HR 166–178** (computed in 5.1).
5. **easy** otherwise.

After type set: `is_quality = 1` iff type ∈ {interval, tempo, race}; else 0.

### 5.1 Sustained 15–30 min at HR 166–178 (tempo detection)
1. If laps exist: walk laps in order; accumulate maximal contiguous runs of laps where `avg_hr` ∈ [166,178].
2. For each contiguous run, sum `duration_sec` → `seg_sec`.
3. Tempo if any `seg_sec` ∈ [900, 1800] (15–30 min). If `seg_sec > 1800` and HR stays in band, still classify tempo (sustained threshold effort).
4. If no laps: use activity-level — tempo if `avg_hr` ∈ [166,178] AND `duration_sec` ∈ [900, 2400].
Edge: missing HR everywhere → cannot be tempo (falls through to long/easy).

Race keyword list (literal, case-insensitive whole-word): `race, marathon, half marathon, half-marathon, halfmarathon, 5k, 10k, parkrun, ooredoo, championship, grand prix, competition, time trial, tt`.

---

## 6. Heat-rules + coach-notes engines

### 6.1 Heat rules (`services/heat.py`)
Input: activity (after classification). Output: `heat_violation` text or NULL. Uses `avg_temp_c` (NULL temp → no violation, returns NULL). Checks in order; first match wins, message stored:
1. If `is_quality=1` AND `avg_temp_c ≥ 34`: `"Heat: quality session at {temp}°C (≥34°C limit)."`
2. If `activity_type='long'` AND `avg_temp_c ≥ 38`: `"Heat: long run at {temp}°C (≥38°C limit)."`
3. If `avg_temp_c ≥ 38` AND `distance_km > 6`: `"Heat: {dist} km run at {temp}°C (>6 km above 38°C)."`
Else NULL. `{temp}` formatted to 1 decimal, `{dist}` to 1 decimal.

### 6.2 Per-session coach notes (`services/coach_notes.py`)
"Last similar session" = the most recent prior activity (by `start_date_local`, then `start_time_utc`) with the **same `activity_type`** and `distance_km` within ±25% of current. If none, comparisons that need it are omitted (note still returns drift/fade flags that are self-contained).

Produce `flags[]` and `summary`:
1. **HR drift at same pace** (vs last similar): for current and prior, take overlapping pace band — compute `avg_hr` of laps whose pace is within ±10 s/km of the session median pace. If `current_hr − prior_hr ≥ 5` bpm: flag `"HR drift +{Δ} bpm at comparable pace vs {prior_date} — possible aerobic decoupling or heat."`
2. **Pace fade across reps/laps** (within session): take the work laps in order (interval Run laps, or all laps for tempo/long). Linear-fit pace vs lap_index OR simpler: compare mean pace of first third vs last third of work laps. If `last_third_pace − first_third_pace ≥ 8` s/km (slower): flag `"Pace fade {Δ} s/km from first to last third — positive split."`
3. **Cadence drop late = fatigue** (within session): mean cadence of last 25% of laps vs first 75%. If `drop > 5` spm: flag `"Cadence dropped {drop} spm in final quarter — fatigue indicator."`
4. `summary`: join non-empty flags with `" "`; if no flags → `"Clean session — no fatigue or drift flags."` Also surface `heat_violation` text if present.

Output object:
```json
{ "activity_id":184, "flags":[ "..." ], "summary":"...", "compared_to":177, "heat_violation": null }
```
All thresholds: HR drift ≥5 bpm; pace fade ≥8 s/km; cadence drop >5 spm; similar-distance window ±25%; same-pace band ±10 s/km of median.

### 6.3 Weekly summary (`/api/coach/weekly`)
Week = local ISO week (Mon 00:00 – Sun 23:59 Asia/Qatar).
1. `volume_km` = sum of `distance_km` for activities in week.
2. `prior_volume_km` = sum for previous week.
3. **Volume jump warning** if `prior_volume_km > 0` AND `(volume − prior)/prior > 0.20`: `"Volume up {pct}% vs prior week (>20% jump)."` (`pct` 1 decimal).
4. **Quality warning** if count of `is_quality=1` activities in week `> 3`: `"{n} quality sessions this week (>3 is excessive — monitor)."` (Note: exactly 3 does not warn; >3 warns, per ">3 quality sessions/week = warning".)
5. **Rest warning**: compute `days_since_rest` = longest run of consecutive calendar days (ending on the most recent activity day or today, whichever the week covers) with ≥1 activity each day, i.e. consecutive training days without a full rest day. If `> 6`: `"{d} days since last rest day (>6) — schedule recovery."`
   - Precise: scan calendar days from the last rest day (a local date in the trailing 14 days with zero activities) to the latest activity date; `days_since_rest` = count of consecutive activity days. If every one of the last 7 days has an activity → `days_since_rest ≥ 7` → warn.
6. Return `warnings[]` (possibly empty), plus the numeric fields shown in 3.7.

---

## 7. Garmin sync design (`services/garmin_sync.py`)

### 7.1 Library + call sequence
Uses `garminconnect` (which wraps `garth`).
1. `Garmin(email, password)` constructed from `.env`.
2. Token reuse: call `garmin.login(tokenstore=GARTH_DIR)` — garth loads persisted OAuth tokens from `GARTH_DIR` if present; otherwise performs full login.
3. On `GarminConnectAuthenticationError` requiring MFA → state `NEEDS_MFA` (interactive MFA only via CLI, section 7.6).
4. On success: pull activities via `garmin.get_activities_by_date(start, end)` where `start = last_sync_local_date − 3 days` (overlap window to catch late uploads), `end = today local`. Filter to running types (`activityType.typeKey` in {`running`,`trail_running`,`treadmill_running`,`track_running`}).
5. For each new activity, fetch detail + laps: `garmin.get_activity_details(id)` and `garmin.get_activity_splits(id)` (lap/split detail: distance, time, pace, avg/max HR, cadence, power, temperature).
6. Map → activities/laps schema; run classify → heat → upsert (7.5).

### 7.2 Token persistence path
`GARTH_DIR = {DATA_DIR}/garth` (default `data/garth/`). Created on first login. Tokens survive restarts so unattended startup/scheduled syncs work without re-entering credentials, as long as tokens are valid.

### 7.3 Sync state machine

States: `NO_CREDS`, `NEEDS_MFA`, `TOKEN_EXPIRED`, `SYNC_OK`, `SYNC_FAILED`.

Transitions (every transition writes `sync_state` and appends `sync_log`; **no path raises to the user**):

| From | Event | To | User-visible |
|---|---|---|---|
| any | `.env` missing GARMIN_EMAIL/PASSWORD | NO_CREDS | "No Garmin credentials configured." |
| NO_CREDS | creds present, login needs MFA | NEEDS_MFA | "Run CLI login (MFA)." |
| any | login raises MFA-required | NEEDS_MFA | "MFA required — run cli garmin_login." |
| any | tokens present but rejected/expired | TOKEN_EXPIRED | "Garmin session expired — re-run CLI login." |
| NEEDS_MFA/TOKEN_EXPIRED | CLI login completes | SYNC_OK | "Connected." |
| SYNC_OK/* | sync run succeeds | SYNC_OK | "Synced N activities." |
| any | network/HTTP/parse error | SYNC_FAILED | "Sync failed: {short reason}." |
| SYNC_FAILED | next successful run | SYNC_OK | "Connected." |

Rules:
- Startup sync and scheduled sync **never** attempt interactive MFA; if state would require MFA they set `NEEDS_MFA` and return.
- All garminconnect exceptions are caught; `last_error` stores a truncated (≤500 char) reason. The app process must never crash from a sync failure.
- `/api/sync/now` returns the resulting state; UI banner reflects `sync_state.state`.

### 7.4 Scheduler (`services/scheduler.py`)
- Implemented as an `asyncio` task started in FastAPI `lifespan`.
- Loop: compute next 05:00 `Asia/Qatar` (UTC+3 fixed, no DST → 02:00 UTC), `await asyncio.sleep(delta)`, run sync with trigger=`scheduled`, repeat.
- Also runs one sync on startup (trigger=`startup`) after DB init/seed.
- Cancelled cleanly on shutdown. Exceptions inside the loop are caught and logged; the loop continues (compute next 05:00 and sleep again).

### 7.5 Per-activity upsert idempotency
- Key: `garmin_activity_id` (UNIQUE).
- `INSERT ... ON CONFLICT(garmin_activity_id) DO UPDATE SET` refreshing mutable fields (title, metrics, temp) BUT **preserving `type_overridden` and the overridden `activity_type`**: the UPDATE sets `activity_type` only when `type_overridden=0`.
- Laps: on update, delete existing laps for the activity then re-insert (laps are immutable from Garmin; simplest correct approach).
- After upsert, re-run classify (only if not overridden) and heat, recompute `is_quality`.

### 7.6 CLI first-time MFA login (`cli/garmin_login.py`)
Interactive script (run `python -m app.cli.garmin_login`):
1. Read GARMIN_EMAIL/PASSWORD from `.env` (prompt if absent).
2. `garmin.login(tokenstore=GARTH_DIR)`; if MFA prompt callback fires, read the code from stdin and submit.
3. On success, tokens persist to `GARTH_DIR`; set `sync_state.state='SYNC_OK'`; print confirmation.
4. On failure print the reason and set `SYNC_FAILED`/`NEEDS_MFA` accordingly. Exit code 0 success, 1 failure.

---

## 8. Parser spec (`services/parser.py`)

Supports CSV and XLSX. Format auto-detection: read header row; if any header matches a Step-Type synonym → **structured_workout**; else **simple_lap**.

### 8.1 Header synonym table (case-insensitive, trimmed, whitespace/`.`-tolerant)

| Canonical field | Accepted headers |
|---|---|
| lap_index | `Laps`, `Lap`, `Interval`, `#`, `Split` |
| step_type | `Step Type`, `Type`, `Intensity` |
| distance_km | `Distance`, `Distance (km)`, `Dist`, `Distance km` |
| duration_sec | `Time`, `Duration`, `Moving Time`, `Elapsed Time`, `Lap Time` |
| pace_sec_per_km | `Avg Pace`, `Avg Pace min/km`, `Pace`, `Avg Pace (min/km)` |
| avg_hr | `Avg HR`, `Average HR`, `Avg Heart Rate`, `HR` |
| max_hr | `Max HR`, `Maximum HR`, `Max Heart Rate` |
| avg_cadence_spm | `Avg Run Cadence`, `Avg Cadence`, `Cadence`, `Avg Run Cadence (spm)` |
| avg_power_w | `Avg Power`, `Power`, `Avg Power (W)` |
| avg_temp_c | `Avg Temperature`, `Temperature`, `Temp`, `Avg Temp (°C)` |
| total/summary row | a row whose lap label is `Summary`, `Total`, or `Totals` |

Distance unit: if header says `mi`/`Miles` → multiply km = miles × 1.60934. Default assume km. Pace unit min/km assumed; min/mi headers → convert sec_per_km = sec_per_mi / 1.60934.

### 8.2 Value parsing rules
- **Missing markers:** `--`, `-`, `` (empty), `N/A` → NULL.
- **Comma decimals:** replace decimal comma with dot when the token matches `^\d+,\d+$` AND there is no thousands grouping; treat `,` as decimal (European exports). Thousands `1,234.5` → strip thousands comma.
- **Duration parsing:** accept `mm:ss` and `h:mm:ss` and `hh:mm:ss`. `mm:ss` → `m*60+s`. `h:mm:ss` → `h*3600+m*60+s`. Bare seconds integer allowed. Fractional seconds `mm:ss.t` → round to int seconds.
- **Pace parsing:** `mm:ss` per km → `m*60+s` sec/km. `--` → NULL.
- **Distance:** float parse after decimal normalization.
- **HR/cadence/power:** int parse; round floats.
- **Temperature:** float; strip `°C`/`C`.

### 8.3 Structured Step Type → laps + is_quality
- Map `Step Type` values: `Warm Up`/`Warmup`→`WarmUp`; `Run`→`Run`; `Rest`/`Recovery`→`Rest`; `Cool Down`/`Cooldown`→`CoolDown`. Stored verbatim canonical in `laps.step_type`.
- Each step row → one lap (lap_index = sequential 1..n over non-summary rows).
- Activity-level rollup from laps: `distance_km = Σ lap distance`; `duration_sec = Σ lap duration`; `avg_hr` = duration-weighted mean of lap HR; `max_hr` = max lap max_hr; `avg_pace` = duration/distance.
- A structured workout containing ≥1 `Run` and ≥1 `Rest` step → classifier yields `interval` → `is_quality=1`. (`is_quality` is always set by the classifier in 5, never directly by the parser.)
- Simple lap tables: each data row → a lap (step_type NULL); rollups identical; classification proceeds normally.

### 8.4 Activity date/start time
- If file has a date column/row, use it. Else use form param `activity_date`. Else error `VALIDATION` "no activity date". `start_time_utc` for uploads with date-only → set to `{date}T00:00:00Z` and `start_date_local = date`.

---

## 9. Frontend (`app/static`)

Single-page app, vanilla JS, tabbed. Chart.js loaded from `static/vendor/chart.umd.js` (UMD global `Chart`). No CDN, no build step.

### 9.1 Tabs
1. **Dashboard** — projection chart, weekly volume bars, efficiency trend.
2. **Sessions** — log table with type filter + per-lap expandable rows.
3. **Plan** — phase table (editable), executed-vs-planned per week.
4. **Weight** — weekly log entry + chart with target markers.
5. **Sync** — status banner, "Sync now" button, recent sync log.

### 9.2 Chart configs

| Chart | Type | Key options |
|---|---|---|
| Projection | `line` (multi-dataset) | actual points (navy markers), 3-pt MA trend (navy line), glide path (pink, editable), goal line (red dashed via a 2-point dataset or annotation). Y reversed time axis (9.4). X = time scale (date). Toggle Marathon/HM re-fetches with `?race=`. |
| Weekly volume | `bar` | X = week_start; Y = km. Optional overlay band for planned min/max (use a translucent bar or two line datasets). |
| Efficiency | `line` | X = date, Y = pace sec/km (reversed so faster=up), tick callback → `m:ss /km`. |
| Weight | `line` | X = date, Y = kg; target points as separate scatter dataset with distinct markers. |

The glide path is editable: clicking a glide anchor lets the user type a new `H:MM`; on save the frontend PUTs `/api/dashboard/projection/glide` and re-renders.

### 9.3 Session table
- Columns: date, title, type (badge), distance, pace, avg HR, temp, heat flag (warning icon), quality badge.
- Filter dropdown by type (calls `/api/activities?type=`).
- Row expands → fetch `/api/activities/{id}` → render laps table + coach note. Type override is a `<select>` that PUTs `/override`.

### 9.4 Reversed time axis + tick callback (projection & efficiency)
```js
scales: {
  y: {
    reverse: true,
    ticks: {
      callback: (v) => {            // v = seconds
        const h = Math.floor(v/3600), m = Math.round((v%3600)/60);
        return h > 0 ? `${h}:${String(m).padStart(2,'0')}`   // H:MM finish time
                     : `${Math.floor(v/60)}:${String(Math.round(v%60)).padStart(2,'0')}`; // m:ss pace
      }
    }
  }
}
```
Tooltips show `H:MM:SS` for finish times.

### 9.5 Dark theme tokens (`css/app.css`)
```
--bg:        #0e1116;
--surface:   #161b22;
--surface-2: #1f2630;
--text:      #e6edf3;
--muted:     #8b949e;
--navy:      #2b4a7e;   /* actual trend / efficiency line */
--pink:      #ff5fa2;   /* editable glide path */
--red:       #ff4d4f;   /* goal line (dashed) */
--accent:    #3fb950;   /* positive / under-target */
--warn:      #d29922;   /* heat + coach warnings */
--grid:      #30363d;   /* chart gridlines */
```
Chart.js global defaults: `Chart.defaults.color = '#e6edf3'; Chart.defaults.borderColor = '#30363d';`.

### 9.6 Responsive layout
- CSS grid; dashboard charts in a 2-column grid that collapses to 1 column below 760px (`@media`).
- Charts use `maintainAspectRatio:false` inside fixed-height (`320px`) responsive containers.
- Tables horizontally scroll on narrow screens (`overflow-x:auto`).

---

## 10. Config / env (`config.py`, `.env.example`)

`.env` keys (loaded via `os.environ`, with `python-dotenv` for local; docker passes env):

| Key | Default | Notes |
|---|---|---|
| `GARMIN_EMAIL` | (empty) | empty → state NO_CREDS |
| `GARMIN_PASSWORD` | (empty) | empty → NO_CREDS |
| `PORT` | `8765` | uvicorn bind port |
| `HOST` | `0.0.0.0` | VPS-ready bind |
| `DATA_DIR` | `./data` | SQLite + garth tokens; docker volume mount |
| `TZ` | `Asia/Qatar` | scheduler + local-date math |

Derived: `DB_PATH = {DATA_DIR}/running_coach.db`, `GARTH_DIR = {DATA_DIR}/garth`.

`.env.example` ships with PORT/HOST/DATA_DIR/TZ filled and Garmin creds blank.

`run.sh`: create venv, `pip install -r requirements.txt`, ensure `DATA_DIR`, run `uvicorn app.main:app --host $HOST --port $PORT`.
`docker-compose.yml`: one service, `build: .`, `ports: "${PORT}:8765"`, `volumes: ./data:/app/data`, `env_file: .env`, `restart: unless-stopped`.

---

## 11. Test plan stub (`tests/`)

### 11.1 Parser tests (`test_parser.py`)
- Simple lap CSV: headers `Laps, Time, Distance, Avg Pace, Avg HR, ...` parse → correct lap count, distances, durations, `avg_pace` 280 s/km from `4:40`.
- Structured CSV: `Step Type` column with WarmUp/Run/Rest/CoolDown → laps get correct `step_type`; activity rolls up; classifier returns `interval`, `is_quality=1`.
- XLSX variants of both (same assertions).
- Value parsing: `--` → NULL; `h:mm:ss` (`1:05:30`→3930) vs `mm:ss` (`45:00`→2700); comma decimal `12,5`→12.5 km; miles header converts to km.
- Dedupe: upload matching an existing synced activity (same date, distance within 0.30 km) → reported in `skipped[]`, not inserted; just outside tolerance (0.31 km) → inserted.
- Summary/Total rows ignored.
- Unmatched headers → `VALIDATION` with `unmatched_headers[]`.

### 11.2 Riegel tests (`test_riegel.py`)
- `T2 = T1 × (D2/D1)^1.06`: 21.0975 km in 1:35:00 → marathon projection equals `5700 × (42.195/21.0975)^1.06` (assert exact rounded seconds).
- Race activity projects directly (no HR scaling).
- Tempo session: HR-scaled equivalent — segment HR below LTHR inflates time (slower projection); HR above LTHR deflates; clamp bounds `[0.94,1.06]` enforced.
- Qualification gates: easy/long excluded; `distance<3` or `duration<600` excluded; NULL-HR non-race → ratio 1.0, still produced.
- 3-point moving average: trailing window, partial at start (point0=self, point1=mean of 2).
- h:mm formatting: 12300→`3:25`; rounding of 12330→`3:26`; minute carry 3599→`1:00`.
- Glide path: PUT replaces, <2 points rejected, goal line marathon=12300, half=5897.

### 11.3 Classification tests (`test_classify.py`)
distance ≥20 → long; structured Run+Rest → interval; 18-min HR-167 segment → tempo; title "Ooredoo" → race; near-max sustained ≥5 km → race; default → easy; override persists and blocks re-classify.

### 11.4 Heat + coach tests
- Heat: quality at 35°C → violation; long at 37°C → none; long at 38°C → violation; 8 km easy at 38°C → violation; NULL temp → none.
- Coach: HR drift ≥5 bpm vs last similar; pace fade ≥8 s/km first→last third; cadence drop >5 spm; weekly volume jump >20%, >3 quality, >6 days since rest.

---

## Appendix A — Seed data (`seed.py`)

Plan phases (sort_order ascending):
1. Rebuild — 2026-06-01 → 2026-06-28 — 30–40 km.
2. Summer Maintain — 2026-06-29 → 2026-08-13 — 45–55 km.
3. Vacation — 2026-08-14 → 2026-09-01 — 15–25 km.
4. Base Build — 2026-09-02 → 2026-10-18 — 50–65 km.
5. Marathon Specific — 2026-10-19 → 2026-12-06 — 65–80 km, long_run_max 32 km.
6. Peak — 2026-12-07 → 2027-01-03 — 70–85 km.
7. Taper — 2027-01-04 → 2027-01-16 — (taper volumes; min/max NULL, notes "taper").

Weight targets: 84.0 kg @ 2026-08-13; 83.0 kg @ 2026-10-18.
Settings: athlete constants from section 0; `zones_json = {"Z1":[53,70],"Z2":[71,78],"Z3":[79,82],"Z4":[83,92],"Z5":[93,100]}`.
Glide path marathon: (2026-06-01, 13200),(2027-01-17, 12300). Half: (2026-06-01, 6300),(2027-01-17, 5897).

---

END OF SPEC.

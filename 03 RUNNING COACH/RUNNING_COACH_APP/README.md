# AI Running Coach

A self-hosted running training dashboard with Garmin sync, projection tracking, heat-rule
monitoring, and weekly coach summaries. Built with FastAPI + SQLite + Chart.js (fully offline).

## Features

- **Garmin auto-sync**: Daily sync at 05:00 Asia/Qatar; manual trigger via UI or CLI.
- **Projection chart**: Riegel-formula marathon/half-marathon finish-time projection from
  quality sessions (tempo, interval, race), with 3-point moving average trend and editable
  glide path.
- **Session classification**: Automatic race/interval/tempo/long/easy detection from HR and
  structure; manual override per session.
- **Heat-rule engine**: Flags quality sessions ≥34 °C, long runs ≥38 °C, any run >6 km ≥38 °C.
- **Coach notes**: Per-session HR drift, pace fade, cadence drop flags; weekly volume-jump,
  quality-overload, and rest-day warnings.
- **Weight tracking**: Weekly log with milestone targets.
- **Training plan**: Phase management with executed-vs-planned weekly volume.
- **Manual upload**: CSV/XLSX lap files or structured workout exports.

## Setup

### Local (run.sh)

```bash
cp .env.example .env
# Edit .env — fill GARMIN_EMAIL and GARMIN_PASSWORD (optional; app works without sync)
bash run.sh
```

App starts at http://localhost:8765.

### Windows (no WSL needed)

Double-click `run.bat` (or run it from a terminal). It creates the
virtual environment, installs dependencies, creates `.env` on first run,
starts the server, and opens http://localhost:8765 in your browser.
Keep the window open while using the app. `run.sh` is for Linux/Mac only.

### First-time Garmin MFA (required once per device)

```bash
source .venv/bin/activate
python -m app.cli.garmin_login
```

Follow the prompts; tokens are saved to `data/garth/` and reused on subsequent startups.

### Manual upload fallback

If Garmin sync is unavailable, export your activity from Garmin Connect as CSV or XLSX
(lap detail view) and upload via the Sync tab → "Upload file".

### Docker

```bash
cp .env.example .env
# Edit .env
docker compose up -d
```

Data persists in `./data/` (SQLite DB + garth OAuth tokens).

## VPS deployment

- Expose port 8765 (or set `PORT=` in `.env`) behind a reverse proxy (nginx/Caddy).
- Bind `HOST=0.0.0.0` (default).
- Mount `./data` as a named volume for persistence across image rebuilds.
- Run `python -m app.cli.garmin_login` once on the VPS after first deploy (or copy your
  `data/garth/` from a machine where you've already authenticated).

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `GARMIN_EMAIL` | (empty) | Garmin Connect email |
| `GARMIN_PASSWORD` | (empty) | Garmin Connect password |
| `HOST` | `0.0.0.0` | Bind address |
| `PORT` | `8765` | Bind port |
| `DATA_DIR` | `./data` | SQLite DB + garth tokens directory |
| `TZ` | `Asia/Qatar` | Athlete timezone |
| `SYNC_BACKFILL_DAYS` | `365` | How far the first Garmin sync reaches back |

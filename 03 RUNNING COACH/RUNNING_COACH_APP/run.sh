#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Create virtual environment if missing
if [ ! -d ".venv" ]; then
    echo "[run.sh] Creating virtual environment..."
    python3 -m venv .venv
fi

# Activate venv
source .venv/bin/activate

# Install/upgrade dependencies
pip install --quiet -r requirements.txt

# Load .env if present
if [ -f ".env" ]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
fi

# Ensure DATA_DIR exists
DATA_DIR="${DATA_DIR:-./data}"
mkdir -p "$DATA_DIR"

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8080}"

echo "[run.sh] Starting AI Running Coach on ${HOST}:${PORT} (DATA_DIR=${DATA_DIR})"
exec uvicorn app.main:app --host "$HOST" --port "$PORT"

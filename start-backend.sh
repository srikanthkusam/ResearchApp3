#!/usr/bin/env bash
set -e

PORT=8000
PID=$(lsof -ti:"$PORT" 2>/dev/null || true)
if [ -n "$PID" ]; then
  echo "Killing process $PID already running on port $PORT"
  kill -9 $PID
fi

cd "$(dirname "$0")/backend"
source .venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

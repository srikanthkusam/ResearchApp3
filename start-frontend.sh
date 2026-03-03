#!/usr/bin/env bash
set -e

PORT=5173
PID=$(lsof -ti:"$PORT" 2>/dev/null || true)
if [ -n "$PID" ]; then
  echo "Killing process $PID already running on port $PORT"
  kill -9 $PID
fi

cd "$(dirname "$0")/frontend"
npm run dev

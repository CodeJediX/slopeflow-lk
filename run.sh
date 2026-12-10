#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
bind=127.0.0.1
if [ "${1:-}" = "--lan" ]; then bind=0.0.0.0; fi
if [ -f .env ]; then
  exec python3 -B -m uvicorn backend.app.pilot:app --env-file .env --host "$bind" --port "${PORT:-8000}"
fi
exec python3 -B -m uvicorn backend.app.pilot:app --host "$bind" --port "${PORT:-8000}"

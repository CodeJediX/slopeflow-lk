#!/usr/bin/env sh
set -eu
umask 077

site_root="${FLOODSENTINEL_SITE_ROOT:-$HOME/floodsentinel}"
release="$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd -P)"
if [ -s "$site_root/state/google-oauth.json" ]; then
    export SLOPEFLOW_GOOGLE_OAUTH_FILE="$site_root/state/google-oauth.json"
    export SLOPEFLOW_GOOGLE_DEMO_VISITORS=1
else
    FLOODSENTINEL_HOST_KEY="$(cat "$site_root/state/officer.key")"
    export FLOODSENTINEL_HOST_KEY
fi
export FLOODSENTINEL_HOSTED=1
export FLOODSENTINEL_MODE=demo
export FLOODSENTINEL_DB_PATH="$site_root/state/pilot-demo.sqlite3"
export FLOODSENTINEL_SQLITE_JOURNAL=DELETE

: "${PORT:?Set PORT to the allocated site port}"
cd "$release"
exec "$release/.venv/bin/python" -B -m uvicorn backend.app.pilot:app \
    --host "${IP:-::}" --port "$PORT" --workers 1 --no-access-log

#!/usr/bin/env sh
set -eu
umask 077

site_root="${FLOODSENTINEL_SITE_ROOT:-$HOME/floodsentinel}"
digest="${1:?Pass the SHA-256 of the uploaded archive}"
case "$digest" in ''|*[!0123456789abcdef]*) printf '%s\n' 'Invalid archive checksum' >&2; exit 2 ;; esac
[ "${#digest}" -eq 64 ] || exit 2
archive="$site_root/incoming/$digest.tar.gz"
case "${2:-pilot}" in
    pilot) release="$site_root/releases/$digest"; requirements=requirements-pilot.txt ;;
    adk) release="$site_root/releases/$digest-adk"; requirements=requirements-adk-runtime.txt ;;
    *) printf '%s\n' 'Expected the pilot or adk dependency profile' >&2; exit 2 ;;
esac
mkdir -p "$site_root/releases" "$site_root/state"

exec 9>"$site_root/state/install.lock"
flock -x 9
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check --status

if [ ! -f "$release/.prepared" ]; then
    mkdir -p "$release"
    tar -xzf "$archive" -C "$release"
    PYTHON_VERSION=3.12 python -m venv "$release/.venv"
    "$release/.venv/bin/python" -m pip install --no-cache-dir -r "$release/$requirements"
    if [ "$requirements" = requirements-adk-runtime.txt ]; then
        "$release/.venv/bin/python" -B -c 'from google.adk.runners import InMemoryRunner'
    fi
    touch "$release/.prepared"
fi

if [ -s "$site_root/state/google-oauth.json" ]; then
    export SLOPEFLOW_GOOGLE_OAUTH_FILE="$site_root/state/google-oauth.json"
else
    if [ ! -s "$site_root/state/officer.key" ]; then
        keyfile="$(mktemp "$site_root/state/.officer-key.XXXXXX")"
        "$release/.venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(36))' > "$keyfile"
        mv -f "$keyfile" "$site_root/state/officer.key"
    fi
    FLOODSENTINEL_HOST_KEY="$(cat "$site_root/state/officer.key")"
    export FLOODSENTINEL_HOST_KEY
fi

cd "$release"
FLOODSENTINEL_HOSTED=1 FLOODSENTINEL_MODE=demo FLOODSENTINEL_SQLITE_JOURNAL=DELETE \
    FLOODSENTINEL_DB_PATH="$site_root/state/pilot-demo.sqlite3" \
    "$release/.venv/bin/python" -B -c 'from backend.app.pilot import app; store = app.state.store; assert store.telemetry("kgl-ara-l01", 1)["telemetry"]'

link="$site_root/.current-$digest-$$"
ln -s "$release" "$link"
mv -Tf "$link" "$site_root/current"
printf 'Activated FloodSentinel release %.12s\n' "$digest"

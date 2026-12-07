#!/usr/bin/env bash
# ORBIT single-container entrypoint.
#
# Order of operations, and why:
#
#   1. PostgreSQL 17 (pgvector) on 127.0.0.1:5433, data on the /data volume
#   2. Alembic migrations  (schema + the `vector` extension)
#   3. ORBIT API           on 127.0.0.1:8001
#   4. ORBIT web           on 0.0.0.0:$PORT   <-- the only public port
#   5. Demo seed           in the BACKGROUND
#
# Step 5 is deliberately last and unawaited. On a cold volume the seed takes
# ~2.5 minutes (it generates telemetry, runs real model inferences and indexes
# knowledge documents). Booting the UI first means the platform health check
# passes in seconds and a visitor sees the login page instead of a blank
# container, then the demo data appears. Seeding is idempotent, so a restart
# on an ephemeral filesystem simply reseeds.

set -euo pipefail

# postgresql-17 ships its binaries outside the default PATH.
export PATH="/usr/lib/postgresql/17/bin:${PATH}"

PGDATA="${ORBIT_PGDATA:-/data/pg}"
PGPORT_LOCAL=5433
WEB_PORT="${PORT:-7860}"
API_PORT="${API_PORT:-8001}"

log() { printf '\n[start] %s\n' "$*"; }

API_PID=""
WEB_PID=""

cleanup() {
  trap - EXIT INT TERM
  log "shutting down"
  [ -n "$WEB_PID" ] && kill "$WEB_PID" 2>/dev/null || true
  [ -n "$API_PID" ] && kill "$API_PID" 2>/dev/null || true
  # Fast shutdown keeps the volume consistent across platform restarts.
  pg_ctl -D "$PGDATA" -m fast stop >/dev/null 2>&1 || true
  exit 0
}
trap cleanup EXIT INT TERM

wait_for() { # wait_for <url> <label> <seconds>
  python3 - "$1" "$2" "$3" <<'PY'
import sys, time, urllib.request
url, label, secs = sys.argv[1], sys.argv[2], int(sys.argv[3])
for _ in range(secs):
    try:
        if urllib.request.urlopen(url, timeout=2).status == 200:
            print(f"[start] {label} ready")
            sys.exit(0)
    except Exception:
        time.sleep(1)
print(f"[start] ERROR: {label} did not become ready in {secs}s")
sys.exit(1)
PY
}

# ---------------------------------------------------------------- PostgreSQL
log "initialising PostgreSQL data directory at $PGDATA (first boot only)"
# /data is the platform's persistent volume. If it is not mounted (local runs,
# ephemeral containers) fall back to the container filesystem rather than dying
# on a permission error.
DATA_ROOT="$(dirname "$PGDATA")"
if ! mkdir -p "$DATA_ROOT" /data/storage 2>/dev/null; then
  log "WARNING: cannot write /data — data will NOT survive a restart"
  DATA_ROOT="${ORBIT_DATA_FALLBACK:-/tmp/orbit-data}"
  PGDATA="${ORBIT_PGDATA_FALLBACK:-$DATA_ROOT/pg}"
  mkdir -p "$PGDATA" "$DATA_ROOT/storage"
fi
if [ ! -s "$PGDATA/PG_VERSION" ]; then
  initdb -D "$PGDATA" -U orbit --auth=trust --encoding=UTF8 --locale=C >/dev/null
  # Values must be quoted: an unquoted 127.0.0.1 is read as a number and the
  # server refuses to start.
  printf "listen_addresses = '127.0.0.1'\nport = %s\nunix_socket_directories = '/tmp'\nmax_connections = 40\nshared_buffers = 128MB\n" \
    "$PGPORT_LOCAL" >>"$PGDATA/postgresql.conf"
fi

log "starting PostgreSQL on 127.0.0.1:$PGPORT_LOCAL"
pg_ctl -D "$PGDATA" -w -t 60 -l /tmp/postgres.log start

log "ensuring database exists"
psql -h 127.0.0.1 -p "$PGPORT_LOCAL" -U orbit -d postgres -tAc \
  "SELECT 1 FROM pg_database WHERE datname='orbit'" | grep -q 1 \
  || createdb -h 127.0.0.1 -p "$PGPORT_LOCAL" -U orbit orbit

# ---------------------------------------------------------------- migrations
log "running Alembic migrations"
cd "${ORBIT_BACKEND:-/app/backend}"
alembic upgrade head

# ---------------------------------------------------------------- API server
log "starting ORBIT API on 127.0.0.1:$API_PORT"
uvicorn app.main:app \
  --host 127.0.0.1 --port "$API_PORT" \
  --proxy-headers --forwarded-allow-ips='*' \
  >/tmp/api.log 2>&1 &
API_PID=$!
wait_for "http://127.0.0.1:$API_PORT/api/health" "API" 120

# ---------------------------------------------------------------- web server
log "starting ORBIT web on 0.0.0.0:$WEB_PORT"
cd "${ORBIT_WEB:-/app/web}"
PORT="$WEB_PORT" HOSTNAME=0.0.0.0 API_INTERNAL_URL="http://127.0.0.1:$API_PORT" \
  node server.js >/tmp/web.log 2>&1 &
WEB_PID=$!
wait_for "http://127.0.0.1:$WEB_PORT/login" "web" 120

# ---------------------------------------------------------------- demo data
log "seeding demo organisation in the background (~2.5 min on a cold volume)"
(
  cd "${ORBIT_BACKEND:-/app/backend}" && python -m app.seed >/tmp/seed.log 2>&1 \
    && log "seed complete — demo login is ready" \
    || log "seed failed, see /tmp/seed.log"
) &

log "ORBIT is up on port $WEB_PORT"

# Supervise: if the web or API process dies, the container should die too so
# the platform restarts it instead of serving a half-broken app.
set +e
wait -n "$WEB_PID" "$API_PID"
log "a server process exited — shutting down so the platform can restart"
cleanup

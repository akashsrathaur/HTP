#!/usr/bin/env bash
# Disposable services reachable only through a private socket directory.
set -euo pipefail
umask 077
work=$(mktemp -d /tmp/htp-services.XXXXXXXX)
cleanup() {
  if [[ -f "$work/db/postmaster.pid" ]]; then
    pg_ctl -D "$work/db" -m fast -w stop
  fi
  if [[ -n "${redis_pid:-}" ]]; then
    kill "$redis_pid" 2>/dev/null || true
    wait "$redis_pid" || true
  fi
  python -c 'import shutil,sys; shutil.rmtree(sys.argv[1])' "$work"
}
trap cleanup EXIT
initdb -D "$work/db" --auth-local=peer --auth-host=reject --encoding=UTF8 --locale=C
pg_ctl -D "$work/db" -o "-k $work -c listen_addresses=''" -l "$work/server.log" -w start
redis-server --port 0 --unixsocket "$work/redis.sock" --unixsocketperm 700 --dir "$work" --save "" &
redis_pid=$!
for _ in {1..50}; do
  [[ -S "$work/redis.sock" ]] && break
  sleep 0.1
done
export HTP_SERVICE_DIR="$work" PGHOST="$work" PGDATABASE=postgres HTP_REDIS_SOCKET="$work/redis.sock"
python - <<'PY'
import os
import psycopg
import redis

with psycopg.connect(connect_timeout=3) as db:
    if db.execute("SELECT 1").fetchone() != (1,):
        raise RuntimeError("PostgreSQL probe failed")
with redis.Redis(unix_socket_path=os.environ["HTP_REDIS_SOCKET"], socket_timeout=3) as client:
    if not client.ping():
        raise RuntimeError("Redis probe failed")
print("PostgreSQL and Redis ready")
PY
if (( $# )); then "$@"; fi

#!/usr/bin/env bash
# Start only inside scripts/services.sh. The ephemeral preview has no public registration service.
set -euo pipefail
: "${HTP_SERVICE_DIR:?Run inside the disposable harness}"
export HTP_SYNTHETIC_AUTH=enabled HTP_ENV=preview NEXT_TELEMETRY_DISABLED=1
alembic upgrade head
python -m uvicorn backend.app.auth_preview:app --host 127.0.0.1 --port 8124 --no-access-log --no-proxy-headers &
api=$!
(cd apps/web && exec node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 8123) &
web=$!
trap 'kill "$web" "$api" 2>/dev/null || true; wait "$web" || true; wait "$api" || true' EXIT
for _ in {1..60}; do
  kill -0 "$api" "$web"
  if curl -sfo /dev/null http://127.0.0.1:8123/account && curl -so /dev/null http://127.0.0.1:8124/; then
    echo "Synthetic passkey preview at http://localhost:8123/account"
    if (( $# )); then "$@"; else wait "$web"; fi
    exit 0
  fi
  sleep 0.5
done
exit 1

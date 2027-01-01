#!/usr/bin/env bash
set -euo pipefail
: "${HTP_SERVICE_DIR:?Disposable harness only}"
export HTP_SYNTHETIC_AUTH=enabled HTP_ENV=preview NEXT_TELEMETRY_DISABLED=1
alembic upgrade head
(cd apps/web && exec node node_modules/next/dist/bin/next start -H 127.0.0.1 -p 8123) &
web=$!
trap 'kill "$web" 2>/dev/null || true; wait "$web" || true' EXIT
for _ in {1..60}; do
  kill -0 "$web"
  if curl -sfo /dev/null http://127.0.0.1:8123/account; then
    python -m scripts.qr_test "$@"
    exit 0
  fi
  sleep 0.5
done
exit 1

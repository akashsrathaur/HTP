#!/usr/bin/env bash
# Cover the entire service, including test-launched Uvicorn interpreters.
set -euo pipefail
umask 077
mkdir -p build
work=$(mktemp -d "$PWD/build/coverage.XXXXXXXX")
export COVERAGE_FILE="$work/.coverage"
cat > "$work/coverage.ini" <<CONFIG
[run]
source = $PWD/backend/app
parallel = true
sigterm = true
CONFIG
cat > "$work/sitecustomize.py" <<'PY'
import coverage
coverage.process_startup()
PY
COVERAGE_PROCESS_START="$work/coverage.ini" PYTHONPATH="$work" bash scripts/verify.sh
coverage combine "$work"
coverage json -o build/coverage.json
coverage report --show-missing --fail-under=90

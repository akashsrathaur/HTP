#!/usr/bin/env bash
# All operations target an isolated local Docker socket, never a remote daemon.
set -euo pipefail
umask 077
[[ "${DOCKER_HOST:-}" == unix:///* && -z "${DOCKER_CONTEXT:-}" ]]
mkdir -p build
work=$(mktemp -d "$PWD/build/qa-image.XXXXXXXX")
mkdir -p "$work/context/backend/app"
uv export --frozen --no-dev --no-emit-project --format requirements-txt -o "$work/runtime.txt" >/dev/null
uv pip install --target "$work/context/deps" --python-platform aarch64-unknown-linux-musl --python-version 3.12 --require-hashes --only-binary :all: -r "$work/runtime.txt"
cp infrastructure/Dockerfile.qa "$work/context/Dockerfile"
git ls-files -z 'backend/app/*.py' | while IFS= read -r -d '' file; do
    [[ -f "$file" && ! -L "$file" ]]
    cp "$file" "$work/context/$file"
done
docker build --platform linux/arm64 --no-cache --iidfile "$work/id" "$work/context"
id=$(cat "$work/id")
docker run --rm --read-only --network none --cap-drop ALL --security-opt no-new-privileges "$id" python -c 'import os; from backend.app.main import health; assert os.getuid() != 0 and health()["mode"]=="preview"'
docker run --rm --read-only --network none --cap-drop ALL --security-opt no-new-privileges \
    -e HTP_ENV=private-staging -e HTP_IDENTITY_ORIGIN=https://localhost:8443 \
    -e HTP_MOUNTS=/missing -e HTP_DB_HOST=localhost -e HTP_CACHE_HOST=localhost \
    -e HTP_DB_PORT=5432 -e HTP_CACHE_PORT=6379 -e HTP_DB_NAME=postgres \
    "$id" python -c 'from backend.app.managed import factory; import os; app=factory(); assert os.getuid()!=0 and {r.path for r in app.routes}=={"/api/v1/identity/{action}","/api/v1/ready","/api/v1/health"}'
docker image save -o "$work/image.tar" "$id"
trivy image --input "$work/image.tar" --scanners vuln,secret --no-progress --format json --output "$work/results.json"
python - "$work/results.json" <<'PY'
import collections,json,sys
with open(sys.argv[1]) as source:
    rows=json.load(source)["Results"]
if not {"alpine","python-pkg"}.issubset({r["Type"] for r in rows}):
    raise RuntimeError("Missing OS or dependency inventory")
counts=collections.Counter(v["Severity"] for r in rows for v in r.get("Vulnerabilities",[]))
print("Image severity counts",dict(counts))
if counts["CRITICAL"] or counts["HIGH"] or any(r.get("Secrets") for r in rows):
    raise RuntimeError("Image review required")
PY

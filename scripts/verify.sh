#!/usr/bin/env bash
set -euo pipefail
export NEXT_TELEMETRY_DISABLED=1 EXPO_NO_TELEMETRY=1 EXPO_NO_DOTENV=1
ruff check backend scripts
ruff format --check backend scripts
mypy backend scripts
pnpm exec biome check --error-on-warnings .
pnpm -r run check
python scripts/check.py
python -m scripts.generate_sdks --check
node_modules/.bin/tsc --ignoreConfig --strict --noEmit --target es2022 packages/api-client/htp.mts
python -m scripts.sdk_example
python -m unittest discover -s backend/integration -v
python -m scripts.live
bash scripts/services.sh bash scripts/database.sh
bash scripts/services.sh python -m scripts.restore_drill
python -m scripts.disaster_drill
bash scripts/services.sh python -m scripts.performance
for app in web admin verifier; do
  pnpm --dir "apps/$app" run build
done
bash scripts/services.sh python -m scripts.private_stage
pnpm --dir apps/mobile exec expo install --check
pnpm --dir apps/mobile run bundle
node scripts/metro.mjs
python -m scripts.startup
bash scripts/services.sh bash scripts/account.sh python -m scripts.account_test
bash scripts/services.sh bash scripts/qr.sh
bash scripts/services.sh bash scripts/account.sh python -m scripts.organization_test
bash scripts/services.sh bash scripts/account.sh python -m scripts.mobile_test
bash scripts/services.sh bash scripts/account.sh python -m scripts.website_test
bash scripts/services.sh bash scripts/account.sh python -m scripts.admin_test
bash scripts/services.sh bash scripts/account.sh python -m scripts.developer_portal_test

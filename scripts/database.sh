#!/usr/bin/env bash
# Run only as a child of the disposable services harness.
set -euo pipefail
[[ "${HTP_SERVICE_DIR:-}" == /tmp/htp-services.* && -S "$HTP_SERVICE_DIR/.s.PGSQL.5432" ]]
python -c "from backend.app.database import engine, require_fresh_cluster; require_fresh_cluster(engine())"
alembic upgrade head
alembic check
alembic downgrade base
python - <<'PY'
from sqlalchemy import inspect
from backend.app.database import engine
if set(inspect(engine()).get_table_names()) - {"alembic_version"}:
    raise RuntimeError("Incomplete downgrade")
PY
alembic upgrade head
python -m unittest discover -s backend/database_tests -v
python -m backend.app.worker

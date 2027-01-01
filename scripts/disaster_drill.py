"""Recover a synthetic snapshot after losing the source cluster and a revocation."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import func, insert, select, update

from backend.app import schema as s
from backend.app.database import engine, require_fresh_cluster, sessions, socket_root
from backend.app.passkeys import Denied, Passkeys


def check_access(db, expected):
    with sessions(db).begin() as tx:
        digest = tx.execute(select(s.session_handles.c.digest)).scalar_one()
        try:
            uid = Passkeys.resolve_digest(tx, digest)
        except Denied:
            if expected:
                raise
        else:
            if not expected or uid != tx.execute(select(s.users.c.id)).scalar_one():
                raise RuntimeError("Unexpected session access")


def stage(folder: Path, seed: bool):
    db = engine()
    require_fresh_cluster(db)
    env = {"PATH": os.environ["PATH"], "PGHOST": str(socket_root()), "PGPORT": "5432"}
    with db.connect() as conn:
        cluster = str(conn.exec_driver_sql("SELECT system_identifier FROM pg_control_system()").scalar_one())
    marker = folder / "source"
    archive = folder / "backup"
    if seed:
        marker.write_text(cluster)
        command.upgrade(Config("alembic.ini"), "head")
        with sessions(db).begin() as tx:
            uid, device = uuid4(), uuid4()
            tx.execute(insert(s.users).values(id=uid, status="active"))
            tx.execute(insert(s.devices).values(id=device, user_id=uid, trusted=True))
            Passkeys.new_session(tx, uid, device)
        check_access(db, True)
        with archive.open("xb") as stream:
            subprocess.run(
                ["pg_dump", "--no-password", "-Fc", "postgres"],
                env=env,
                stdout=stream,
                stderr=subprocess.PIPE,
                check=True,
                timeout=30,
            )
    else:
        if cluster == marker.read_text() or archive.stat().st_mode & 0o077:
            raise RuntimeError("Unsafe restore")
        with archive.open("rb") as stream:
            subprocess.run(
                ["pg_restore", "--no-password", "--single-transaction", "-d", "postgres"],
                env=env,
                stdin=stream,
                capture_output=True,
                check=True,
                timeout=30,
            )
        with db.connect() as conn:
            if conn.execute(select(s.sessions_table.c.revoked_at)).scalar_one() is not None:
                raise RuntimeError("Expected snapshot before incident")
    # Simulate incident containment, then repeat it offline after snapshot recovery.
    with sessions(db).begin() as tx:
        tx.execute(update(s.sessions_table).values(revoked_at=func.clock_timestamp()))
        tx.execute(update(s.devices).values(risk_ticket=func.gen_random_uuid()))
    check_access(db, False)
    db.dispose()


def run():
    with TemporaryDirectory() as directory:
        for seed in (True, False):
            started = perf_counter()
            subprocess.run(
                [
                    "bash",
                    "scripts/services.sh",
                    sys.executable,
                    "-c",
                    "from scripts.disaster_drill import stage, Path, sys; stage(Path(sys.argv[1]), sys.argv[2]=='True')",
                    directory,
                    str(seed),
                ],
                check=True,
                timeout=90,
            )
        print(
            f"New cluster restore and containment passed in {perf_counter() - started:.3f}s including startup and shutdown"
        )


if __name__ == "__main__":
    run()

"""Logical backup drill inside a verified empty disposable PostgreSQL cluster only."""

import os
import subprocess
from time import perf_counter
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, insert, inspect, select

from backend.app import schema as s
from backend.app.database import engine, require_fresh_cluster, sessions, socket_root
from backend.app.passkeys import Denied, Passkeys


def run():
    source = engine()
    root = socket_root()
    require_fresh_cluster(source)
    command.upgrade(Config("alembic.ini"), "head")
    started = perf_counter()
    target = "restore_" + uuid4().hex
    with source.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {target} TEMPLATE template0")
    restored = create_engine(
        "postgresql+psycopg:///" + target,
        connect_args={"host": str(root), "port": 5432},
        hide_parameters=True,
    )
    if inspect(restored).get_table_names():
        raise RuntimeError("Expected empty target")
    with sessions(source).begin() as tx:
        uid, device, ticket = uuid4(), uuid4(), uuid4()
        tx.execute(insert(s.users).values(id=uid, status="active"))
        tx.execute(insert(s.devices).values(id=device, user_id=uid, trusted=True, risk_ticket=ticket))
        handle = Passkeys.new_session(tx, uid, device)
        tx.execute(insert(s.users).values(status="closed"))
    archive = root / "synthetic.dump"
    env = {"PATH": os.environ["PATH"], "PGHOST": str(root), "PGPORT": "5432"}

    def invoke(*args):
        return subprocess.run(args, env=env, capture_output=True, timeout=30, check=False)

    before_dump = perf_counter()
    dump = invoke("pg_dump", "--no-password", "--format=custom", "--file", str(archive), "postgres")
    if dump.returncode or archive.stat().st_mode & 0o077:
        raise RuntimeError("Private backup failed")
    after_dump = perf_counter()
    damaged = root / "partial.dump"
    damaged.write_bytes(archive.read_bytes()[:32])

    def restore(path):
        return invoke(
            "pg_restore",
            "--exit-on-error",
            "--no-password",
            "--single-transaction",
            "--dbname",
            target,
            str(path),
        )

    if not restore(damaged).returncode or inspect(restored).get_table_names():
        raise RuntimeError("Damaged backup did not fail closed")
    before_restore = perf_counter()
    if restore(archive).returncode:
        raise RuntimeError("Restore failed")
    after_restore = perf_counter()

    def snapshot(db):
        names = set(inspect(db).get_table_names())
        if names != set(s.metadata.tables) | {"alembic_version"}:
            raise RuntimeError("Schema mismatch")
        with db.connect() as tx:
            head = tx.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            return head, {
                table.name: tx.scalar(select(func.count()).select_from(table))
                for table in s.metadata.tables.values()
            }

    if snapshot(source) != snapshot(restored):
        raise RuntimeError("Restored row count or migration mismatch")
    with sessions(restored).begin() as tx:
        if tx.scalar(select(s.devices.c.risk_ticket).where(s.devices.c.id == device)) != ticket:
            raise RuntimeError("Missing hold")
        try:
            Passkeys._resolve(tx, handle)
        except Denied:
            pass
        else:
            raise RuntimeError("Restored session bypassed hold")
    source.dispose()
    restored.dispose()
    print(
        f"Restore passed. {len(s.metadata.tables)} application tables. Dump {after_dump - before_dump:.3f}s, restore {after_restore - before_restore:.3f}s, total {perf_counter() - started:.3f}s"
    )


if __name__ == "__main__":
    run()

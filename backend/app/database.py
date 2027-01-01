"""Preview services use the disposable local cluster exclusively."""

import os
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import validate_environment


def socket_root() -> Path:
    validate_environment()
    root = Path(os.environ.get("HTP_SERVICE_DIR", ""))
    if not root.is_absolute() or root.parent != Path("/tmp") or not root.name.startswith("htp-services."):
        raise RuntimeError("Private preview directory required")
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise RuntimeError("Unsafe preview directory")
    return root


def engine() -> Engine:
    return create_engine(
        "postgresql+psycopg:///postgres",
        connect_args={
            "host": str(socket_root()),
            "port": 5432,
            "connect_timeout": 3,
            "options": "-c statement_timeout=5000 -c lock_timeout=3000",
        },
        hide_parameters=True,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=3,
    )


def sessions(db: Engine) -> sessionmaker[Session]:
    return sessionmaker(db, expire_on_commit=False)


def require_fresh_cluster(db: Engine) -> None:
    """Refuse rollback drills outside a newly initialized private cluster."""
    with db.connect() as connection:
        directory = Path(connection.exec_driver_sql("SHOW data_directory").scalar_one())
        if directory.resolve() != (socket_root() / "db").resolve():
            raise RuntimeError("Unexpected server directory")
        if connection.exec_driver_sql(
            "SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema'))"
        ).scalar_one():
            raise RuntimeError("Refusing migration drill on a populated database")

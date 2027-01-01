"""Read-only managed dependency checks. No preview routes or account provisioning."""

import os
import ssl
from dataclasses import dataclass
from pathlib import Path

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy.exc import SQLAlchemyError


@dataclass(frozen=True)
class Settings:
    database: str
    db_port: int
    db_name: str
    cache: str
    cache_port: int
    mounts: Path

    def secret(self, name: str) -> str:
        path = self.mounts / name
        if not path.is_file() or path.stat().st_mode & 0o077:
            raise ValueError("Private credential mount required")
        value = path.read_text().strip()
        if not value:
            raise ValueError("Empty credential")
        return value

    def ready(self) -> bool:
        ca = str(self.mounts / "ca.pem")
        with psycopg.connect(
            host=self.database,
            port=self.db_port,
            dbname=self.db_name,
            user="htp_probe",
            password=self.secret("postgres"),
            sslmode="verify-full",
            sslrootcert=ca,
            gssencmode="disable",
            connect_timeout=3,
            options="-c statement_timeout=2000 -c default_transaction_read_only=on",
        ) as db:
            if db.execute(
                """SELECT version_num FROM public.alembic_version, pg_catalog.pg_roles
                WHERE (SELECT ssl FROM pg_catalog.pg_stat_ssl WHERE pid=pg_backend_pid()) AND rolname = current_user AND NOT (rolsuper OR rolcreatedb OR rolcreaterole
                OR rolreplication OR rolbypassrls)"""
            ).fetchall() != [("htp0011",)]:
                return False
        with Redis(
            host=self.cache,
            port=self.cache_port,
            username="htp_probe",
            password=self.secret("redis"),
            ssl=True,
            ssl_cert_reqs="required",
            ssl_check_hostname=True,
            ssl_ca_certs=ca,
            ssl_min_version=ssl.TLSVersion.TLSv1_2,
            socket_timeout=2,
            socket_connect_timeout=2,
            protocol=2,
            retry=Retry(NoBackoff(), 0),
        ) as cache:
            return bool(cache.ping())


def service(settings: Settings) -> FastAPI:
    api = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @api.get("/api/v1/health")
    def health():
        return JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})

    @api.get("/api/v1/ready")
    def ready():
        try:
            ok = settings.ready() and getattr(api.state, "identity_check", lambda: True)()
        except (psycopg.Error, RedisError, OSError, ValueError, RuntimeError, SQLAlchemyError):
            ok = False
        return JSONResponse(
            {"status": "ready" if ok else "unavailable"},
            status_code=200 if ok else 503,
            headers={"Cache-Control": "no-store"},
        )

    return api


def factory() -> FastAPI:
    if os.environ.get("HTP_ENV") != "private-staging" or any(
        key in os.environ for key in ("HTP_SYNTHETIC_AUTH", "HTP_SERVICE_DIR", "HTP_REDIS_SOCKET")
    ):
        raise RuntimeError("Isolated staging process required")
    settings = Settings(
        os.environ["HTP_DB_HOST"],
        int(os.environ["HTP_DB_PORT"]),
        os.environ["HTP_DB_NAME"],
        os.environ["HTP_CACHE_HOST"],
        int(os.environ["HTP_CACHE_PORT"]),
        Path(os.environ["HTP_MOUNTS"]),
    )
    api = service(settings)
    if "HTP_IDENTITY_ORIGIN" in os.environ:
        from backend.app.identity import install

        install(api, settings, os.environ["HTP_IDENTITY_ORIGIN"])
        if "HTP_PRIVATE_WEB" in os.environ:
            from fastapi.responses import FileResponse
            from fastapi.staticfiles import StaticFiles

            web = Path(os.environ["HTP_PRIVATE_WEB"])
            api.mount("/_next/static", StaticFiles(directory=web / "static"))

            @api.get("/private")
            def portal():
                return FileResponse(
                    web / "server/app/private.html",
                    headers={
                        "Cache-Control": "no-store",
                        "X-Frame-Options": "DENY",
                        "Referrer-Policy": "no-referrer",
                        "Content-Security-Policy": "frame-ancestors 'none'; connect-src 'self'; base-uri 'none'; object-src 'none'",
                    },
                )

    return api

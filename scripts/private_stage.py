"""Isolated TLS integration on disposable loopback services. Never point at existing data."""

import hashlib
import io
import os
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import zipfile
from contextlib import contextmanager
from pathlib import Path
from time import monotonic, sleep

import httpx
import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql

from backend.app.database import engine, require_fresh_cluster, socket_root


def port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


@contextmanager
def process(args, folder, env):
    with subprocess.Popen(
        args, cwd=folder, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ) as child:
        try:
            yield child
        finally:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()


def run(verified: dict[str, bytes] | None = None):
    root = socket_root()
    db = engine()
    require_fresh_cluster(db)
    command.upgrade(Config("alembic.ini"), "head")
    db.dispose()
    db_port, cache_port, api_port = port(), port(), port()
    if os.getenv("HTP_INTERACTIVE") == "1":
        api_port = 8443
    cert = root / "ca.pem"
    key = root / "key.pem"
    if "HTP_CLIENT_TLS" in os.environ:
        local = Path(os.environ["HTP_CLIENT_TLS"])
        if (
            local.parent != Path("/tmp")
            or not local.name.startswith("htp-client.")
            or local.is_symlink()
            or local.stat().st_mode & 0o077
        ):
            raise RuntimeError("Expected private client certificate directory")
        api_port = 8443
        for dest in (cert, key):
            shutil.copyfile(local / dest.name, dest)
    else:
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=localhost",
                "-addext",
                "subjectAltName=IP:127.0.0.1,DNS:localhost",
                "-keyout",
                str(key),
                "-out",
                str(cert),
            ],
            capture_output=True,
            check=True,
        )
    for name in ("postgres", "redis", "identity-db", "identity-cache"):
        with (root / name).open("x") as secret:
            secret.write(secrets.token_hex(32))
    with psycopg.connect(host=str(root), dbname="postgres") as admin:
        admin.execute(
            sql.SQL("CREATE ROLE htp_probe LOGIN PASSWORD {}").format(
                sql.Literal((root / "postgres").read_text())
            )
        )
        admin.execute("GRANT SELECT ON public.alembic_version TO htp_probe")
        admin.execute(
            sql.SQL("CREATE ROLE htp_identity LOGIN PASSWORD {}").format(
                sql.Literal((root / "identity-db").read_text())
            )
        )
        admin.execute(Path("infrastructure/identity-grants.sql").read_text())
    data = root / "db"
    with (data / "pg_hba.conf").open("r+") as hba:
        previous = hba.read()
        hba.seek(0)
        hba.write("hostssl postgres htp_probe,htp_identity 127.0.0.1/32 scram-sha-256\n" + previous)
    with (data / "postgresql.conf").open("a") as conf:
        conf.write(f"\nssl=on\nssl_cert_file='{cert}'\nssl_key_file='{key}'\n")
    subprocess.run(
        [
            "pg_ctl",
            "-D",
            str(data),
            "-m",
            "fast",
            "-o",
            f"-k {root} -p {db_port} -h 127.0.0.1",
            "-l",
            str(root / "server.log"),
            "-w",
            "restart",
        ],
        check=True,
        capture_output=True,
    )
    acl = root / "users.acl"
    digest = hashlib.sha256((root / "redis").read_bytes()).hexdigest()
    acl.write_text(f"user default off\nuser htp_probe on #{digest} -@all +ping\n")
    identity_digest = hashlib.sha256((root / "identity-cache").read_bytes()).hexdigest()
    with acl.open("a") as file:
        file.write(
            f"user htp_identity on #{identity_digest} ~htp:flow:* ~htp:limit:* -@all +set +get +getdel +incrby +multi +exec +ping\n"
        )
    redis = [
        "redis-server",
        "--bind",
        "127.0.0.1",
        "--port",
        "0",
        "--tls-port",
        str(cache_port),
        "--tls-cert-file",
        str(cert),
        "--tls-key-file",
        str(key),
        "--tls-ca-cert-file",
        str(cert),
        "--tls-auth-clients",
        "no",
        "--aclfile",
        str(acl),
        "--save",
        "",
    ]
    target = root / "app"
    target.mkdir()
    if verified is not None:
        web = root / "web"
        with zipfile.ZipFile(io.BytesIO(verified["web"])) as assets:
            assets.extractall(web)
        with zipfile.ZipFile(io.BytesIO(verified["api"])) as archive:
            archive.extractall(target)
    else:
        target = Path.cwd()
        web = target / "apps/web/.next"
    env = {
        "HTP_ENV": "private-staging",
        "HTP_PRIVATE_WEB": str(web),
        "HTP_IDENTITY_ORIGIN": f"https://localhost:{api_port}",
        "HTP_MOUNTS": str(root),
        "HTP_DB_HOST": "127.0.0.1",
        "HTP_DB_PORT": str(db_port),
        "HTP_DB_NAME": "postgres",
        "HTP_CACHE_HOST": "127.0.0.1",
        "HTP_CACHE_PORT": str(cache_port),
    }
    if (
        verified is None
        and os.getenv("HTP_INTERACTIVE") == "1"
        and "HTP_CLIENT_TLS" in os.environ
        and os.getenv("HTP_EXTENDED_LOCAL_TEST") == "1"
    ):
        env["HTP_EXTENDED_LOCAL_TEST"] = "1"
    if verified is None and "COVERAGE_PROCESS_START" in os.environ:
        for name in ("COVERAGE_PROCESS_START", "COVERAGE_FILE", "PYTHONPATH"):
            env[name] = os.environ[name]
    api = [
        sys.executable,
        "-m",
        "uvicorn",
        "backend.app.managed:factory",
        "--factory",
        "--host",
        "127.0.0.1",
        "--port",
        str(api_port),
        "--ssl-keyfile",
        str(key),
        "--ssl-certfile",
        str(cert),
        "--no-access-log",
        "--no-proxy-headers",
    ]
    url = f"https://127.0.0.1:{api_port}/api/v1/"
    with (
        process(redis, root, {"PATH": os.environ["PATH"]}) as cache,
        process(api, target, env) as worker,
        httpx.Client(
            base_url=url, verify=ssl.create_default_context(cafile=str(cert)), trust_env=False, timeout=10
        ) as client,
    ):
        deadline = monotonic() + 15
        while monotonic() < deadline:
            if cache.poll() is not None or worker.poll() is not None:
                raise RuntimeError("TLS process exited")
            try:
                if client.get("health").status_code == 200:
                    break
            except httpx.ConnectError:
                sleep(0.1)
        else:
            raise RuntimeError("HTTPS startup failed")

        def expect(ok):
            response = client.get("ready")
            if response.status_code != (200 if ok else 503) or response.json() != {
                "status": "ready" if ok else "unavailable"
            }:
                raise RuntimeError("Unexpected dependency status")
            if not ok:
                origin = f"https://localhost:{api_port}"
                denied = client.post(origin + "/api/v1/identity/begin", headers={"Origin": origin}, json={})
                if denied.status_code != 503 or denied.json() != {"error": "unavailable"}:
                    raise RuntimeError("Identity did not fail closed")

        expect(True)
        if client.get("users").status_code != 404:
            raise RuntimeError("Unexpected route")
        try:
            httpx.get(url + "health", trust_env=False)
        except httpx.ConnectError:
            pass
        else:
            raise RuntimeError("Untrusted certificate accepted")
        for name in ("postgres", "redis", "identity-db", "identity-cache"):
            path = root / name
            original = path.read_bytes()
            path.write_text("invalid")
            expect(False)
            path.write_bytes(original)
            expect(True)
        with psycopg.connect(host=str(root), port=db_port, dbname="postgres", autocommit=True) as admin:
            for change, undo in (
                ("ALTER ROLE htp_identity CREATEDB", "ALTER ROLE htp_identity NOCREATEDB"),
                ("ALTER ROLE htp_probe CREATEDB", "ALTER ROLE htp_probe NOCREATEDB"),
                (
                    "UPDATE alembic_version SET version_num='stale'",
                    "UPDATE alembic_version SET version_num='htp0011'",
                ),
            ):
                admin.execute(change)
                expect(False)
                admin.execute(undo)
                expect(True)
        from scripts.identity_stage import exercise

        exercise(root, db_port, api_port, cache_port)
        cache.terminate()
        cache.wait(timeout=5)
        expect(False)
        print("Private loopback TLS, credential denial, role, schema, recovery and outage passed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--signed"]:
        from scripts.sign_release import build

        run(build())
    elif len(sys.argv) == 1:
        run()
    else:
        raise SystemExit(2)

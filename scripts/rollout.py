"""Rehearse two trusted preview revisions against disposable local services."""

import hashlib
import io
import json
import os
import socket
import subprocess
import sys
import zipfile
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx
from alembic import command
from alembic.config import Config

from backend.app.database import engine, require_fresh_cluster
from scripts.release_plan import plan


def bundle(rev: str) -> bytes:
    def git(*args):
        return subprocess.run(["git", "--no-replace-objects", *args], capture_output=True, check=True).stdout

    data = io.BytesIO()
    names = git("ls-tree", "-r", "--name-only", "-z", rev, "backend/app").decode().split("\0")
    with zipfile.ZipFile(data, "w") as archive:
        for name in sorted(names):
            if name.endswith(".py") and Path(name).parent == Path("backend/app"):
                archive.writestr(zipfile.ZipInfo(name), git("cat-file", "blob", f"{rev}:{name}"))
        if "backend/app/main.py" not in archive.namelist():
            raise ValueError("Incomplete API")
    return data.getvalue()


def compatible(candidate, previous):
    if candidate["lock_sha256"] != previous["lock_sha256"]:
        raise ValueError("Separate dependency rehearsal required")
    subprocess.run(
        [
            "git",
            "--no-replace-objects",
            "diff",
            "--exit-code",
            "--quiet",
            previous["commit"],
            candidate["commit"],
            "--",
            "backend/migrations",
            "alembic.ini",
        ],
        check=True,
    )


def probe(client, port):
    try:
        for route, expected in (
            ("health", {"status": "ok", "mode": "preview"}),
            ("ready", {"status": "ready"}),
        ):
            response = client.get(f"http://127.0.0.1:{port}/api/v1/{route}")
            if response.status_code != 200 or response.json() != expected:
                return False
        return True
    except (httpx.HTTPError, ValueError):
        return False


def route(client, stable, candidate, percent):
    if type(percent) is not int or percent not in (0, 10, 50, 100):
        raise ValueError("Unsupported exposure")
    if not probe(client, stable):
        raise RuntimeError("Halt traffic")
    for slot in range(10):
        if slot * 10 >= percent and not probe(client, stable):
            raise RuntimeError("Halt traffic")
        if slot * 10 < percent and not probe(client, candidate):
            print(json.dumps({"event": "candidate_unavailable", "severity": "alert", "percent": percent}))
            if not probe(client, stable):
                raise RuntimeError("Halt traffic")
            return stable
    print(json.dumps({"event": "probes_passed", "percent": percent}))
    return candidate if percent == 100 else stable


@contextmanager
def serve(rev, client):
    artifact = bundle(rev)
    digest = hashlib.sha256(artifact).hexdigest()
    if artifact != bundle(rev):
        raise RuntimeError("Non-reproducible build")
    print(json.dumps({"revision": rev, "api_sha256": digest}))
    with TemporaryDirectory() as folder, socket.socket() as listener:
        with zipfile.ZipFile(io.BytesIO(artifact)) as archive:
            archive.extractall(folder)
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        fd = listener.fileno()
        env = {
            "HTP_ENV": "preview",
            "HTP_SERVICE_DIR": os.environ["HTP_SERVICE_DIR"],
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        with subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "backend.app.main:app",
                "--fd",
                str(fd),
                "--no-access-log",
                "--no-proxy-headers",
                "--log-level",
                "critical",
            ],
            cwd=folder,
            pass_fds=(fd,),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as process:
            listener.close()
            try:
                deadline = monotonic() + 12
                while process.poll() is None and monotonic() < deadline:
                    if probe(client, port):
                        yield port
                        return
                    sleep(0.1)
                raise RuntimeError("Unhealthy revision")
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()


def main(rollback):
    manifest = plan(Path.cwd(), "local", rollback)
    candidate = manifest["candidate"]
    if not isinstance(candidate, dict):
        raise TypeError("Invalid candidate")
    compatible(candidate, manifest["rollback"])
    require_fresh_cluster(engine())
    command.upgrade(Config("alembic.ini"), "head")
    with httpx.Client(timeout=2, trust_env=False) as client, serve(rollback, client) as stable:
        with serve(candidate["commit"], client) as new:
            for percent in (0, 10, 50, 100):
                if route(client, stable, new, percent) != (new if percent == 100 else stable):
                    raise RuntimeError("Promotion failed")
        if route(client, stable, new, 100) != stable:
            raise RuntimeError("Rollback failed")
        print("Healthy prior revision restored")


if __name__ == "__main__":
    main(sys.argv[1])

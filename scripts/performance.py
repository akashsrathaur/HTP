"""Fixed local, synthetic performance regression exercise."""

import asyncio
import socket
import threading
from math import ceil
from time import perf_counter, sleep

import httpx
import uvicorn
from alembic import command
from alembic.config import Config

from backend.app.database import engine, require_fresh_cluster
from backend.app.main import app


async def measure(port: int):
    async with httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}/api/v1/", trust_env=False, timeout=5
    ) as client:

        async def call(route: str) -> float:
            start = perf_counter()
            response = await client.get(route)
            elapsed = (perf_counter() - start) * 1000
            response.raise_for_status()
            if response.json()["status"] not in ("ok", "ready"):
                raise RuntimeError("Unexpected response")
            return elapsed

        async def batch(route: str) -> list[float]:
            return [await call(route) for _ in range(25)]

        for route in ("health", "ready"):
            await asyncio.gather(*(call(route) for _ in range(8)))
            start = perf_counter()
            batches = await asyncio.gather(*(batch(route) for _ in range(8)))
            duration = perf_counter() - start
            times = sorted(t for group in batches for t in group)
            p50, p95, p99 = [times[ceil(len(times) * p) - 1] for p in (0.5, 0.95, 0.99)]
            print(
                f"{route}: {len(times)} successes, {len(times) / duration:.1f} req/s, p50 {p50:.1f} ms, p95 {p95:.1f} ms, p99 {p99:.1f} ms"
            )
            if len(times) != 200 or p95 > 500:
                raise RuntimeError("Local response budget exceeded")


def main():
    require_fresh_cluster(engine())
    command.upgrade(Config("alembic.ini"), "head")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_config=None))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener.dup()]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                sleep(0.05)
            if not server.started:
                raise RuntimeError("Local startup failed")
            asyncio.run(measure(listener.getsockname()[1]))
        finally:
            server.should_exit = True
            thread.join(10)
        if thread.is_alive():
            raise RuntimeError("Server did not exit")


if __name__ == "__main__":
    main()
